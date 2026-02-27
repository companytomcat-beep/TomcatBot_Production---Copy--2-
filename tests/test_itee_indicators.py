from __future__ import annotations

import math

import pandas as pd

from core.itee.indicators import compute_indicator_frame, true_range
from core.itee.models import Candle


def _mk(ts: int, o: float, h: float, l: float, c: float, v: float) -> Candle:
    return Candle(timestamp=ts, open=o, high=h, low=l, close=c, volume=v)


def test_true_range_formula_matches_definition():
    high = pd.Series([11.0, 12.0, 13.0])
    low = pd.Series([9.0, 8.0, 10.0])
    prev_close = pd.Series([10.0, 11.0, 12.0])
    tr = true_range(high, low, prev_close)
    assert tr.tolist() == [2.0, 4.0, 3.0]


def test_compute_indicator_frame_core_columns():
    candles = [
        _mk(1000 + i * 3600, 1 + i * 0.01, 1.1 + i * 0.01, 0.9 + i * 0.01, 1.0 + i * 0.01, 100 + i)
        for i in range(80)
    ]
    frame = compute_indicator_frame(candles)
    assert len(frame) == 80
    for col in ("ema20", "atr14", "sma_close50", "sma_atr50", "sma_vol20", "std_vol20", "z_vol"):
        assert col in frame.columns
    assert math.isfinite(float(frame["ema20"].iloc[-1]))
    assert math.isfinite(float(frame["atr14"].iloc[-1]))


def test_volume_zscore_defined_and_stable():
    candles = [
        _mk(
            1000 + i * 3600,
            1.0,
            1.2,
            0.8,
            1.0 + i * 0.001,
            (100.0 if i < 30 else 140.0 + (i - 30) * 2.0),
        )
        for i in range(60)
    ]
    frame = compute_indicator_frame(candles)
    z = float(frame["z_vol"].iloc[-1])
    assert math.isfinite(z)
    assert z > 0
