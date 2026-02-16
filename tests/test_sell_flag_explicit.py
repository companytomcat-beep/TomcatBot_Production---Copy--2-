import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.config_loader import config
from signal_layers import signal_generator as sg


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "open": [1.32, 1.31, 1.30, 1.29, 1.28, 1.27],
            "high": [1.33, 1.32, 1.31, 1.30, 1.29, 1.28],
            "low": [1.31, 1.30, 1.29, 1.28, 1.27, 1.26],
            "close": [1.315, 1.305, 1.295, 1.285, 1.275, 1.265],
            "volume": [100, 110, 120, 130, 140, 150],
            "tick_volume": [100, 110, 120, 130, 140, 150],
        }
    )


def _patch_bearish_sell_ready(monkeypatch):
    monkeypatch.setattr(
        sg,
        "identify_swings",
        lambda df: [
            {"type": "high", "idx": 1, "price": 1.32},
            {"type": "low", "idx": 2, "price": 1.29},
        ],
    )
    monkeypatch.setattr(sg, "detect_structure", lambda df, swings: {"state": "bearish"})
    monkeypatch.setattr(
        sg,
        "find_equal_levels",
        lambda df, swings: {
            "eqh": [{"indices": [2], "price": 1.31}],
            "eql": [],
            "inducements": [],
            "tolerance": 0.0005,
        },
    )
    monkeypatch.setattr(
        sg,
        "check_liquidity_sweep",
        lambda df, level_price, direction, sweep_idx: {
            "swept": str(direction).lower() == "bullish",
            "volume_confirmed": str(direction).lower() == "bullish",
            "return_idx": 3 if str(direction).lower() == "bullish" else None,
            "divergence": False,
        },
    )
    monkeypatch.setattr(
        sg,
        "calculate_displacement_velocity",
        lambda df, sweep_idx, return_idx=None: {"displacement": True},
    )
    monkeypatch.setattr(sg, "is_high_impact_within", lambda symbol, window_minutes=30: False)
    monkeypatch.setattr(sg, "is_trading_allowed", lambda: True)
    monkeypatch.setattr(sg, "analyze_volatility", lambda df: {"regime": "NORMAL", "atr": 0.001})
    monkeypatch.setattr(sg.gap_engine, "detect_fvg", lambda df: [])
    monkeypatch.setattr(sg.gap_engine, "rank_fvgs", lambda fvgs, liquidity_levels=None: [])
    monkeypatch.setattr(
        sg,
        "apply_contextual_scoring",
        lambda score, symbol, direction, vol_info=None, inducement_swept=False, factor_scores=None: {
            "allowed": True,
            "final_score": 88.0,
            "sl_buffer_multiplier": 1.0,
        },
    )


def _run_with_strategy(strategy_cfg):
    old_loaded = config._loaded
    old_data = dict(config._data) if isinstance(config._data, dict) else config._data
    try:
        config._loaded = True
        config._data = {"strategy": dict(strategy_cfg)}
        return sg.generate_signals("TEST", _sample_df())
    finally:
        config._loaded = old_loaded
        config._data = old_data


def test_sell_flag_does_not_follow_mtf_enabled(monkeypatch):
    _patch_bearish_sell_ready(monkeypatch)
    # mtf_enabled toggled ON, but explicit sell flag OFF -> no SELL signals.
    sigs = _run_with_strategy(
        {
            "mtf_enabled": True,
            "sell_signals_enabled": False,
            "atr_window": 14,
            "swing_window": 2,
        }
    )
    assert all(s.direction != "sell" for s in sigs)


def test_sell_flag_enables_sell_even_when_mtf_disabled(monkeypatch):
    _patch_bearish_sell_ready(monkeypatch)
    # mtf_enabled OFF, explicit sell flag ON -> SELL allowed.
    sigs = _run_with_strategy(
        {
            "mtf_enabled": False,
            "sell_signals_enabled": True,
            "atr_window": 14,
            "swing_window": 2,
        }
    )
    sells = [s for s in sigs if s.direction == "sell"]
    assert sells
