import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from ai_engine.scoring_matrix import apply_contextual_scoring
from core.config_loader import config, StrategyConfig
from core.exception_hygiene import reset_exception_counters, snapshot_exception_counters


def _set_cfg(cfg_dict):
    old_loaded = config._loaded
    old_data = dict(config._data) if isinstance(config._data, dict) else config._data
    config._loaded = True
    config._data = cfg_dict
    return old_loaded, old_data


def _restore_cfg(old_loaded, old_data):
    config._loaded = old_loaded
    config._data = old_data


def test_weighted_technical_blend_mode_allows_penalty():
    old_loaded, old_data = _set_cfg(
        {
            "mt5": {},
            "risk": {"max_lot_cap": 1.0, "min_stop_points": 10, "risk_percent": 1.0},
            "symbols": ["EURUSD"],
            "strategy": {"score_threshold": 65, "atr_window": 14, "swing_window": 5, "session_times": {"london": [0, 24], "ny": [0, 24]}},
            "ai": {
                "dxy_bias_enabled": False,
                "technical_score_mode": "BLEND",
                "technical_score_blend_alpha": 1.0,
                "technical_penalty_floor_mult": 0.65,
            },
        }
    )
    try:
        res = apply_contextual_scoring(
            80.0,
            "EURUSD",
            "buy",
            vol_info={"regime": "NORMAL"},
            factor_scores={"trend": 50.0, "volume": 50.0, "liquidity": 50.0},
        )
    finally:
        _restore_cfg(old_loaded, old_data)

    assert res["technical_score"] < 80.0
    assert res["technical_score"] >= 52.0  # 80 * 0.65 floor
    assert res["technical_score_mode"] == "BLEND"


def test_weighted_technical_legacy_boost_only_keeps_old_behavior():
    old_loaded, old_data = _set_cfg(
        {
            "mt5": {},
            "risk": {"max_lot_cap": 1.0, "min_stop_points": 10, "risk_percent": 1.0},
            "symbols": ["EURUSD"],
            "strategy": {"score_threshold": 65, "atr_window": 14, "swing_window": 5, "session_times": {"london": [0, 24], "ny": [0, 24]}},
            "ai": {
                "dxy_bias_enabled": False,
                "technical_score_mode": "LEGACY_BOOST_ONLY",
            },
        }
    )
    try:
        res = apply_contextual_scoring(
            80.0,
            "EURUSD",
            "buy",
            vol_info={"regime": "NORMAL"},
            factor_scores={"trend": 50.0, "volume": 50.0, "liquidity": 50.0},
        )
    finally:
        _restore_cfg(old_loaded, old_data)

    assert res["technical_score"] == 80.0
    assert res["technical_score_mode"] == "LEGACY_BOOST_ONLY"


def test_strategy_default_liquidity_fallback_mode_is_conservative():
    assert StrategyConfig().liquidity_fallback_mode == "CONSERVATIVE"


def test_apply_contextual_scoring_records_config_load_exceptions(monkeypatch):
    reset_exception_counters()

    def _boom():
        raise RuntimeError("load failed")

    monkeypatch.setattr(config, "load", _boom)
    res = apply_contextual_scoring(70.0, "EURUSD", "buy")
    snap = snapshot_exception_counters(reset=False)

    assert isinstance(res, dict)
    assert snap["exceptions_caught_count"] >= 1
    assert "ai_engine.scoring_matrix._load_runtime_cfg" in snap["exceptions_by_location"]
