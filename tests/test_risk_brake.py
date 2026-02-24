from datetime import datetime, timezone

from core.risk_brake import evaluate_risk_brake


def test_risk_brake_disabled():
    cfg = {"risk": {"daily_weekly_brake_enabled": False}}
    state = {}
    out = evaluate_risk_brake(cfg, account_balance=10000.0, state=state, now_utc=datetime.now(timezone.utc))
    assert out["enabled"] is False
    assert out["active"] is False


def test_risk_brake_daily_limit_force_shadow():
    cfg = {
        "risk": {
            "daily_weekly_brake_enabled": True,
            "daily_loss_brake_pct": 2.0,
            "weekly_loss_brake_pct": 0.0,
            "risk_brake_mode": "SHADOW_ONLY",
            "risk_brake_cooldown_hours": 24,
        }
    }
    state = {}
    now = datetime(2026, 2, 24, 10, 0, tzinfo=timezone.utc)
    _ = evaluate_risk_brake(cfg, account_balance=10000.0, state=state, now_utc=now)
    out = evaluate_risk_brake(cfg, account_balance=9700.0, state=state, now_utc=now)
    assert out["enabled"] is True
    assert out["active"] is True
    assert out["force_shadow"] is True
    assert out["allow_new_orders"] is True


def test_risk_brake_block_new_orders_mode():
    cfg = {
        "risk": {
            "daily_weekly_brake_enabled": True,
            "daily_loss_brake_pct": 1.0,
            "weekly_loss_brake_pct": 0.0,
            "risk_brake_mode": "BLOCK_NEW",
            "risk_brake_cooldown_hours": 24,
        }
    }
    state = {}
    now = datetime(2026, 2, 24, 10, 0, tzinfo=timezone.utc)
    _ = evaluate_risk_brake(cfg, account_balance=10000.0, state=state, now_utc=now)
    out = evaluate_risk_brake(cfg, account_balance=9800.0, state=state, now_utc=now)
    assert out["active"] is True
    assert out["force_shadow"] is False
    assert out["allow_new_orders"] is False
