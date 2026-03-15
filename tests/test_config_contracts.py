from core import config_loader


def _base_cfg() -> dict:
    return {
        "strategy": {
            "confirm_tf_enabled": False,
            "trend_tf": "H4",
            "confirm_tf": "H1",
            "entry_tf": "M15",
            "direction_mode": "BOTH",
            "news_filter_enabled": True,
            "news_filter_fail_mode": "ALLOW",
        },
        "strategy_blueprint": {"enabled": False},
        "modules": {
            "itee": {"enabled": False},
            "avandra": {"enabled": False},
            "ghost_sl": {"enabled": False},
            "wall_hunter": {"enabled": False},
        },
        "itee": {"enabled": False},
        "avandra": {"enabled": False},
        "ghost_sl": {"enabled": False},
        "wall_hunter": {"enabled": False},
        "execution": {"time_mgmt_enabled": False, "dry_run_orders": False},
        "risk": {"portfolio_risk_enabled": False, "currency_exposure_enabled": True, "correlation_guard_enabled": False},
    }


def test_blueprint_module_flags_warn_when_blueprint_disabled() -> None:
    cfg = _base_cfg()
    cfg["strategy_blueprint"]["enabled"] = False
    cfg["modules"]["itee"]["enabled"] = True
    out = config_loader.resolve_config_contracts(cfg)
    assert "BLUEPRINT_MODULES_IGNORED_WHEN_BLUEPRINT_DISABLED" in out["warnings"]
    assert out["modules"]["effective_blueprint_modules"]["itee"] is False


def test_standalone_flags_warn_when_blueprint_enabled() -> None:
    cfg = _base_cfg()
    cfg["strategy_blueprint"]["enabled"] = True
    cfg["itee"]["enabled"] = True
    out = config_loader.resolve_config_contracts(cfg)
    assert "STANDALONE_MODULE_FLAGS_IGNORED_WHEN_BLUEPRINT_ENABLED" in out["warnings"]
    assert out["modules"]["effective_standalone_observers"]["itee"] is False


def test_timeframe_contract_omits_legacy_mtf_flag() -> None:
    cfg = _base_cfg()
    out = config_loader.resolve_config_contracts(cfg)
    assert "mtf_enabled" not in out["timeframes"]


def test_news_fail_mode_warning_when_filter_disabled() -> None:
    cfg = _base_cfg()
    cfg["strategy"]["news_filter_enabled"] = False
    cfg["strategy"]["news_filter_fail_mode"] = "BLOCK"
    out = config_loader.resolve_config_contracts(cfg)
    assert "NEWS_FAIL_MODE_IGNORED_WHEN_FILTER_DISABLED" in out["warnings"]


def test_blueprint_timeframes_override_legacy_strategy_timeframes() -> None:
    cfg = _base_cfg()
    cfg["strategy_blueprint"]["enabled"] = True
    cfg["strategy"]["trend_tf"] = "D1"
    cfg["strategy"]["confirm_tf"] = "H4"
    cfg["strategy"]["confirm_tf_enabled"] = False
    cfg["strategy"]["entry_tf"] = "H1"
    out = config_loader.resolve_config_contracts(cfg)
    assert "mtf_enabled" not in out["timeframes"]
    assert out["timeframes"]["trend_tf"] == "H4"
    assert out["timeframes"]["confirm_tf"] == "H1"
    assert out["timeframes"]["confirm_tf_enabled"] is True
    assert out["timeframes"]["entry_tf"] == "M15"
    assert out["timeframes"]["source"] == "BLUEPRINT_FIXED"
    assert "STRATEGY_TIMEFRAMES_IGNORED_WHEN_BLUEPRINT_ENABLED" in out["warnings"]


def test_render_summary_lines_shape() -> None:
    out = config_loader.resolve_config_contracts(_base_cfg())
    lines = config_loader.render_config_contract_summary(out)
    assert isinstance(lines, list)
    assert len(lines) >= 4
    assert all(str(line).startswith("[CONFIG-CONTRACT]") for line in lines)
