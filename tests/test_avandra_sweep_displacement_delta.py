from __future__ import annotations

import pandas as pd

from core.avandra_v9.models import Candle
from core.avandra_v9.trap_engine import (
    detect_delta_flip,
    detect_displacement,
    detect_sweep,
    detect_sweep_candidates,
)


def test_sweep_displacement_and_delta_flip_rules():
    candles = [
        Candle(1, 99.8, 100.50, 99.4, 100.1, 100.0, 10.0),
        Candle(2, 99.7, 100.53, 99.3, 100.0, 101.0, 11.0),
        Candle(3, 99.6, 100.20, 99.2, 99.8, 98.0, 9.0),
        Candle(4, 100.2, 101.20, 99.0, 99.9, 150.0, -15.0),
    ]
    sw = detect_sweep(candles, ref_high=100.0, ref_low=98.0, atr14=1.0)
    assert sw.valid is True
    assert sw.side == "SELL"
    assert sw.eqh_bonus_applied is True
    assert abs(float(sw.component_points) - 24.0) < 1e-12

    frame = pd.DataFrame(
        {
            "open": [100.0, 100.0],
            "high": [101.0, 100.2],
            "low": [99.0, 98.0],
            "close": [99.8, 98.4],
            "vol_mult": [1.0, 1.8],
        }
    )
    disp = detect_displacement(frame, start_index=1, atr14=1.0, expected_side="SELL")
    assert disp.valid is True
    assert disp.trigger_index == 1
    assert disp.body_ratio >= 0.60

    wrong_way = pd.DataFrame(
        {
            "open": [100.0],
            "high": [102.0],
            "low": [99.9],
            "close": [101.5],
            "vol_mult": [1.8],
        }
    )
    disp_wrong = detect_displacement(wrong_way, start_index=0, atr14=1.0, expected_side="SELL")
    assert disp_wrong.valid is False
    assert disp_wrong.reason == "NO_TRIGGER"

    dframe = pd.DataFrame({"delta": [800.0, -1200.0], "std_delta20": [500.0, 500.0]})
    assert detect_delta_flip(dframe, index=1) == "CONFIRMED"


def test_detect_sweep_candidates_keeps_multiple_candidates_latest_first():
    candles = [
        Candle(1, 100.1, 100.3, 99.2, 99.9, 110.0, -5.0),
        Candle(2, 99.8, 100.7, 99.6, 99.7, 120.0, -6.0),
        Candle(3, 99.7, 100.0, 98.7, 99.4, 130.0, 7.0),
        Candle(4, 99.5, 99.8, 98.6, 99.2, 140.0, 8.0),
    ]
    out = detect_sweep_candidates(candles, ref_high=100.0, ref_low=99.0, atr14=1.0)
    assert len(out) >= 2
    assert out[0].sweep_index == 3
    assert out[0].side == "BUY"
    assert out[1].sweep_index == 2
    assert out[1].side == "BUY"
    assert any(item.side == "SELL" and item.sweep_index == 1 for item in out)
