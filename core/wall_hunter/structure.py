"""Structure state and BOS/CHoCH detection (close-only)."""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from .models import Candle, Pivot, StructureEvent


def _latest_pivot_before(pivots: Sequence[Pivot], pivot_type: str, i: int) -> Optional[Pivot]:
    found: Optional[Pivot] = None
    for p in pivots:
        if str(p.type) != str(pivot_type):
            continue
        if not bool(p.passed_filter):
            continue
        if int(p.index) >= int(i):
            continue
        if found is None or int(p.index) > int(found.index):
            found = p
    return found


def detect_structure_events(
    candles: Sequence[Candle],
    pivots: Sequence[Pivot],
    atr14_values: Sequence[Optional[float]],
    sma_vol20_values: Sequence[Optional[float]],
    *,
    bos_buffer_mult: float = 0.1,
    volume_gate_mult: float = 1.5,
) -> Tuple[List[StructureEvent], str]:
    events: List[StructureEvent] = []
    trend = "UNKNOWN"  # UNKNOWN | UP | DOWN
    broken_high_pivots = set()
    broken_low_pivots = set()

    for i, c in enumerate(candles):
        atr = atr14_values[i] if i < len(atr14_values) else None
        if atr is None or float(atr) <= 0:
            continue
        close = float(c.close)
        buffer = float(bos_buffer_mult) * float(atr)
        swing_high = _latest_pivot_before(pivots, "HIGH", i)
        swing_low = _latest_pivot_before(pivots, "LOW", i)

        bull_break = bool(swing_high is not None and close > float(swing_high.price) + float(buffer))
        bear_break = bool(swing_low is not None and close < float(swing_low.price) - float(buffer))

        if not bull_break and not bear_break:
            continue

        # deterministic tie resolution if both happen (rare): choose larger normalized break
        chosen = "BULL"
        if bull_break and bear_break:
            up_dist = abs(close - (float(swing_high.price) + float(buffer)))
            dn_dist = abs((float(swing_low.price) - float(buffer)) - close)
            chosen = "BULL" if up_dist >= dn_dist else "BEAR"
        elif bear_break:
            chosen = "BEAR"

        if chosen == "BULL":
            broken = swing_high
            ev_type = "CHoCH" if trend == "DOWN" else "BOS"
            direction = "BULL"
            broken_key = ("HIGH", int(broken.index if broken is not None else -1))
        else:
            broken = swing_low
            ev_type = "CHoCH" if trend == "UP" else "BOS"
            direction = "BEAR"
            broken_key = ("LOW", int(broken.index if broken is not None else -1))

        if broken is None:
            continue
        if direction == "BULL" and broken_key in broken_high_pivots:
            continue
        if direction == "BEAR" and broken_key in broken_low_pivots:
            continue

        sma_v = sma_vol20_values[i] if i < len(sma_vol20_values) else None
        institutional_confirmed = bool(
            sma_v is not None and float(sma_v) > 0 and float(c.volume) >= float(volume_gate_mult) * float(sma_v)
        )
        reason = "VOLUME_CONFIRMED" if institutional_confirmed else "LOW_VOLUME_CONFIRMATION"
        events.append(
            StructureEvent(
                index=int(i),
                timestamp=int(c.timestamp),
                type=str(ev_type),
                direction=str(direction),
                broken_pivot_index=int(broken.index if broken is not None else -1),
                broken_pivot_price=float(broken.price if broken is not None else close),
                close=float(close),
                buffer=float(buffer),
                valid=True,
                reason=str(reason),
                institutional_confirmed=bool(institutional_confirmed),
                volume=float(c.volume),
                sma_vol20=None if sma_v is None else float(sma_v),
            )
        )
        if direction == "BULL":
            broken_high_pivots.add(broken_key)
        else:
            broken_low_pivots.add(broken_key)

        if institutional_confirmed and ev_type == "BOS":
            trend = "UP" if direction == "BULL" else "DOWN"
        elif institutional_confirmed and ev_type == "CHoCH":
            trend = "UP" if direction == "BULL" else "DOWN"

    return events, trend


def last_confirmed_direction(events: Sequence[StructureEvent]) -> str:
    for ev in reversed(list(events)):
        if bool(ev.institutional_confirmed):
            return "UP" if str(ev.direction) == "BULL" else "DOWN"
    return "UNKNOWN"
