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
            "direction_mode": "BOTH",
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
            "strategy": {"direction_mode": "SELL_ONLY"},
            "risk": {"risk_percent": 0.5},
        }
    }
    out = apply_symbol_profile(cfg, "XAUUSD")
    assert out["strategy"]["direction_mode"] == "SELL_ONLY"
    assert out["strategy"]["min_rr_quality_floor"] == 1.2
    assert out["risk"]["risk_percent"] == 0.5
    assert out["risk"]["max_spread_points"] == 40
    # Base config remains unchanged.
    assert cfg["strategy"]["direction_mode"] == "BOTH"


def test_symbol_profile_flat_strategy_override():
    cfg = _base_cfg()
    cfg["strategy"]["symbol_profiles"] = {
        "EURUSD": {
            "direction_mode": "BUY_ONLY",
            "min_rr_quality_floor": 0.9,
        }
    }
    out = apply_symbol_profile(cfg, "EURUSD")
    assert out["strategy"]["direction_mode"] == "BUY_ONLY"
    assert out["strategy"]["min_rr_quality_floor"] == 0.9


def test_symbol_profile_normalized_symbol_lookup():
    cfg = _base_cfg()
    cfg["strategy"]["symbol_profiles"] = {
        "XAUUSD": {"strategy": {"direction_mode": "SELL_ONLY"}},
    }
    prof = get_symbol_profile(cfg, "XAUUSD.m")
    assert prof.get("strategy", {}).get("direction_mode") == "SELL_ONLY"


def test_symbol_profile_disabled_keeps_base():
    cfg = _base_cfg()
    cfg["strategy"]["symbol_profiles_enabled"] = False
    cfg["strategy"]["symbol_profiles"] = {
        "XAUUSD": {"strategy": {"direction_mode": "SELL_ONLY"}},
    }
    out = apply_symbol_profile(cfg, "XAUUSD")
    assert out is cfg
    assert out["strategy"]["direction_mode"] == "BOTH"


def test_build_symbol_cfg_map():
    cfg = _base_cfg()
    cfg["strategy"]["symbol_profiles"] = {
        "XAUUSD": {"strategy": {"direction_mode": "SELL_ONLY"}},
        "EURUSD": {"risk": {"risk_percent": 0.7}},
    }
    mp = build_symbol_cfg_map(cfg, ["XAUUSD", "EURUSD", "GBPUSD"])
    assert mp["XAUUSD"]["strategy"]["direction_mode"] == "SELL_ONLY"
    assert mp["EURUSD"]["risk"]["risk_percent"] == 0.7
    assert mp["GBPUSD"]["strategy"]["direction_mode"] == "BOTH"
