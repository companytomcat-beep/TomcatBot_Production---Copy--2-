from tools.check_oos_walk_forward import evaluate


def _gate_cfg() -> dict:
    return {
        "oos_gate": {
            "required": {
                "oos_enabled": True,
                "walk_forward_enabled": True,
                "min_walk_forward_folds": 4,
                "min_oos_trades": 10,
            },
            "thresholds": {
                "min_oos_profit_factor": 1.0,
                "min_oos_win_rate_pct": 35.0,
                "min_walk_forward_mean_test_pf": 1.0,
                "max_walk_forward_negative_expectancy": -0.05,
            },
        }
    }


def test_oos_gate_reads_current_temporal_validation_schema():
    report = {
        "temporal_validation": {
            "oos": {
                "enabled": True,
                "out_of_sample": {
                    "total_trades": 12,
                    "profit_factor": 1.4,
                    "win_rate_pct": 45.0,
                },
            },
            "walk_forward": {
                "enabled": True,
                "summary": {
                    "fold_count": 4,
                    "mean_test_profit_factor": 1.1,
                    "mean_test_expectancy": 0.01,
                },
            },
        }
    }
    ok, diag = evaluate(report, _gate_cfg())
    assert ok is True
    assert diag["checks"]["min_oos_profit_factor"] is True


def test_oos_gate_supports_no_loss_oos_profit_factor():
    report = {
        "temporal_validation": {
            "oos": {
                "enabled": True,
                "out_of_sample": {
                    "total_trades": 11,
                    "profit_factor": None,
                    "gross_profit": 5.0,
                    "gross_loss": 0.0,
                    "win_rate_pct": 60.0,
                },
            },
            "walk_forward": {
                "enabled": True,
                "summary": {
                    "fold_count": 4,
                    "mean_test_profit_factor": 1.2,
                    "mean_test_expectancy": 0.02,
                },
            },
        }
    }
    ok, diag = evaluate(report, _gate_cfg())
    assert ok is True
    assert float(diag["metrics"]["oos_profit_factor"]) > 1000.0


def test_oos_gate_accepts_legacy_wf_summary_aliases():
    report = {
        "temporal_validation": {
            "oos": {
                "enabled": True,
                "out_of_sample": {
                    "total_trades": 10,
                    "profit_factor": 1.05,
                    "win_rate_pct": 40.0,
                },
            },
            "walk_forward": {
                "enabled": True,
                "summary": {
                    "folds": 4,
                    "mean_test_pf": 1.01,
                    "mean_expectancy": -0.01,
                },
            },
        }
    }
    ok, diag = evaluate(report, _gate_cfg())
    assert ok is True
    assert diag["metrics"]["wf_fold_count"] == 4
