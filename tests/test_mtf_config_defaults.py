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

    assert tf_cfg["mtf_enabled"] is False
    assert tf_cfg["trend_tf"] == "H4"
    assert tf_cfg["confirm_tf"] == "H1"
    assert tf_cfg["confirm_tf_enabled"] is False
    assert tf_cfg["entry_tf"] == "M15"


def test_backtest_collision_policy_default():
    cfg = config_loader.BacktestConfig()
    assert cfg.collision_resolution_policy == "SL_FIRST"


def test_itee_defaults_safe_off():
    cfg = config_loader.ITEEConfig()
    assert cfg.enabled is False
    assert cfg.min_candles == 200
    assert cfg.recommended_candles == 500
    assert cfg.exclude_last_candle is True


def test_strategy_local_score_gate_skip_default():
    cfg = config_loader.StrategyConfig()
    assert cfg.local_score_gate_skip_when_context_available is False
    assert cfg.local_score_soft_pass_max_gap == 100.0
    assert cfg.local_score_soft_pass_min_context_final_score == 0.0
    assert cfg.local_score_soft_pass_require_context_allowed is True
    assert cfg.local_score_dynamic_threshold_enabled is False
    assert cfg.local_score_threshold_adjust_quiet == 0
    assert cfg.local_score_threshold_adjust_normal == 0
    assert cfg.local_score_threshold_adjust_volatile == 0
    assert cfg.local_score_threshold_adjust_extreme == 0
    assert cfg.buy_rehab_enabled is False
    assert cfg.buy_rehab_require_local_bullish_state is True
    assert cfg.buy_rehab_require_volume_confirmation is False
    assert cfg.buy_rehab_require_displacement is False
    assert cfg.buy_rehab_min_displacement_ratio == 0.0
    assert cfg.buy_rehab_min_context_score == 0.0
