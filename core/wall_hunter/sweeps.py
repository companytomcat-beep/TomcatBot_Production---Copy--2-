"""Sweep and reclaim detection."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from .models import Candle, LiquidityLevel, Pivot, SweepEvent


def _pick_best_pivot(
    pivots: Sequence[Pivot],
    pivot_scores: Dict[int, float],
    wick_extreme: float,
) -> Optional[Pivot]:
    if not pivots:
        return None
    ranked = sorted(
        pivots,
        key=lambda p: (float(pivot_scores.get(int(p.index), 0.0)), -abs(float(p.price) - float(wick_extreme))),
        reverse=True,
    )
    return ranked[0] if ranked else None


def detect_sweeps(
    candles: Sequence[Candle],
    pivots: Sequence[Pivot],
    liquidity_levels: Sequence[LiquidityLevel],
    atr14_values: Sequence[Optional[float]],
    *,
    pip_size: float,
    bos_buffer_mult: float = 0.1,
    allow_equal_sweep: bool = False,
) -> List[SweepEvent]:
    pivot_scores = {int(l.pivot_index): float(l.score) for l in liquidity_levels}
    high_pivots = [p for p in pivots if str(p.type) == "HIGH" and bool(p.passed_filter)]
    low_pivots = [p for p in pivots if str(p.type) == "LOW" and bool(p.passed_filter)]

    out: List[SweepEvent] = []
    for i, c in enumerate(candles):
        atr = atr14_values[i] if i < len(atr14_values) else None
        if atr is None or float(atr) <= 0:
            continue
        buffer = float(bos_buffer_mult) * float(atr)
        hi = float(c.high)
        lo = float(c.low)
        close = float(c.close)

        high_candidates: List[Pivot] = []
        for p in high_pivots:
            if int(p.index) >= int(i):
                continue
            px = float(p.price)
            if allow_equal_sweep:
                crossed = hi >= px
            else:
                crossed = hi > (px + float(pip_size))
            reclaimed = close < (px - float(buffer))
            if crossed and reclaimed:
                high_candidates.append(p)
        best_high = _pick_best_pivot(high_candidates, pivot_scores, hi)
        if best_high is not None:
            out.append(
                SweepEvent(
                    index=int(i),
                    direction="BUY_SIDE",
                    pivot_index=int(best_high.index),
                    pivot_price=float(best_high.price),
                    wick_extreme=float(hi),
                    close=float(close),
                    atr14=float(atr),
                    buffer=float(buffer),
                    valid=True,
                    reason="HIGH_SWEEP_AND_RECLAIM",
                )
            )

        low_candidates: List[Pivot] = []
        for p in low_pivots:
            if int(p.index) >= int(i):
                continue
            px = float(p.price)
            if allow_equal_sweep:
                crossed = lo <= px
            else:
                crossed = lo < (px - float(pip_size))
            reclaimed = close > (px + float(buffer))
            if crossed and reclaimed:
                low_candidates.append(p)
        best_low = _pick_best_pivot(low_candidates, pivot_scores, lo)
        if best_low is not None:
            out.append(
                SweepEvent(
                    index=int(i),
                    direction="SELL_SIDE",
                    pivot_index=int(best_low.index),
                    pivot_price=float(best_low.price),
                    wick_extreme=float(lo),
                    close=float(close),
                    atr14=float(atr),
                    buffer=float(buffer),
                    valid=True,
                    reason="LOW_SWEEP_AND_RECLAIM",
                )
            )
    return out

