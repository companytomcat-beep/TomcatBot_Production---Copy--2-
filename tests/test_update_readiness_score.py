from tools.update_readiness_score import build_readiness_snapshot


def _good_validation_payload() -> dict:
    return {
        "decision": {
            "decision": "GO",
            "checks": {
                "all_candidate_release_pass": True,
                "all_candidate_oos_pass": True,
                "pf_non_inferior": True,
                "drawdown_non_inferior": True,
                "trade_count_non_inferior": True,
            },
            "aggregates": {
                "baseline_pf_mean": 1.2,
                "candidate_pf_mean": 1.25,
            },
        }
    }


def _good_cost_rows() -> list[dict]:
    return [
        {"mode": "zero_cost", "profit_factor": "1.2", "expectancy": "0.3", "max_drawdown_pct": "4.0", "net_profit": "40"},
        {"mode": "calibrated_cost", "profit_factor": "1.1", "expectancy": "0.2", "max_drawdown_pct": "4.2", "net_profit": "35"},
        {
            "mode": "delta_cal_minus_zero",
            "profit_factor": "-0.05",
            "expectancy": "-0.10",
            "max_drawdown_pct": "0.20",
            "net_profit": "-5.0",
        },
    ]


def _good_exec_rows() -> list[dict]:
    return [
        {
            "timestamp": "2026-03-13T00:00:00+00:00",
            "run_id": "r1",
            "post_fill_reanchor_applied": "True",
            "risk_amount_expected": "10",
            "risk_amount_actual": "9.8",
            "reason_codes": "POST_FILL_REANCHORED",
        },
        {
            "timestamp": "2026-03-13T00:01:00+00:00",
            "run_id": "r1",
            "post_fill_reanchor_applied": "True",
            "risk_amount_expected": "10",
            "risk_amount_actual": "10.1",
            "reason_codes": "POST_FILL_REANCHORED",
        },
    ]


def _safe_cfg() -> dict:
    return {
        "strategy": {
            "mtf_enabled": True,
            "confirm_tf_enabled": True,
            "sell_signals_enabled": True,
            "direction_mode": "BOTH",
            "news_filter_enabled": False,
            "news_filter_fail_mode": "ALLOW",
            "scoring_v2_selection_enabled": True,
            "scoring_v2_production_enabled": False,
            "scoring_v2_shadow_mode": True,
        },
        "strategy_blueprint": {"enabled": True},
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": True},
        },
        "execution": {"time_mgmt_enabled": True, "dry_run_orders": False},
        "risk": {
            "portfolio_risk_enabled": True,
            "currency_exposure_enabled": True,
            "correlation_guard_enabled": True,
        },
    }


def test_readiness_snapshot_go_demo_when_all_checks_good():
    snap = build_readiness_snapshot(
        validation_payload=_good_validation_payload(),
        cost_rows=_good_cost_rows(),
        execution_rows=_good_exec_rows(),
        cfg_payload=_safe_cfg(),
        sources={"validation_decision": "v.json", "cost_delta": "c.csv", "execution_audit": "e.csv", "config": "cfg.yaml"},
    )
    assert snap["score_total_0_100"] >= 85.0
    assert snap["governance"]["decision"] == "GO_DEMO_PROMOTION"
    assert snap["governance"]["checks"]["validation_decision_go"] is True


def test_readiness_snapshot_no_go_when_validation_fails():
    bad_validation = {
        "decision": {
            "decision": "NO_GO",
            "checks": {
                "all_candidate_release_pass": False,
                "all_candidate_oos_pass": False,
                "pf_non_inferior": False,
                "drawdown_non_inferior": False,
                "trade_count_non_inferior": True,
            },
        }
    }
    bad_cost = [
        {
            "mode": "delta_cal_minus_zero",
            "profit_factor": "-0.40",
            "expectancy": "-2.50",
            "max_drawdown_pct": "2.0",
            "net_profit": "-60",
        }
    ]
    cfg = _safe_cfg()
    cfg["strategy"]["direction_mode"] = "SELL_ONLY"
    cfg["strategy"]["sell_signals_enabled"] = False
    snap = build_readiness_snapshot(
        validation_payload=bad_validation,
        cost_rows=bad_cost,
        execution_rows=_good_exec_rows(),
        cfg_payload=cfg,
        sources={"validation_decision": "v.json", "cost_delta": "c.csv", "execution_audit": "e.csv", "config": "cfg.yaml"},
    )
    assert snap["governance"]["decision"] == "NO_GO"
    assert snap["score_total_0_100"] < 85.0
