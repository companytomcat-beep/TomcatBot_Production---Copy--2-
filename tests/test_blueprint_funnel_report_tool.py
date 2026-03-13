from __future__ import annotations

import csv
import json
from pathlib import Path

from tools import blueprint_funnel_report as mod


def test_build_rows_and_outputs(tmp_path: Path) -> None:
    run_dir = tmp_path / "run_x"
    run_dir.mkdir(parents=True, exist_ok=True)
    report_path = run_dir / "backtest_report.json"
    trades_path = run_dir / "backtest_trades.csv"

    report = {
        "run_metadata": {"symbols": ["EURUSD", "GBPUSD"]},
        "runtime_flow_stats": {
            "blueprint_reason_histogram": {"STATE_NOT_EXECUTE_READY": 12, "WAIT_H4_RANGE": 3},
            "blueprint_funnel_by_symbol": {
                "EURUSD": {"detected": 10, "accepted": 4, "rejected": 6, "reason_histogram": {"STATE_NOT_EXECUTE_READY": 6}},
                "GBPUSD": {"detected": 8, "accepted": 2, "rejected": 6, "reason_histogram": {"WAIT_H4_RANGE": 3}},
            },
            "signals_generated_by_symbol": {"EURUSD": 4, "GBPUSD": 2},
            "signals_scheduled_by_symbol": {"EURUSD": 3, "GBPUSD": 1},
            "orders_executed_by_symbol": {"EURUSD": 2, "GBPUSD": 1},
        },
    }
    report_path.write_text(json.dumps(report), encoding="utf-8")

    with trades_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["symbol", "net_pnl"])
        w.writeheader()
        w.writerow({"symbol": "EURUSD", "net_pnl": "10.0"})
        w.writerow({"symbol": "EURUSD", "net_pnl": "-5.0"})
        w.writerow({"symbol": "GBPUSD", "net_pnl": "0.0"})

    rows = mod._build_rows(report, mod._load_trades_summary_by_symbol(trades_path))
    assert len(rows) == 2
    eur = [r for r in rows if r["symbol"] == "EURUSD"][0]
    assert eur["detected"] == 10
    assert eur["accepted"] == 4
    assert eur["scheduled"] == 3
    assert eur["executed"] == 2
    assert eur["trades_total"] == 2
    assert eur["wins"] == 1
    assert eur["losses"] == 1

    out_csv = tmp_path / "funnel.csv"
    out_md = tmp_path / "runbook.md"
    mod._write_csv(rows, out_csv)
    mod._write_runbook(report, out_md)
    assert out_csv.exists()
    assert out_md.exists()
    md = out_md.read_text(encoding="utf-8")
    assert "STATE_NOT_EXECUTE_READY" in md
    assert "strategy_blueprint.state_soft_entry_enabled" in md
