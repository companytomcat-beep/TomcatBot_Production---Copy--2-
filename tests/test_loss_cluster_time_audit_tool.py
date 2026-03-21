from __future__ import annotations

import csv
import os
import shutil
from pathlib import Path

from tools import loss_cluster_time_audit as mod


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def test_build_report_groups_loss_bursts_and_time_management() -> None:
    run_dir = Path("runtime") / "test_artifacts" / f"loss_cluster_run_{os.getpid()}"
    try:
        run_dir.mkdir(parents=True, exist_ok=True)

        _write_csv(
            run_dir / "backtest_trades.csv",
            [
                "ticket",
                "symbol",
                "side",
                "entry_time",
                "exit_time",
                "initial_sl",
                "final_sl",
                "net_pnl",
                "rr_realized",
                "duration_bars",
                "exit_reason",
                "be_updates_count",
                "trail_updates_count",
                "partial_events_count",
            ],
            [
                {
                    "ticket": "1",
                    "symbol": "USDJPY",
                    "side": "BUY",
                    "entry_time": "2026-02-09T09:00:00+00:00",
                    "exit_time": "2026-02-09T10:00:00+00:00",
                    "initial_sl": "100.0",
                    "final_sl": "100.0",
                    "net_pnl": "-10.0",
                    "rr_realized": "-1.0",
                    "duration_bars": "4",
                    "exit_reason": "stop_loss",
                    "be_updates_count": "0",
                    "trail_updates_count": "0",
                    "partial_events_count": "0",
                },
                {
                    "ticket": "2",
                    "symbol": "USDJPY",
                    "side": "BUY",
                    "entry_time": "2026-02-09T09:45:00+00:00",
                    "exit_time": "2026-02-09T11:00:00+00:00",
                    "initial_sl": "100.0",
                    "final_sl": "100.5",
                    "net_pnl": "-4.0",
                    "rr_realized": "-0.4",
                    "duration_bars": "5",
                    "exit_reason": "stop_loss",
                    "be_updates_count": "0",
                    "trail_updates_count": "1",
                    "partial_events_count": "0",
                },
                {
                    "ticket": "3",
                    "symbol": "USDJPY",
                    "side": "SELL",
                    "entry_time": "2026-02-09T15:30:00+00:00",
                    "exit_time": "2026-02-09T16:30:00+00:00",
                    "initial_sl": "101.0",
                    "final_sl": "100.7",
                    "net_pnl": "1.5",
                    "rr_realized": "0.15",
                    "duration_bars": "4",
                    "exit_reason": "EDGE_INVALID_AFTER_TIME",
                    "be_updates_count": "0",
                    "trail_updates_count": "0",
                    "partial_events_count": "0",
                },
            ],
        )

        _write_csv(
            run_dir / "management_events.csv",
            ["time", "ticket", "event_type", "reason_code"],
            [
                {
                    "time": "2026-02-09T10:30:00+00:00",
                    "ticket": "2.0",
                    "event_type": "TIME_MGMT_EDGE_INVALID_PROTECTED",
                    "reason_code": "EDGE_INVALID_PROTECTED",
                },
                {
                    "time": "2026-02-09T10:30:00+00:00",
                    "ticket": "2.0",
                    "event_type": "TIME_MGMT_PROTECT_UPDATE",
                    "reason_code": "",
                },
                {
                    "time": "2026-02-09T16:30:00+00:00",
                    "ticket": "3.0",
                    "event_type": "TIME_MGMT_CLOSE_EDGE_INVALID",
                    "reason_code": "EDGE_INVALID_AFTER_TIME",
                },
            ],
        )

        report = mod.build_report(run_dir, max_gap_minutes=90, top_n=5)

        assert "Loss Cluster and Time-Management Audit" in report
        assert "2026-02-09" in report
        assert "TIME_MGMT_CLOSE_EDGE_INVALID" in report
        assert "TIME_MGMT_EDGE_INVALID_PROTECTED" in report
        assert "BUY:2" in report
        assert "EDGE_INVALID_AFTER_TIME" in report
        assert "True" in report
    finally:
        if run_dir.exists():
            shutil.rmtree(run_dir, ignore_errors=True)
