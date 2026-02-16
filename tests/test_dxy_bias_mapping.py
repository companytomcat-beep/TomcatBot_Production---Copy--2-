import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from ai_engine.scoring_matrix import apply_contextual_scoring
from core.config_loader import config


def _set_cfg(ai_cfg):
    old_loaded = config._loaded
    old_data = dict(config._data) if isinstance(config._data, dict) else config._data
    config._loaded = True
    config._data = {
        "mt5": {},
        "risk": {"max_lot_cap": 1.0, "min_stop_points": 10, "risk_percent": 1.0},
        "symbols": ["EURUSD", "USDJPY"],
        "strategy": {"atr_window": 14, "swing_window": 1, "session_times": {"london": [0, 24], "ny": [0, 24]}},
        "ai": ai_cfg,
    }
    return old_loaded, old_data


def _restore_cfg(old_loaded, old_data):
    config._loaded = old_loaded
    config._data = old_data


def test_dxy_bias_disabled_by_default():
    old_loaded, old_data = _set_cfg({"dxy_bias": "Bullish"})
    try:
        res = apply_contextual_scoring(80.0, "EURUSD", "buy")
    finally:
        _restore_cfg(old_loaded, old_data)
    assert res["dxy_context"]["enabled"] is False
    assert res["context_score"] == 0.0


def test_dxy_bias_mapping_directional_consistency():
    old_loaded, old_data = _set_cfg(
        {
            "dxy_bias_enabled": True,
            "dxy_bias_strength": 5.0,
            "dxy_bias": "Bullish",
            "dxy_symbols_allowlist": ["EURUSD", "USDJPY"],
        }
    )
    try:
        eur_buy = apply_contextual_scoring(80.0, "EURUSD", "buy")
        eur_sell = apply_contextual_scoring(80.0, "EURUSD", "sell")
        uj_buy = apply_contextual_scoring(80.0, "USDJPY", "buy")
        uj_sell = apply_contextual_scoring(80.0, "USDJPY", "sell")
    finally:
        _restore_cfg(old_loaded, old_data)

    assert eur_buy["dxy_adjustment"] == -5.0
    assert eur_sell["dxy_adjustment"] == 5.0
    assert uj_buy["dxy_adjustment"] == 5.0
    assert uj_sell["dxy_adjustment"] == -5.0
