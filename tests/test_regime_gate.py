import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.regime_gate import (
    REGIME_GATE_ALLOWED,
    REGIME_GATE_BLOCKED_DIRECTION,
    REGIME_GATE_BLOCKED_NONE,
    REGIME_GATE_DISABLED,
    evaluate_regime_gate,
)


def test_regime_gate_disabled_by_default():
    ok, reason, ctx = evaluate_regime_gate(
        regime="EXTREME",
        direction="BUY",
        strategy_cfg={},
    )
    assert ok is True
    assert reason == REGIME_GATE_DISABLED
    assert ctx.get("enabled") is False


def test_regime_gate_blocks_extreme_when_enabled():
    ok, reason, ctx = evaluate_regime_gate(
        regime="EXTREME",
        direction="SELL",
        strategy_cfg={"regime_gate_enabled": True},
    )
    assert ok is False
    assert reason == REGIME_GATE_BLOCKED_NONE
    assert ctx.get("regime") == "EXTREME"


def test_regime_gate_respects_direction_policy():
    cfg = {
        "regime_gate_enabled": True,
        "regime_allowed_directions": {
            "NORMAL": "BUY_ONLY",
        },
    }
    ok_buy, reason_buy, _ = evaluate_regime_gate(
        regime="NORMAL",
        direction="BUY",
        strategy_cfg=cfg,
    )
    ok_sell, reason_sell, _ = evaluate_regime_gate(
        regime="NORMAL",
        direction="SELL",
        strategy_cfg=cfg,
    )
    assert ok_buy is True
    assert reason_buy == REGIME_GATE_ALLOWED
    assert ok_sell is False
    assert reason_sell == REGIME_GATE_BLOCKED_DIRECTION


def test_regime_gate_global_direction_mode_overrides_regime_policy():
    cfg = {
        "regime_gate_enabled": True,
        "direction_mode": "SELL_ONLY",
        "regime_allowed_directions": {
            "NORMAL": "BOTH",
        },
    }
    ok_buy, reason_buy, ctx_buy = evaluate_regime_gate(
        regime="NORMAL",
        direction="BUY",
        strategy_cfg=cfg,
    )
    ok_sell, reason_sell, ctx_sell = evaluate_regime_gate(
        regime="NORMAL",
        direction="SELL",
        strategy_cfg=cfg,
    )
    assert ok_buy is False
    assert reason_buy == REGIME_GATE_BLOCKED_DIRECTION
    assert ctx_buy.get("global_policy") == "SELL_ONLY"
    assert ok_sell is True
    assert reason_sell == REGIME_GATE_ALLOWED
    assert ctx_sell.get("policy") == "SELL_ONLY"
