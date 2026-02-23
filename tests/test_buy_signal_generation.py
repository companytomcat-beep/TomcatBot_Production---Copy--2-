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
            "open": [1.24, 1.25, 1.26, 1.27, 1.28, 1.29],
            "high": [1.25, 1.26, 1.27, 1.28, 1.29, 1.30],
            "low": [1.23, 1.24, 1.25, 1.26, 1.27, 1.28],
            "close": [1.245, 1.255, 1.265, 1.275, 1.285, 1.295],
            "volume": [100, 110, 120, 130, 140, 150],
            "tick_volume": [100, 110, 120, 130, 140, 150],
        }
    )


def _patch_buy_scenario(monkeypatch, *, swept: bool):
    monkeypatch.setattr(
        sg,
        "identify_swings",
        lambda _df: [
            {"type": "high", "idx": 1, "price": 1.26},
            {"type": "low", "idx": 2, "price": 1.25},
        ],
    )
    monkeypatch.setattr(sg, "detect_structure", lambda _df, _swings: {"state": "bullish"})
    monkeypatch.setattr(
        sg,
        "find_equal_levels",
        lambda _df, _swings: {
            "eqh": [],
            "eql": [{"indices": [2], "price": 1.25}],
            "inducements": [],
            "tolerance": 0.0005,
        },
    )
    monkeypatch.setattr(
        sg,
        "check_liquidity_sweep",
        lambda _df, _level_price, direction, _sweep_idx, tolerance=0.0: {
            "swept": bool(swept and str(direction).lower() == "bearish"),
            "volume_confirmed": bool(swept and str(direction).lower() == "bearish"),
            "return_idx": 3 if bool(swept and str(direction).lower() == "bearish") else None,
            "divergence": False,
            "divergence_score": 0.0,
            "price_ratio": 1.0,
            "volume_ratio": 1.2,
        },
    )
    monkeypatch.setattr(
        sg,
        "calculate_displacement_velocity",
        lambda _df, _sweep_idx, return_idx=None: {"displacement": bool(return_idx is not None), "ratio": 2.0},
    )
    monkeypatch.setattr(sg, "is_high_impact_within", lambda _symbol, window_minutes=30: False)
    monkeypatch.setattr(sg, "is_trading_allowed", lambda: True)
    monkeypatch.setattr(sg, "analyze_volatility", lambda _df: {"regime": "NORMAL", "atr": 0.0010})
    monkeypatch.setattr(sg.gap_engine, "detect_fvg", lambda _df: [])
    monkeypatch.setattr(sg.gap_engine, "rank_fvgs", lambda fvgs, liquidity_levels=None: list(fvgs))
    monkeypatch.setattr(
        sg,
        "apply_contextual_scoring",
        lambda score, symbol, direction, vol_info=None, inducement_swept=False, factor_scores=None: {
            "allowed": True,
            "final_score": float(score),
            "sl_buffer_multiplier": 1.0,
        },
    )


def _with_strategy_cfg(strategy_cfg: dict):
    old_loaded = config._loaded
    old_data = dict(config._data) if isinstance(config._data, dict) else config._data
    config._loaded = True
    config._data = {"strategy": dict(strategy_cfg)}
    return old_loaded, old_data


def _restore_strategy_cfg(old_loaded, old_data):
    config._loaded = old_loaded
    config._data = old_data


def test_buy_signal_generated_when_enabled(monkeypatch):
    _patch_buy_scenario(monkeypatch, swept=True)
    df = _sample_df()

    old_loaded, old_data = _with_strategy_cfg(
        {
            "mtf_enabled": True,
            "sell_signals_enabled": False,
            "atr_window": 14,
            "score_threshold": 60,
            "news_filter_enabled": False,
        }
    )
    try:
        sigs = sg.generate_signals("TEST", df)
    finally:
        _restore_strategy_cfg(old_loaded, old_data)

    buys = [s for s in sigs if str(s.direction).lower() == "buy"]
    assert buys, "Expected at least one BUY signal in bullish sweep scenario"
    for s in buys:
        assert s.sl < s.entry_price < s.tp


def test_buy_signal_not_generated_when_no_sweep(monkeypatch):
    _patch_buy_scenario(monkeypatch, swept=False)
    df = _sample_df()

    old_loaded, old_data = _with_strategy_cfg(
        {
            "mtf_enabled": True,
            "sell_signals_enabled": False,
            "atr_window": 14,
            "score_threshold": 60,
            "news_filter_enabled": False,
        }
    )
    try:
        sigs = sg.generate_signals("TEST", df)
    finally:
        _restore_strategy_cfg(old_loaded, old_data)

    assert [s for s in sigs if str(s.direction).lower() == "buy"] == []
