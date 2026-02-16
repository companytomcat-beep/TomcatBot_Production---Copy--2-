import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backtest.run_backtest import _build_report
from core.exception_hygiene import (
    merge_exception_counters_into,
    record_exception,
    reset_exception_counters,
    snapshot_exception_counters,
)


def test_record_exception_logs_and_counts(caplog):
    reset_exception_counters()
    with caplog.at_level("ERROR"):
        try:
            raise RuntimeError("boom")
        except RuntimeError:
            record_exception(
                "tests.test_exception_hygiene",
                operation="unit_test",
                symbol="EURUSD",
                timeframe="H4",
                recoverable=True,
            )

    snap = snapshot_exception_counters(reset=False)
    assert int(snap.get("exceptions_caught_count", 0)) == 1
    hist = snap.get("exceptions_by_location", {}) or {}
    assert int(hist.get("tests.test_exception_hygiene", 0)) == 1
    assert "location=tests.test_exception_hygiene" in caplog.text
    assert "Traceback" in caplog.text


def test_merge_exception_counters_into_runtime_stats():
    reset_exception_counters()
    try:
        raise ValueError("x")
    except ValueError:
        record_exception(
            "tests.test_exception_hygiene.merge",
            operation="merge_case",
            recoverable=True,
        )
    stats = {}
    merge_exception_counters_into(stats)
    assert int(stats.get("exceptions_caught_count", 0)) >= 1
    by_loc = stats.get("exceptions_by_location", {}) or {}
    assert int(by_loc.get("tests.test_exception_hygiene.merge", 0)) >= 1


def test_backtest_report_includes_exception_fields():
    report = _build_report(
        trades_df=pd.DataFrame(),
        equity_curve_df=pd.DataFrame(),
        cfg={},
        runtime_stats={
            "risk_percent": 1.0,
            "max_open_trades": 5,
            "exceptions_caught_count": 3,
            "exceptions_by_location": {"main.run_cycle": 2, "core.orchestrator.run_orchestrator": 1},
        },
        run_meta={"initial_balance": 10000.0, "final_balance": 10000.0},
    )
    assert int(report.get("exceptions_caught_count", 0)) == 3
    hist = report.get("exceptions_by_location", {}) or {}
    assert int(hist.get("main.run_cycle", 0)) == 2
    assert int(hist.get("core.orchestrator.run_orchestrator", 0)) == 1
