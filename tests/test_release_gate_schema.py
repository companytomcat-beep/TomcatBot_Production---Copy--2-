from tools.release_gate_check import evaluate_gate


def _gate_cfg() -> dict:
    return {
        "release_gate": {
            "thresholds": {
                "min_profit_factor": 1.2,
                "min_win_rate_pct": 40.0,
                "min_total_trades": 20,
                "max_drawdown_pct": 12.0,
                "min_expectancy": 0.0,
            },
            "baseline_compare": {"enabled": False},
        }
    }


def test_release_gate_reads_current_summary_schema():
    report = {
        "summary": {
            "profit_factor": 1.5,
            "win_rate_pct": 50.0,
            "total_trades": 25,
            "expectancy_per_trade": 0.12,
        },
        "drawdown": {"max_drawdown_pct": 8.0},
    }
    ok, diag = evaluate_gate(report, _gate_cfg())
    assert ok is True
    assert diag["checks"]["profit_factor"] is True
    assert diag["checks"]["max_drawdown_pct"] is True


def test_release_gate_keeps_legacy_top_level_compatibility():
    report = {
        "profit_factor": 1.4,
        "win_rate_pct": 48.0,
        "total_trades": 30,
        "max_drawdown_pct": 9.5,
        "expectancy": 0.05,
    }
    ok, diag = evaluate_gate(report, _gate_cfg())
    assert ok is True
    assert diag["metrics"]["total_trades"] == 30


def test_release_gate_treats_no_loss_profit_factor_as_high():
    report = {
        "summary": {
            "profit_factor": None,
            "gross_profit": 10.0,
            "gross_loss": 0.0,
            "win_rate_pct": 55.0,
            "total_trades": 22,
            "expectancy_per_trade": 0.2,
        },
        "drawdown": {"max_drawdown_pct": 5.0},
    }
    ok, diag = evaluate_gate(report, _gate_cfg())
    assert ok is True
    assert float(diag["metrics"]["profit_factor"]) > 1000.0
