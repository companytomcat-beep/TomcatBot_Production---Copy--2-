from datetime import datetime
from zoneinfo import ZoneInfo

from core.session_gate import evaluate_session_gate


def test_session_gate_ignore():
    ok, reason = evaluate_session_gate({"trading_sessions": {"ignore_time_filters": True}})
    assert ok is True
    assert reason == "SESSION_IGNORED"


def test_session_gate_london_window():
    cfg = {"trading_sessions": {"london": True, "new_york": False, "asia": False}}
    now = datetime(2026, 1, 15, 10, 0, tzinfo=ZoneInfo("Asia/Tehran"))
    ok, reason = evaluate_session_gate(cfg, now=now)
    assert ok is True
    assert reason == "SESSION_LONDON"
