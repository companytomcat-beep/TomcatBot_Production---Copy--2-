from __future__ import annotations

from core.wall_hunter.liquidity import build_liquidity_levels
from core.wall_hunter.models import Candle
from core.wall_hunter.pivots import detect_pivots_n3


def _mk_candles_from_highs(highs: list[float]) -> list[Candle]:
    out = []
    for i, h in enumerate(highs):
        low = h - 2.0
        o = low + 0.4
        c = low + 1.2
        out.append(Candle(timestamp=1_700_000_000 + i * 14400, open=o, high=h, low=low, close=c, volume=100.0 + i))
    return out


def test_n3_pivot_equal_high_tiebreak_keeps_latest():
    highs = [10, 11, 12, 13, 20, 13, 12, 11, 12, 13, 20, 13, 12, 11, 10]
    candles = _mk_candles_from_highs(highs)
    atr = [1.0] * len(candles)
    pivots = detect_pivots_n3(candles, atr14_values=atr, pip_size=0.01, pivot_range_min_mult=0.5)
    highs_only = [p for p in pivots if p.type == "HIGH"]
    assert len(highs_only) == 1
    assert highs_only[0].index == 10
    assert highs_only[0].passed_filter is True


def test_pivot_atr_filter_blocks_small_range():
    highs = [10, 11, 12, 13, 20, 13, 12, 11, 12, 13, 19, 13, 12, 11, 10]
    candles = _mk_candles_from_highs(highs)
    atr = [10.0] * len(candles)  # candle range=2.0 -> 2 < 0.5*10 => fail
    pivots = detect_pivots_n3(candles, atr14_values=atr, pip_size=0.01, pivot_range_min_mult=0.5)
    assert any(p.type == "HIGH" for p in pivots)
    assert all(p.passed_filter is False for p in pivots)


def test_liquidity_scoring_touches_and_age():
    highs = [10, 11, 12, 13, 20, 13, 12, 11, 12, 13, 20, 13, 12, 11, 10]
    candles = _mk_candles_from_highs(highs)
    atr = [1.0] * len(candles)
    pivots = detect_pivots_n3(candles, atr14_values=atr, pip_size=0.01, pivot_range_min_mult=0.5)
    levels = build_liquidity_levels(candles, pivots, pip_size=0.01, current_index=len(candles) - 1)
    bsl_levels = [x for x in levels if x.type == "BSL"]
    assert len(bsl_levels) == 1
    lvl = bsl_levels[0]
    assert lvl.type == "BSL"
    assert lvl.touches >= 1
    assert lvl.age_in_candles == (len(candles) - 1 - 10)
    assert lvl.score > 0
