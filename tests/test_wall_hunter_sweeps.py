from __future__ import annotations

from core.wall_hunter.models import Candle, LiquidityLevel, Pivot
from core.wall_hunter.sweeps import detect_sweeps


def test_strict_sweep_requires_pip_cross_when_disabled_equal():
    candles = [
        Candle(1, 99.0, 99.5, 98.5, 99.2, 100.0),
        Candle(2, 99.2, 99.8, 98.9, 99.6, 100.0),
        Candle(3, 99.6, 100.0, 99.3, 99.8, 100.0),
        Candle(4, 99.8, 100.1, 99.4, 99.7, 100.0),  # equal touch only
        Candle(5, 99.7, 100.2, 99.2, 99.6, 100.0),  # strict cross
    ]
    pivots = [Pivot(index=2, timestamp=3, type="HIGH", price=100.0, candle_range=1.0, atr14=2.0, passed_filter=True)]
    levels = [LiquidityLevel(price=100.0, type="BSL", score=10.0, touches=2, age_in_candles=2, pivot_index=2)]
    atr = [None, None, 2.0, 2.0, 2.0]

    sweeps = detect_sweeps(
        candles,
        pivots,
        levels,
        atr,
        pip_size=0.1,
        bos_buffer_mult=0.1,
        allow_equal_sweep=False,
    )
    assert len(sweeps) == 1
    assert sweeps[0].index == 4
    assert sweeps[0].direction == "BUY_SIDE"


def test_allow_equal_sweep_can_trigger_on_equal_level():
    candles = [
        Candle(1, 99.0, 99.5, 98.5, 99.2, 100.0),
        Candle(2, 99.2, 99.8, 98.9, 99.6, 100.0),
        Candle(3, 99.6, 100.0, 99.3, 99.8, 100.0),
        Candle(4, 99.8, 100.0, 99.2, 99.6, 100.0),  # equal high
    ]
    pivots = [Pivot(index=2, timestamp=3, type="HIGH", price=100.0, candle_range=1.0, atr14=2.0, passed_filter=True)]
    levels = [LiquidityLevel(price=100.0, type="BSL", score=10.0, touches=2, age_in_candles=2, pivot_index=2)]
    atr = [None, None, 2.0, 2.0]
    sweeps = detect_sweeps(
        candles,
        pivots,
        levels,
        atr,
        pip_size=0.1,
        bos_buffer_mult=0.1,
        allow_equal_sweep=True,
    )
    assert len(sweeps) == 1
    assert sweeps[0].direction == "BUY_SIDE"

