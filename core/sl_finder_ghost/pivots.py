"""Pivot and swing utilities for Ghost SL Finder."""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from .models import Candle, Pivot


def detect_pivots_n1(candles: Sequence[Candle]) -> Tuple[List[Pivot], List[Pivot]]:
    highs: List[Pivot] = []
    lows: List[Pivot] = []
    if len(candles) < 3:
        return highs, lows
    for i in range(1, len(candles) - 1):
        prev_c = candles[i - 1]
        cur = candles[i]
        nxt = candles[i + 1]
        if float(cur.high) > float(prev_c.high) and float(cur.high) > float(nxt.high):
            highs.append(Pivot(index=i, timestamp=int(cur.timestamp), price=float(cur.high), kind="HIGH"))
        if float(cur.low) < float(prev_c.low) and float(cur.low) < float(nxt.low):
            lows.append(Pivot(index=i, timestamp=int(cur.timestamp), price=float(cur.low), kind="LOW"))
    return highs, lows


def nearest_swing_low_below(price: float, lows: Sequence[Pivot]) -> Optional[Pivot]:
    candidates = [p for p in lows if float(p.price) < float(price)]
    if not candidates:
        return None
    return sorted(candidates, key=lambda p: float(price) - float(p.price))[0]


def nearest_swing_high_above(price: float, highs: Sequence[Pivot]) -> Optional[Pivot]:
    candidates = [p for p in highs if float(p.price) > float(price)]
    if not candidates:
        return None
    return sorted(candidates, key=lambda p: float(p.price) - float(price))[0]


def next_lower_swing(reference_level: float, lows: Sequence[Pivot]) -> Optional[Pivot]:
    candidates = [p for p in lows if float(p.price) < float(reference_level)]
    if not candidates:
        return None
    # Closest lower structural low.
    return sorted(candidates, key=lambda p: float(reference_level) - float(p.price))[0]


def next_higher_swing(reference_level: float, highs: Sequence[Pivot]) -> Optional[Pivot]:
    candidates = [p for p in highs if float(p.price) > float(reference_level)]
    if not candidates:
        return None
    # Closest higher structural high.
    return sorted(candidates, key=lambda p: float(p.price) - float(reference_level))[0]
