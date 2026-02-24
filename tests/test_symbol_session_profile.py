from datetime import datetime, timezone

from signal_layers.time_filters import is_trading_allowed


def _cfg_base():
    return {
        "trading_sessions": {
            "ignore_time_filters": False,
            "london": True,
            "new_york": True,
            "asia": False,
        },
        "strategy": {
            "session_times": {
                "london": [7, 16],
                "ny": [12, 21],
                "asia": [0, 6],
            }
        },
    }


def test_symbol_session_profile_overrides_global_sessions():
    cfg = _cfg_base()
    cfg["strategy"]["symbol_session_profile_enabled"] = True
    cfg["strategy"]["symbol_session_profiles"] = {
        "XAUUSD": ["ny"],
    }

    t_london_only = datetime(2026, 2, 24, 8, 0, tzinfo=timezone.utc)
    t_ny = datetime(2026, 2, 24, 13, 0, tzinfo=timezone.utc)

    assert is_trading_allowed(now=t_london_only, symbol="XAUUSD", cfg=cfg) is False
    assert is_trading_allowed(now=t_ny, symbol="XAUUSD", cfg=cfg) is True


def test_symbol_session_profile_disabled_uses_global_flags():
    cfg = _cfg_base()
    cfg["strategy"]["symbol_session_profile_enabled"] = False
    t_london = datetime(2026, 2, 24, 8, 0, tzinfo=timezone.utc)
    assert is_trading_allowed(now=t_london, symbol="XAUUSD", cfg=cfg) is True
