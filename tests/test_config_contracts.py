from core import config_loader


def _base_cfg() -> dict:
    return {
        "strategy": {
            "mtf_enabled": True,
            "confirm_tf_enabled": False,
            "trend_tf": "H4",
            "confirm_tf": "H1",
            "entry_tf": "M15",
            "sell_signals_enabled": False,
            "direction_mode": "BOTH",
            "news_filter_enabled": True,
            "news_filter_fail_mode": "ALLOW",
            "scoring_v2_selection_enabled": False,
            "scoring_v2_production_enabled": False,
            "scoring_v2_shadow_mode": False,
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


def test_confirm_tf_warns_when_mtf_disabled() -> None:
    cfg = _base_cfg()
    cfg["strategy"]["mtf_enabled"] = False
    cfg["strategy"]["confirm_tf_enabled"] = True
    out = config_loader.resolve_config_contracts(cfg)
    assert "CONFIRM_TF_IGNORED_WHEN_MTF_DISABLED" in out["warnings"]


def test_scoring_v2_conflict_warnings() -> None:
    cfg = _base_cfg()
    cfg["strategy"]["scoring_v2_selection_enabled"] = False
    cfg["strategy"]["scoring_v2_production_enabled"] = True
    cfg["strategy"]["scoring_v2_shadow_mode"] = True
    out = config_loader.resolve_config_contracts(cfg)
    assert "SCORING_V2_PRODUCTION_IGNORED_WHEN_SELECTION_DISABLED" in out["warnings"]
    assert "SCORING_V2_SHADOW_OVERRIDES_PRODUCTION_EXECUTION" in out["warnings"]


def test_news_fail_mode_warning_when_filter_disabled() -> None:
    cfg = _base_cfg()
    cfg["strategy"]["news_filter_enabled"] = False
    cfg["strategy"]["news_filter_fail_mode"] = "BLOCK"
    out = config_loader.resolve_config_contracts(cfg)
    assert "NEWS_FAIL_MODE_IGNORED_WHEN_FILTER_DISABLED" in out["warnings"]


def test_render_summary_lines_shape() -> None:
    out = config_loader.resolve_config_contracts(_base_cfg())
    lines = config_loader.render_config_contract_summary(out)
    assert isinstance(lines, list)
    assert len(lines) >= 5
    assert all(str(line).startswith("[CONFIG-CONTRACT]") for line in lines)
