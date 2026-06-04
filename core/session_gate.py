"""Trading session gate (config.trading_sessions)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Tuple
from zoneinfo import ZoneInfo


def evaluate_session_gate(cfg: Dict[str, Any], *, now: datetime | None = None) -> Tuple[bool, str]:
    """
    Return (allowed, reason_code).
    When ignore_time_filters is true, always allow.
    """
    sessions = cfg.get("trading_sessions", {}) if isinstance(cfg, dict) else {}
    if not isinstance(sessions, dict):
        return True, "SESSION_CFG_MISSING"

    if bool(sessions.get("ignore_time_filters", False)):
        return True, "SESSION_IGNORED"

    now_local = now or datetime.now(tz=ZoneInfo("Asia/Tehran"))
    hour = int(now_local.hour)

    london = bool(sessions.get("london", False))
    new_york = bool(sessions.get("new_york", False))
    asia = bool(sessions.get("asia", False))

    if not (london or new_york or asia):
        return True, "SESSION_ALL_DISABLED"

    in_london = 8 <= hour < 17
    in_ny = 15 <= hour < 24
    in_asia = 0 <= hour < 9

    if london and in_london:
        return True, "SESSION_LONDON"
    if new_york and in_ny:
        return True, "SESSION_NEW_YORK"
    if asia and in_asia:
        return True, "SESSION_ASIA"

    return False, "SESSION_OUTSIDE_WINDOW"
