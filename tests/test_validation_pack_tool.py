import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.run_validation_pack import WindowResult, _decision_summary, _metrics_from_report


def test_metrics_from_report_reads_nested_summary():
    report = {
        "summary": {
            "profit_factor": 1.5,
            "win_rate_pct": 45.0,
            "total_trades": 30,
            "expectancy_per_trade": 0.2,
            "net_profit": 10.0,
        },
        "drawdown": {"max_drawdown_pct": 8.0},
    }
    m = _metrics_from_report(report)
    assert abs(m["profit_factor"] - 1.5) < 1e-9
    assert abs(m["win_rate_pct"] - 45.0) < 1e-9
    assert abs(m["total_trades"] - 30.0) < 1e-9
    assert abs(m["expectancy"] - 0.2) < 1e-9
    assert abs(m["max_drawdown_pct"] - 8.0) < 1e-9
    assert abs(m["net_profit"] - 10.0) < 1e-9


def test_decision_summary_go_when_checks_pass():
    rows = [
        WindowResult(
            window_days=7,
            baseline_run_id="b7",
            candidate_run_id="c7",
            baseline_report_path="b7.json",
            candidate_report_path="c7.json",
            baseline_release_pass=True,
            baseline_oos_pass=True,
            candidate_release_pass=True,
            candidate_oos_pass=True,
            baseline_metrics={
                "profit_factor": 1.2,
                "max_drawdown_pct": 10.0,
                "total_trades": 20.0,
            },
            candidate_metrics={
                "profit_factor": 1.3,
                "max_drawdown_pct": 9.0,
                "total_trades": 22.0,
            },
            delta_metrics={},
        ),
        WindowResult(
            window_days=14,
            baseline_run_id="b14",
            candidate_run_id="c14",
            baseline_report_path="b14.json",
            candidate_report_path="c14.json",
            baseline_release_pass=True,
            baseline_oos_pass=True,
            candidate_release_pass=True,
            candidate_oos_pass=True,
            baseline_metrics={
                "profit_factor": 1.1,
                "max_drawdown_pct": 11.0,
                "total_trades": 30.0,
            },
            candidate_metrics={
                "profit_factor": 1.2,
                "max_drawdown_pct": 10.0,
                "total_trades": 32.0,
            },
            delta_metrics={},
        ),
    ]
    d = _decision_summary(rows, min_pf_ratio=0.95, max_drawdown_ratio=1.1, min_trade_ratio=0.8)
    assert d["decision"] == "GO"
    assert d["checks"]["all_candidate_release_pass"] is True
    assert d["checks"]["all_candidate_oos_pass"] is True


def test_decision_summary_no_go_when_pf_collapses():
    rows = [
        WindowResult(
            window_days=7,
            baseline_run_id="b7",
            candidate_run_id="c7",
            baseline_report_path="b7.json",
            candidate_report_path="c7.json",
            baseline_release_pass=True,
            baseline_oos_pass=True,
            candidate_release_pass=True,
            candidate_oos_pass=True,
            baseline_metrics={
                "profit_factor": 2.0,
                "max_drawdown_pct": 8.0,
                "total_trades": 20.0,
            },
            candidate_metrics={
                "profit_factor": 1.0,
                "max_drawdown_pct": 8.0,
                "total_trades": 20.0,
            },
            delta_metrics={},
        )
    ]
    d = _decision_summary(rows, min_pf_ratio=0.95, max_drawdown_ratio=1.1, min_trade_ratio=0.8)
    assert d["decision"] == "NO_GO"
    assert d["checks"]["pf_non_inferior"] is False
