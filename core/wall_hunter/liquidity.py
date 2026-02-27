"""Liquidity pool extraction and scoring."""

from __future__ import annotations

from typing import List, Sequence

from .models import Candle, LiquidityLevel, Pivot


def build_liquidity_levels(
    candles: Sequence[Candle],
    pivots: Sequence[Pivot],
    *,
    pip_size: float,
    current_index: int,
) -> List[LiquidityLevel]:
    out: List[LiquidityLevel] = []
    if not candles:
        return out

    last_i = max(0, min(int(current_index), len(candles) - 1))
    for p in pivots:
        if not bool(p.passed_filter):
            continue
        touches = 0
        p_i = max(0, int(p.index))
        px = float(p.price)
        if str(p.type) == "HIGH":
            for i in range(p_i, last_i + 1):
                if abs(float(candles[i].high) - px) <= float(pip_size):
                    touches += 1
            lvl_type = "BSL"
        else:
            for i in range(p_i, last_i + 1):
                if abs(float(candles[i].low) - px) <= float(pip_size):
                    touches += 1
            lvl_type = "SSL"
        age = max(0, last_i - p_i)
        score = float(touches * 2) + (float(age) / 10.0)
        out.append(
            LiquidityLevel(
                price=px,
                type=lvl_type,
                score=float(score),
                touches=int(touches),
                age_in_candles=int(age),
                pivot_index=int(p.index),
            )
        )
    return sorted(out, key=lambda x: (float(x.score), int(x.age_in_candles)), reverse=True)

