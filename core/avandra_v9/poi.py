"""POI detection (OB/FVG/Breaker) and priority selection for AVANDRA v9.1."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from .models import Candle, POIZone
from .pivots import detect_swings_n5


def _zone_mid(z: POIZone) -> float:
    return z.midpoint()


def _zone_overlap(a: POIZone, b: POIZone) -> bool:
    top = min(float(a.top), float(b.top))
    bottom = max(float(a.bottom), float(b.bottom))
    return top >= bottom


def _detect_fvg(candles: Sequence[Candle], *, direction: str, tf: str) -> List[POIZone]:
    out: List[POIZone] = []
    side = str(direction).upper()
    for i in range(2, len(candles)):
        c0 = candles[i - 2]
        c2 = candles[i]
        if side == "BUY":
            if float(c2.low) > float(c0.high):
                out.append(
                    POIZone(
                        top=float(c2.low),
                        bottom=float(c0.high),
                        tf=str(tf),
                        kind="FVG",
                        direction="BUY",
                    )
                )
        elif side == "SELL":
            if float(c2.high) < float(c0.low):
                out.append(
                    POIZone(
                        top=float(c0.low),
                        bottom=float(c2.high),
                        tf=str(tf),
                        kind="FVG",
                        direction="SELL",
                    )
                )
    return out


def _last_break_index(candles: Sequence[Candle], *, direction: str) -> Optional[int]:
    swings = detect_swings_n5(candles)
    side = str(direction).upper()
    highs = [s for s in swings if s["kind"] == "HIGH"]
    lows = [s for s in swings if s["kind"] == "LOW"]
    if side == "BUY" and highs:
        ref = float(highs[-1]["price"])
        for i in range(len(candles) - 1, -1, -1):
            if float(candles[i].close) > ref:
                return i
    if side == "SELL" and lows:
        ref = float(lows[-1]["price"])
        for i in range(len(candles) - 1, -1, -1):
            if float(candles[i].close) < ref:
                return i
    return None


def _collect_order_blocks(candles: Sequence[Candle], *, direction: str, tf: str) -> List[POIZone]:
    brk = _last_break_index(candles, direction=direction)
    if brk is None:
        return []
    side = str(direction).upper()
    start = max(0, brk - 30)
    out: List[POIZone] = []
    for i in range(brk - 1, start - 1, -1):
        c = candles[i]
        is_bear = float(c.close) < float(c.open)
        is_bull = float(c.close) > float(c.open)
        if side == "BUY" and is_bear:
            out.append(
                POIZone(
                    top=float(c.high),
                    bottom=float(c.low),
                    tf=str(tf),
                    kind="OB",
                    direction="BUY",
                )
            )
        if side == "SELL" and is_bull:
            out.append(
                POIZone(
                    top=float(c.high),
                    bottom=float(c.low),
                    tf=str(tf),
                    kind="OB",
                    direction="SELL",
                )
            )
    return out


def _find_breaker(candles: Sequence[Candle], *, direction: str, tf: str) -> Optional[POIZone]:
    side = str(direction).upper()
    for i in range(len(candles) - 2, 10, -1):
        c = candles[i]
        if side == "BUY":
            if float(c.close) < float(c.open):
                high = float(c.high)
                for j in range(i + 1, len(candles)):
                    if float(candles[j].close) > high:
                        return POIZone(top=float(c.high), bottom=float(c.low), tf=str(tf), kind="BREAKER", direction="BUY")
        elif side == "SELL":
            if float(c.close) > float(c.open):
                low = float(c.low)
                for j in range(i + 1, len(candles)):
                    if float(candles[j].close) < low:
                        return POIZone(top=float(c.high), bottom=float(c.low), tf=str(tf), kind="BREAKER", direction="SELL")
    return None


def _select_poi_for_tf(
    candles: Sequence[Candle],
    *,
    direction: str,
    tf: str,
    current_price: float,
) -> Optional[POIZone]:
    side = str(direction).upper()
    if side not in {"BUY", "SELL"} or not candles:
        return None
    order_blocks = _collect_order_blocks(candles, direction=side, tf=tf)
    ob = order_blocks[0] if order_blocks else None
    fvg_list = _detect_fvg(candles, direction=side, tf=tf)
    breaker = _find_breaker(candles, direction=side, tf=tf)

    if ob is not None and fvg_list:
        for fvg in reversed(fvg_list):
            if _zone_overlap(ob, fvg):
                return POIZone(
                    top=float(min(ob.top, fvg.top)),
                    bottom=float(max(ob.bottom, fvg.bottom)),
                    tf=str(tf),
                    kind="OB_FVG",
                    direction=side,
                )

    if breaker is not None:
        return breaker

    if order_blocks:
        return max(order_blocks, key=lambda z: abs(_zone_mid(z) - float(current_price)))

    if fvg_list:
        return min(fvg_list, key=lambda z: abs(_zone_mid(z) - float(current_price)))
    return None


def resolve_poi(
    h1_candles: Sequence[Candle],
    m15_candles: Sequence[Candle],
    *,
    direction: str,
    atr14_m15: float,
) -> Dict[str, object]:
    side = str(direction).upper()
    current_price = float(m15_candles[-1].close) if m15_candles else 0.0
    h1_zone = _select_poi_for_tf(h1_candles, direction=side, tf="H1", current_price=current_price)
    m15_zone = _select_poi_for_tf(m15_candles, direction=side, tf="M15", current_price=current_price)

    selected = m15_zone or h1_zone
    confluence = False
    confluence_points = 0.0
    if h1_zone is not None and m15_zone is not None and h1_zone.direction == m15_zone.direction:
        tol = max(1e-12, 0.25 * float(atr14_m15))
        dist = abs(_zone_mid(h1_zone) - _zone_mid(m15_zone))
        mids_close = dist <= tol
        overlap = _zone_overlap(h1_zone, m15_zone)
        if mids_close or overlap:
            confluence = True
            if overlap:
                confluence_points = 10.0
            else:
                ratio = max(0.0, 1.0 - (dist / tol))
                confluence_points = max(1.0, 10.0 * ratio)
    return {
        "selected": selected,
        "h1_zone": h1_zone,
        "m15_zone": m15_zone,
        "confluence": confluence,
        "confluence_points": confluence_points,
    }
