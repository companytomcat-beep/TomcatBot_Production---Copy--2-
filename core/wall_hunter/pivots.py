"""Pivot detection logic (N=3) with deterministic tie handling."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from .models import Candle, Pivot


def _is_pivot_high(candles: Sequence[Candle], i: int, n: int) -> bool:
    px = float(candles[i].high)
    for j in range(i - n, i + n + 1):
        if j == i:
            continue
        if px <= float(candles[j].high):
            return False
    return True


def _is_pivot_low(candles: Sequence[Candle], i: int, n: int) -> bool:
    px = float(candles[i].low)
    for j in range(i - n, i + n + 1):
        if j == i:
            continue
        if px >= float(candles[j].low):
            return False
    return True


def _apply_equal_tiebreak(
    pivots: List[Pivot],
    *,
    pip_size: float,
    neighborhood_bars: int = 6,
) -> List[Pivot]:
    out: List[Pivot] = []
    for p in sorted(pivots, key=lambda x: int(x.index)):
        replaced = False
        for j in range(len(out) - 1, -1, -1):
            prev = out[j]
            same_type = str(prev.type) == str(p.type)
            close_price = abs(float(prev.price) - float(p.price)) <= float(pip_size)
            close_idx = abs(int(p.index) - int(prev.index)) <= int(neighborhood_bars)
            if same_type and close_price and close_idx:
                if int(p.index) >= int(prev.index):
                    out[j] = p  # keep latest index
                replaced = True
                break
        if not replaced:
            out.append(p)
    return out


def detect_pivots_n3(
    candles: Sequence[Candle],
    *,
    atr14_values: Sequence[Optional[float]],
    pip_size: float,
    pivot_range_min_mult: float = 0.5,
) -> List[Pivot]:
    n = 3
    if len(candles) < (2 * n + 1):
        return []
    out: List[Pivot] = []
    for i in range(n, len(candles) - n):
        c = candles[i]
        atr = atr14_values[i] if i < len(atr14_values) else None
        c_range = float(c.high) - float(c.low)
        passed = bool(atr is not None and float(atr) > 0 and c_range >= float(pivot_range_min_mult) * float(atr))
        if _is_pivot_high(candles, i, n):
            out.append(
                Pivot(
                    index=i,
                    timestamp=int(c.timestamp),
                    type="HIGH",
                    price=float(c.high),
                    candle_range=float(c_range),
                    atr14=None if atr is None else float(atr),
                    passed_filter=passed,
                )
            )
        if _is_pivot_low(candles, i, n):
            out.append(
                Pivot(
                    index=i,
                    timestamp=int(c.timestamp),
                    type="LOW",
                    price=float(c.low),
                    candle_range=float(c_range),
                    atr14=None if atr is None else float(atr),
                    passed_filter=passed,
                )
            )
    return _apply_equal_tiebreak(out, pip_size=float(pip_size), neighborhood_bars=2 * n)


def split_pivots(pivots: Sequence[Pivot]) -> Dict[str, List[Pivot]]:
    highs: List[Pivot] = []
    lows: List[Pivot] = []
    for p in pivots:
        if str(p.type) == "HIGH":
            highs.append(p)
        elif str(p.type) == "LOW":
            lows.append(p)
    return {"highs": highs, "lows": lows}
