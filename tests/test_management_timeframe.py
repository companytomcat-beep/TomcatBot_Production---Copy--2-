import main as main_mod


def test_management_timeframe_follows_entry_tf():
    cfg = {
        "strategy": {
            "trend_tf": "H4",
            "confirm_tf": "H1",
            "confirm_tf_enabled": True,
            "entry_tf": "M15",
        }
    }
    assert main_mod._resolve_management_timeframe(cfg) == "M15"


def test_management_timeframe_uses_blueprint_effective_entry_tf():
    cfg = {
        "strategy": {
            "trend_tf": "D1",
            "confirm_tf": "H4",
            "confirm_tf_enabled": False,
            "entry_tf": "H1",
        },
        "strategy_blueprint": {"enabled": True},
    }
    assert main_mod._resolve_management_timeframe(cfg) == "M15"
