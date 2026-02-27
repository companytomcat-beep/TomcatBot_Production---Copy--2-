"""Indicator utilities for Wall Hunter."""

from __future__ import annotations

from typing import List, Optional, Sequence

from .models import Candle


def sma(values: Sequence[float], period: int) -> List[Optional[float]]:
    n = len(values)
    out: List[Optional[float]] = [None] * n
    p = max(1, int(period))
    if n == 0:
        return out
    acc = 0.0
    for i, v in enumerate(values):
        acc += float(v)
        if i >= p:
            acc -= float(values[i - p])
        if i >= p - 1:
            out[i] = acc / float(p)
    return out


def true_range(candles: Sequence[Candle]) -> List[float]:
    if not candles:
        return []
    out: List[float] = []
    prev_close: Optional[float] = None
    for c in candles:
        hi = float(c.high)
        lo = float(c.low)
        if prev_close is None:
            tr = hi - lo
        else:
            tr = max(hi - lo, abs(hi - prev_close), abs(lo - prev_close))
        out.append(float(tr))
        prev_close = float(c.close)
    return out


def atr14(candles: Sequence[Candle], *, mode: str = "TR", period: int = 14) -> List[Optional[float]]:
    md = str(mode or "TR").upper()
    if md == "HL":
        src = [float(c.high) - float(c.low) for c in candles]
    else:
        src = true_range(candles)
    return sma(src, period)


def sma_volume20(candles: Sequence[Candle], period: int = 20) -> List[Optional[float]]:
    vals = [float(c.volume) for c in candles]
    return sma(vals, period)

