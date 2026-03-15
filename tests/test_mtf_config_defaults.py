import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import config_loader


def test_mtf_config_defaults():
    # Assert resolver defaults directly (independent from user-edited config.yaml).
    cfg = {}
    tf_cfg = config_loader.resolve_timeframes(cfg)

    assert "mtf_enabled" not in tf_cfg
    assert tf_cfg["trend_tf"] == "H4"
    assert tf_cfg["confirm_tf"] == "H1"
    assert tf_cfg["confirm_tf_enabled"] is False
    assert tf_cfg["entry_tf"] == "M15"


def test_blueprint_forces_effective_timeframe_contract():
    cfg = {
        "strategy": {
            "trend_tf": "D1",
            "confirm_tf": "H4",
            "confirm_tf_enabled": False,
            "entry_tf": "H1",
        },
        "strategy_blueprint": {"enabled": True},
    }
    tf_cfg = config_loader.resolve_timeframes(cfg)

    assert "mtf_enabled" not in tf_cfg
    assert tf_cfg["trend_tf"] == "H4"
    assert tf_cfg["confirm_tf"] == "H1"
    assert tf_cfg["confirm_tf_enabled"] is True
    assert tf_cfg["entry_tf"] == "M15"
    assert tf_cfg["source"] == "BLUEPRINT_FIXED"


def test_backtest_collision_policy_default():
    cfg = config_loader.BacktestConfig()
    assert cfg.collision_resolution_policy == "SL_FIRST"


def test_itee_defaults_safe_off():
    cfg = config_loader.ITEEConfig()
    assert cfg.enabled is False
    assert cfg.min_candles == 200
    assert cfg.recommended_candles == 500
    assert cfg.exclude_last_candle is True


def test_strategy_gate_defaults():
    cfg = config_loader.StrategyConfig()
    assert cfg.rr_quality_guard_enabled is False
    assert cfg.min_rr_quality_floor == 0.0
    assert cfg.signal_dedup_enabled is False
    assert cfg.signal_dedup_cooldown_bars == 12
    assert cfg.setup_invalidation_enabled is False
    assert cfg.setup_invalidation_move_atr_mult == 1.5
