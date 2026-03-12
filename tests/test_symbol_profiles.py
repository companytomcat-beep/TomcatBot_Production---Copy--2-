import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.symbol_profiles import apply_symbol_profile, build_symbol_cfg_map, get_symbol_profile


def _base_cfg():
    return {
        "strategy": {
            "symbol_profiles_enabled": True,
            "symbol_profiles": {},
            "score_threshold": 70,
            "min_rr_quality_floor": 1.2,
        },
        "risk": {
            "risk_percent": 1.0,
            "max_spread_points": 40,
        },
        "execution": {
            "time_mgmt_enabled": False,
        },
    }


def test_symbol_profile_section_merge():
    cfg = _base_cfg()
    cfg["strategy"]["symbol_profiles"] = {
        "XAUUSD": {
            "strategy": {"score_threshold": 55},
            "risk": {"risk_percent": 0.5},
        }
    }
    out = apply_symbol_profile(cfg, "XAUUSD")
    assert out["strategy"]["score_threshold"] == 55
    assert out["strategy"]["min_rr_quality_floor"] == 1.2
    assert out["risk"]["risk_percent"] == 0.5
    assert out["risk"]["max_spread_points"] == 40
    # Base config remains unchanged.
    assert cfg["strategy"]["score_threshold"] == 70


def test_symbol_profile_flat_strategy_override():
    cfg = _base_cfg()
    cfg["strategy"]["symbol_profiles"] = {
        "EURUSD": {
            "score_threshold": 60,
            "min_rr_quality_floor": 0.9,
        }
    }
    out = apply_symbol_profile(cfg, "EURUSD")
    assert out["strategy"]["score_threshold"] == 60
    assert out["strategy"]["min_rr_quality_floor"] == 0.9


def test_symbol_profile_normalized_symbol_lookup():
    cfg = _base_cfg()
    cfg["strategy"]["symbol_profiles"] = {
        "XAUUSD": {"strategy": {"score_threshold": 50}},
    }
    prof = get_symbol_profile(cfg, "XAUUSD.m")
    assert prof.get("strategy", {}).get("score_threshold") == 50


def test_symbol_profile_disabled_keeps_base():
    cfg = _base_cfg()
    cfg["strategy"]["symbol_profiles_enabled"] = False
    cfg["strategy"]["symbol_profiles"] = {
        "XAUUSD": {"strategy": {"score_threshold": 50}},
    }
    out = apply_symbol_profile(cfg, "XAUUSD")
    assert out is cfg
    assert out["strategy"]["score_threshold"] == 70


def test_build_symbol_cfg_map():
    cfg = _base_cfg()
    cfg["strategy"]["symbol_profiles"] = {
        "XAUUSD": {"strategy": {"score_threshold": 52}},
        "EURUSD": {"risk": {"risk_percent": 0.7}},
    }
    mp = build_symbol_cfg_map(cfg, ["XAUUSD", "EURUSD", "GBPUSD"])
    assert mp["XAUUSD"]["strategy"]["score_threshold"] == 52
    assert mp["EURUSD"]["risk"]["risk_percent"] == 0.7
    assert mp["GBPUSD"]["strategy"]["score_threshold"] == 70
