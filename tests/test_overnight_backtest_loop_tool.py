from __future__ import annotations

import csv
import json
import os
import sys
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import overnight_backtest_loop as mod


def test_overnight_loop_writes_summary_and_stops_on_target(tmp_path: Path, monkeypatch) -> None:
    calls = {"count": 0}

    def fake_run_backtest(args):
        calls["count"] += 1
        trades = 120 if calls["count"] == 1 else 220
        pf = 4.5 if calls["count"] == 1 else 11.0
        run_dir = tmp_path / f"run_{calls['count']}"
        run_dir.mkdir(parents=True, exist_ok=True)
        report_path = run_dir / "backtest_report.json"
        report_path.write_text("{}", encoding="utf-8")
        return {
            "run_dir": str(run_dir),
            "report_path": str(report_path),
            "stage_trace_path": str(run_dir / "strategy_stage_trace.csv"),
            "summary": {
                "total_trades": trades,
                "profit_factor": pf,
                "net_profit": 12.0 * float(calls["count"]),
                "win_rate_pct": 55.0,
            },
            "runtime_flow_stats": {
                "blueprint_reject_count": 5,
                "blueprint_reason_histogram": {"STATE_NOT_EXECUTE_READY": 5},
                "blueprint_stage_profile": {
                    "avandra": {"total_elapsed_ms": 10.0},
                    "ghost_sl": {"total_elapsed_ms": 5.0},
                },
                "blueprint_generation_elapsed_ms_avg": 1.25,
                "blueprint_generation_elapsed_ms_max": 2.5,
            },
        }

    monkeypatch.setattr(mod, "run_backtest", fake_run_backtest)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "overnight_backtest_loop.py",
            "--symbols",
            "USDJPY",
            "--iterations",
            "5",
            "--target-trades",
            "200",
            "--target-profit-factor",
            "10",
            "--output-dir",
            str(tmp_path),
            "--run-prefix",
            "TESTLOOP",
        ],
    )

    rc = mod.main()
    assert rc == 0
    assert calls["count"] == 2

    loop_dirs = sorted(tmp_path.glob("TESTLOOP_loop_*"))
    assert loop_dirs
    summary_csv = loop_dirs[-1] / "loop_summary.csv"
    summary_json = loop_dirs[-1] / "loop_summary.json"
    assert summary_csv.exists()
    assert summary_json.exists()

    with summary_csv.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2
    assert rows[-1]["trades"] == "220"
    assert rows[-1]["top_reject_reason"] == "STATE_NOT_EXECUTE_READY"
    assert rows[-1]["top_stage_total_ms"] == "avandra"

    payload = json.loads(summary_json.read_text(encoding="utf-8"))
    assert payload["stop_reason"] == "target_hit"
