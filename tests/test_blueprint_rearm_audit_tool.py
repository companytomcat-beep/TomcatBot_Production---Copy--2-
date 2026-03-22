from pathlib import Path
import json
import shutil

import pandas as pd

from tools.blueprint_rearm_audit import build_report


def _write_csv(path: Path, rows: list[dict]) -> None:
    pd.DataFrame(rows).to_csv(path, index=False)


def test_blueprint_rearm_audit_reconstructs_dedup_family_and_max_open() -> None:
    root_tmp = Path("tests") / "_tmp_blueprint_rearm_audit_tool"
    if root_tmp.exists():
        shutil.rmtree(root_tmp, ignore_errors=True)
    run_dir = root_tmp / "run"
    raw_dir = run_dir / "raw_data"
    try:
        raw_dir.mkdir(parents=True)

        _write_csv(
            run_dir / "blueprint_candle_audit.csv",
            [
                {
                    "time": "2026-02-09T12:15:00+00:00",
                    "symbol": "TEST",
                    "final_reason": "SIGNAL_ACCEPTED",
                    "final_direction": "BUY",
                    "emitted_signal_entry": "100.10",
                    "emitted_signal_sl": "99.60",
                    "emitted_signal_id": "bp-test-1-buy",
                    "emitted_signal_setup_type": "BLUEPRINT",
                },
                {
                    "time": "2026-02-09T12:30:00+00:00",
                    "symbol": "TEST",
                    "final_reason": "SIGNAL_ACCEPTED",
                    "final_direction": "BUY",
                    "emitted_signal_entry": "100.30",
                    "emitted_signal_sl": "99.80",
                    "emitted_signal_id": "bp-test-2-buy",
                    "emitted_signal_setup_type": "BLUEPRINT",
                },
                {
                    "time": "2026-02-09T12:45:00+00:00",
                    "symbol": "TEST",
                    "final_reason": "SIGNAL_ACCEPTED",
                    "final_direction": "BUY",
                    "emitted_signal_entry": "100.55",
                    "emitted_signal_sl": "100.00",
                    "emitted_signal_id": "bp-test-3-buy",
                    "emitted_signal_setup_type": "BLUEPRINT",
                },
            ],
        )

        _write_csv(
            run_dir / "backtest_trades.csv",
            [
                {
                    "ticket": "10",
                    "symbol": "TEST",
                    "side": "BUY",
                    "signal_time": "2026-02-09T11:45:00+00:00",
                    "entry_time": "2026-02-09T12:00:00+00:00",
                    "exit_time": "2026-02-09T13:00:00+00:00",
                },
                {
                    "ticket": "11",
                    "symbol": "TEST",
                    "side": "BUY",
                    "signal_time": "2026-02-09T12:15:00+00:00",
                    "entry_time": "2026-02-09T12:15:00+00:00",
                    "exit_time": "2026-02-09T13:00:00+00:00",
                },
                {
                    "ticket": "12",
                    "symbol": "TEST",
                    "side": "BUY",
                    "signal_time": "2026-02-09T12:30:00+00:00",
                    "entry_time": "2026-02-09T12:30:00+00:00",
                    "exit_time": "2026-02-09T13:00:00+00:00",
                },
            ],
        )

        _write_csv(
            raw_dir / "TEST_M15.csv",
            [
                {"time": "2026-02-09T11:30:00+00:00", "open": "99.8", "high": "100.0", "low": "99.7", "close": "99.9"},
                {"time": "2026-02-09T11:45:00+00:00", "open": "99.9", "high": "100.1", "low": "99.8", "close": "100.0"},
                {"time": "2026-02-09T12:00:00+00:00", "open": "100.0", "high": "100.2", "low": "99.9", "close": "100.05"},
                {"time": "2026-02-09T12:15:00+00:00", "open": "100.05", "high": "100.2", "low": "100.0", "close": "100.10"},
                {"time": "2026-02-09T12:30:00+00:00", "open": "100.10", "high": "100.35", "low": "100.08", "close": "100.30"},
                {"time": "2026-02-09T12:45:00+00:00", "open": "100.30", "high": "100.60", "low": "100.25", "close": "100.55"},
            ],
        )

        (run_dir / "backtest_report.json").write_text(
            json.dumps({"runtime_flow_stats": {"max_open_trades": 2}}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        report = build_report(
            run_dir,
            symbol="TEST",
            timeframe="M15",
            start="2026-02-09T12:15:00+00:00",
            end="2026-02-09T12:45:00+00:00",
            direction="BUY",
        )

        assert "Accepted blueprint signals: `3`" in report
        assert "Executed trades linked by signal time: `2`" in report
        assert "Accepted signals without a trade link: `1`" in report
        assert "Configured max open trades: `2`" in report
        assert "Unique effective dedup keys: `3 / 3`" in report
        assert "Unique fallback dedup keys without `signal_id`: `1 / 3`" in report
        assert "Unique setup-family keys: `3 / 3`" in report
        assert "Accepted rows inferred to have hit the global max-open cap: `1`" in report
        assert "LIKELY_MAX_OPEN_CAP" in report
    finally:
        shutil.rmtree(root_tmp, ignore_errors=True)
