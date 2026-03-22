import os

from backtest.run_backtest import _trade_execution_audit_summary_path


def test_trade_execution_audit_summary_path_stays_inside_run_dir():
    run_dir = os.path.join("backtest", "output", "sample_run")

    path = _trade_execution_audit_summary_path(run_dir=run_dir)

    assert path == os.path.join(run_dir, "trade_execution_audit_summary.md")
    assert "docs" not in os.path.normpath(path).split(os.sep)
