"""Indicator helpers for Ghost SL Finder."""

from __future__ import annotations

import math
from typing import List, Optional, Sequence

from .models import Candle


def _isfinite(v: Optional[float]) -> bool:
    return v is not None and math.isfinite(float(v))


def sma(values: Sequence[float], period: int) -> List[Optional[float]]:
    p = max(1, int(period))
    out: List[Optional[float]] = [None] * len(values)
    if not values:
        return out
    running = 0.0
    for i, v in enumerate(values):
        running += float(v)
        if i >= p:
            running -= float(values[i - p])
        if i >= p - 1:
            out[i] = running / float(p)
    return out


def true_range(candles: Sequence[Candle]) -> List[float]:
    if not candles:
        return []
    tr: List[float] = []
    prev_close: Optional[float] = None
    for c in candles:
        high = float(c.high)
        low = float(c.low)
        if prev_close is None:
            tr_val = high - low
        else:
            tr_val = max(
                high - low,
                abs(high - prev_close),
                abs(low - prev_close),
            )
        tr.append(float(tr_val))
        prev_close = float(c.close)
    return tr


def atr14_series(candles: Sequence[Candle]) -> List[Optional[float]]:
    return sma(true_range(candles), 14)


def latest_atr14(candles: Sequence[Candle]) -> Optional[float]:
    series = atr14_series(candles)
    for v in reversed(series):
        if _isfinite(v):
            return float(v)
    return None


def sma_volume20_series(candles: Sequence[Candle]) -> List[Optional[float]]:
    vols = [float(c.volume) for c in candles]
    return sma(vols, 20)


def latest_sma_volume20(candles: Sequence[Candle]) -> Optional[float]:
    series = sma_volume20_series(candles)
    for v in reversed(series):
        if _isfinite(v):
            return float(v)
    return None
