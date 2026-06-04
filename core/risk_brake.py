"""Daily/weekly risk auto-brake for live runtime (opt-in)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional


def _to_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except Exception:
        return float(default)


def _to_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def evaluate_risk_brake(
    cfg: Dict[str, Any],
    *,
    account_balance: Optional[float],
    state: Dict[str, Any],
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    risk_cfg = cfg.get("risk", {}) if isinstance(cfg, dict) else {}

    enabled = bool(risk_cfg.get("daily_weekly_brake_enabled", False))
    mode = str(risk_cfg.get("risk_brake_mode", "SHADOW_ONLY") or "SHADOW_ONLY").strip().upper()
    if mode not in ("SHADOW_ONLY", "BLOCK_NEW"):
        mode = "SHADOW_ONLY"

    daily_limit_pct = max(0.0, _to_float(risk_cfg.get("daily_loss_brake_pct", 0.0), 0.0))
    weekly_limit_pct = max(0.0, _to_float(risk_cfg.get("weekly_loss_brake_pct", 0.0), 0.0))
    cooldown_hours = max(1, _to_int(risk_cfg.get("risk_brake_cooldown_hours", 24), 24))

    now = now_utc if isinstance(now_utc, datetime) else _utc_now()
    day_key = now.strftime("%Y-%m-%d")
    iso = now.isocalendar()
    week_key = f"{int(iso.year):04d}-W{int(iso.week):02d}"

    if not enabled:
        state["active"] = False
        state["reason"] = "DISABLED"
        return {
            "enabled": False,
            "active": False,
            "mode": mode,
            "reason": "DISABLED",
            "daily_drawdown_pct": 0.0,
            "weekly_drawdown_pct": 0.0,
            "allow_new_orders": True,
            "force_shadow": False,
        }

    bal = _to_float(account_balance, 0.0)
    if bal <= 0:
        # Cannot evaluate safely: keep system running but don't trigger brake blindly.
        state["active"] = False
        state["reason"] = "BALANCE_UNAVAILABLE"
        return {
            "enabled": True,
            "active": False,
            "mode": mode,
            "reason": "BALANCE_UNAVAILABLE",
            "daily_drawdown_pct": 0.0,
            "weekly_drawdown_pct": 0.0,
            "allow_new_orders": True,
            "force_shadow": False,
        }

    # Reset anchors on day/week roll.
    if state.get("day_key") != day_key:
        state["day_key"] = day_key
        state["day_start_balance"] = bal
    if state.get("week_key") != week_key:
        state["week_key"] = week_key
        state["week_start_balance"] = bal

    day_start = _to_float(state.get("day_start_balance", bal), bal)
    week_start = _to_float(state.get("week_start_balance", bal), bal)
    if day_start <= 0:
        day_start = bal
        state["day_start_balance"] = bal
    if week_start <= 0:
        week_start = bal
        state["week_start_balance"] = bal

    daily_dd = max(0.0, ((day_start - bal) / day_start) * 100.0)
    weekly_dd = max(0.0, ((week_start - bal) / week_start) * 100.0)

    breach_reason = None
    if daily_limit_pct > 0 and daily_dd >= daily_limit_pct:
        breach_reason = "DAILY_LOSS_LIMIT"
    elif weekly_limit_pct > 0 and weekly_dd >= weekly_limit_pct:
        breach_reason = "WEEKLY_LOSS_LIMIT"

    active_until = state.get("active_until")
    if isinstance(active_until, datetime) and active_until.tzinfo is None:
        active_until = active_until.replace(tzinfo=timezone.utc)

    if breach_reason is not None:
        state["active"] = True
        state["reason"] = str(breach_reason)
        state["active_until"] = now + timedelta(hours=int(cooldown_hours))
    else:
        # Expire brake after cooldown window when no fresh breach exists.
        if isinstance(active_until, datetime) and now < active_until:
            state["active"] = True
            state["reason"] = str(state.get("reason") or "COOLDOWN_ACTIVE")
        else:
            state["active"] = False
            state["reason"] = "OK"
            state["active_until"] = None

    active = bool(state.get("active", False))
    reason = str(state.get("reason") or "OK")

    force_shadow = bool(active and mode == "SHADOW_ONLY")
    allow_new_orders = not bool(active and mode == "BLOCK_NEW")

    return {
        "enabled": True,
        "active": active,
        "mode": mode,
        "reason": reason,
        "daily_drawdown_pct": float(daily_dd),
        "weekly_drawdown_pct": float(weekly_dd),
        "allow_new_orders": bool(allow_new_orders),
        "force_shadow": bool(force_shadow),
        "active_until": state.get("active_until"),
    }
