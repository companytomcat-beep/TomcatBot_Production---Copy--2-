import main as main_mod


def test_management_timeframe_follows_entry_tf_when_mtf_enabled():
    cfg = {
        "strategy": {
            "mtf_enabled": True,
            "trend_tf": "H4",
            "confirm_tf": "H1",
            "confirm_tf_enabled": True,
            "entry_tf": "M15",
        }
    }
    assert main_mod._resolve_management_timeframe(cfg) == "M15"


def test_management_timeframe_legacy_single_tf_uses_trend_tf():
    cfg = {
        "strategy": {
            "mtf_enabled": False,
            "trend_tf": "H4",
            "entry_tf": "M15",
        }
    }
    assert main_mod._resolve_management_timeframe(cfg) == "H4"
