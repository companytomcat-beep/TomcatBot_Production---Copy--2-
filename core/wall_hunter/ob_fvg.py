"""Order Block and FVG lifecycle logic for Wall Hunter."""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from .models import Candle, FVGUpdate, FVGZone, OrderBlock, StructureEvent


def _body_ratio(c: Candle) -> float:
    rng = max(1e-12, float(c.high) - float(c.low))
    return abs(float(c.close) - float(c.open)) / rng


def _is_bearish(c: Candle) -> bool:
    return float(c.close) < float(c.open)


def _is_bullish(c: Candle) -> bool:
    return float(c.close) > float(c.open)


def _find_ob_origin(
    candles: Sequence[Candle],
    break_index: int,
    direction: str,
    *,
    ob_body_ratio_min: float,
) -> Optional[Tuple[int, int]]:
    if break_index <= 0:
        return None
    i = int(break_index) - 1
    max_back = max(0, int(break_index) - 20)
    wanted_bear = str(direction) == "BULL"

    origin: Optional[int] = None
    while i >= max_back:
        c = candles[i]
        if wanted_bear and _is_bearish(c) and _body_ratio(c) >= float(ob_body_ratio_min):
            origin = i
            break
        if (not wanted_bear) and _is_bullish(c) and _body_ratio(c) >= float(ob_body_ratio_min):
            origin = i
            break
        i -= 1
    if origin is None:
        return None

    # merge up to 3 consecutive small-body opposite candles right before impulse
    start = origin
    small_count = 0
    j = origin - 1
    while j >= 0 and small_count < 3:
        cj = candles[j]
        same_side = (_is_bearish(cj) if wanted_bear else _is_bullish(cj))
        if not same_side:
            break
        if _body_ratio(cj) < float(ob_body_ratio_min):
            start = j
            small_count += 1
            j -= 1
            continue
        break
    return start, origin


def _displacement_ok(
    candles: Sequence[Candle],
    *,
    origin_index: int,
    atr14_values: Sequence[Optional[float]],
    lookahead: int,
    min_mult: float,
) -> bool:
    atr = atr14_values[origin_index] if origin_index < len(atr14_values) else None
    if atr is None or float(atr) <= 0:
        return False
    end = min(len(candles), int(origin_index) + int(lookahead) + 1)
    s = 0.0
    for i in range(origin_index + 1, end):
        c = candles[i]
        s += abs(float(c.close) - float(c.open))
    return s > float(min_mult) * float(atr)


def _create_ob_from_event(
    candles: Sequence[Candle],
    event: StructureEvent,
    atr14_values: Sequence[Optional[float]],
    *,
    ob_body_ratio_min: float,
    displacement_body_sum_lookahead: int,
    displacement_body_sum_min: float,
) -> Optional[OrderBlock]:
    if not bool(event.institutional_confirmed):
        return None
    origin = _find_ob_origin(
        candles,
        int(event.index),
        str(event.direction),
        ob_body_ratio_min=float(ob_body_ratio_min),
    )
    if origin is None:
        return None
    start_i, end_i = origin
    if not _displacement_ok(
        candles,
        origin_index=end_i,
        atr14_values=atr14_values,
        lookahead=int(displacement_body_sum_lookahead),
        min_mult=float(displacement_body_sum_min),
    ):
        return None

    block = list(candles[start_i : end_i + 1])
    r_low = min(float(c.low) for c in block)
    r_high = max(float(c.high) for c in block)
    merged = bool(start_i != end_i)
    return OrderBlock(
        origin_index=int(start_i),
        created_at_index=int(event.index),
        type="BULLISH" if str(event.direction) == "BULL" else "BEARISH",
        range_low=float(r_low),
        range_high=float(r_high),
        body_ratio=float(_body_ratio(candles[end_i])),
        merged=bool(merged),
        status="ACTIVE",
        invalidation_index=None,
        mitigations=[],
    )


def _create_fvg_from_event(candles: Sequence[Candle], event: StructureEvent) -> Optional[FVGZone]:
    i = int(event.index)
    if i < 2 or i >= len(candles):
        return None
    if not bool(event.institutional_confirmed):
        return None

    c0 = candles[i - 2]
    c2 = candles[i]
    if str(event.direction) == "BULL":
        if float(c2.low) > float(c0.high):
            z = FVGZone(
                created_index=i,
                type="BULLISH",
                anchor_price=float(c0.high),
                range_low=float(c0.high),
                range_high=float(c2.low),
                status="UNMITIGATED",
                updates=[],
                merged_from=[],
            )
            z.updates.append(FVGUpdate(index=i, status="UNMITIGATED", range_low=z.range_low, range_high=z.range_high))
            return z
    else:
        if float(c2.high) < float(c0.low):
            z = FVGZone(
                created_index=i,
                type="BEARISH",
                anchor_price=float(c0.low),
                range_low=float(c2.high),
                range_high=float(c0.low),
                status="UNMITIGATED",
                updates=[],
                merged_from=[],
            )
            z.updates.append(FVGUpdate(index=i, status="UNMITIGATED", range_low=z.range_low, range_high=z.range_high))
            return z
    return None


def _overlap(c: Candle, low: float, high: float) -> bool:
    return float(c.high) >= float(low) and float(c.low) <= float(high)


def _update_order_blocks(
    order_blocks: List[OrderBlock],
    candles: Sequence[Candle],
    atr14_values: Sequence[Optional[float]],
    *,
    bos_buffer_mult: float,
) -> None:
    for i, c in enumerate(candles):
        atr = atr14_values[i] if i < len(atr14_values) else None
        if atr is None or float(atr) <= 0:
            continue
        buffer = float(bos_buffer_mult) * float(atr)
        for ob in order_blocks:
            if str(ob.status) != "ACTIVE":
                continue
            if i <= int(ob.created_at_index):
                continue
            if _overlap(c, float(ob.range_low), float(ob.range_high)):
                if i not in ob.mitigations:
                    ob.mitigations.append(int(i))
            if str(ob.type) == "BULLISH":
                if float(c.close) < float(ob.range_low) - float(buffer):
                    ob.status = "INVALIDATED"
                    ob.invalidation_index = int(i)
            else:
                if float(c.close) > float(ob.range_high) + float(buffer):
                    ob.status = "INVALIDATED"
                    ob.invalidation_index = int(i)


def _update_fvg_zone(z: FVGZone, c: Candle, i: int) -> None:
    if str(z.status) in {"INVALIDATED", "MITIGATED"}:
        return
    prev_low = float(z.range_low)
    prev_high = float(z.range_high)
    prev_status = str(z.status)

    if str(z.type) == "BULLISH":
        if float(c.close) < float(z.anchor_price):
            z.status = "INVALIDATED"
        elif float(c.low) <= float(z.range_low):
            z.status = "MITIGATED"
        elif float(c.low) <= float(z.range_high) and float(c.low) > float(z.range_low):
            z.status = "PARTIAL"
            z.range_high = float(c.low)
    else:
        if float(c.close) > float(z.anchor_price):
            z.status = "INVALIDATED"
        elif float(c.high) >= float(z.range_high):
            z.status = "MITIGATED"
        elif float(c.high) >= float(z.range_low) and float(c.high) < float(z.range_high):
            z.status = "PARTIAL"
            z.range_low = float(c.high)

    changed = (
        str(z.status) != prev_status
        or abs(float(z.range_low) - prev_low) > 0.0
        or abs(float(z.range_high) - prev_high) > 0.0
    )
    if changed:
        z.updates.append(
            FVGUpdate(
                index=int(i),
                status=str(z.status),
                range_low=float(z.range_low),
                range_high=float(z.range_high),
            )
        )


def _interval_gap(a_low: float, a_high: float, b_low: float, b_high: float) -> float:
    if float(a_high) < float(b_low):
        return float(b_low) - float(a_high)
    if float(b_high) < float(a_low):
        return float(a_low) - float(b_high)
    return 0.0


def _merge_active_fvgs(zones: List[FVGZone], threshold: float, i: int) -> List[FVGZone]:
    active = sorted(zones, key=lambda z: int(z.created_index))
    changed = True
    while changed:
        changed = False
        merged: List[FVGZone] = []
        skip = set()
        for a_idx, a in enumerate(active):
            if a_idx in skip:
                continue
            candidate = a
            for b_idx in range(a_idx + 1, len(active)):
                if b_idx in skip:
                    continue
                b = active[b_idx]
                if str(candidate.type) != str(b.type):
                    continue
                if str(candidate.status) not in {"UNMITIGATED", "PARTIAL"}:
                    continue
                if str(b.status) not in {"UNMITIGATED", "PARTIAL"}:
                    continue
                gap = _interval_gap(candidate.range_low, candidate.range_high, b.range_low, b.range_high)
                if gap < float(threshold):
                    candidate.range_low = min(float(candidate.range_low), float(b.range_low))
                    candidate.range_high = max(float(candidate.range_high), float(b.range_high))
                    candidate.merged_from = list(candidate.merged_from) + [int(b.created_index)] + list(b.merged_from or [])
                    if str(candidate.status) == "UNMITIGATED" and str(b.status) == "PARTIAL":
                        candidate.status = "PARTIAL"
                    candidate.updates.append(
                        FVGUpdate(
                            index=int(i),
                            status=str(candidate.status),
                            range_low=float(candidate.range_low),
                            range_high=float(candidate.range_high),
                        )
                    )
                    skip.add(b_idx)
                    changed = True
            merged.append(candidate)
        active = merged
    return sorted(active, key=lambda z: int(z.created_index))


def build_ob_fvg_state(
    candles: Sequence[Candle],
    structure_events: Sequence[StructureEvent],
    atr14_values: Sequence[Optional[float]],
    *,
    bos_buffer_mult: float = 0.1,
    ob_body_ratio_min: float = 0.25,
    displacement_body_sum_lookahead: int = 3,
    displacement_body_sum_min: float = 2.0,
    fvg_merge_gap: float = 0.2,
) -> Tuple[List[OrderBlock], List[FVGZone]]:
    confirmed = [e for e in structure_events if bool(e.institutional_confirmed)]
    order_blocks: List[OrderBlock] = []
    fvg_zones: List[FVGZone] = []

    for ev in confirmed:
        ob = _create_ob_from_event(
            candles,
            ev,
            atr14_values,
            ob_body_ratio_min=float(ob_body_ratio_min),
            displacement_body_sum_lookahead=int(displacement_body_sum_lookahead),
            displacement_body_sum_min=float(displacement_body_sum_min),
        )
        if ob is not None:
            order_blocks.append(ob)
        fvg = _create_fvg_from_event(candles, ev)
        if fvg is not None:
            fvg_zones.append(fvg)

    _update_order_blocks(order_blocks, candles, atr14_values, bos_buffer_mult=float(bos_buffer_mult))

    for i, c in enumerate(candles):
        atr = atr14_values[i] if i < len(atr14_values) else None
        if atr is None or float(atr) <= 0:
            continue
        for z in fvg_zones:
            if i <= int(z.created_index):
                continue
            _update_fvg_zone(z, c, i)
        fvg_zones = _merge_active_fvgs(fvg_zones, float(fvg_merge_gap) * float(atr), i)

    return order_blocks, fvg_zones

