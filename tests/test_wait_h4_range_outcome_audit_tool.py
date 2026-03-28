from pathlib import Path
import shutil

import pandas as pd

from tools.wait_h4_range_outcome_audit import build_report


def _write_csv(path: Path, rows: list[dict]) -> None:
    pd.DataFrame(rows).to_csv(path, index=False)


def test_outcome_audit_flags_entry_semantics_as_dominant_issue() -> None:
    root_tmp = Path("tests") / "_tmp_wait_h4_range_outcome_audit"
    if root_tmp.exists():
        shutil.rmtree(root_tmp, ignore_errors=True)
    run_dir = root_tmp / "run"
    raw_dir = run_dir / "raw_data"
    raw_dir.mkdir(parents=True)

    try:
        ts = pd.date_range("2026-01-01T00:00:00Z", periods=15, freq="15min", tz="UTC")
        raw_rows = [
            {"time": ts[0].isoformat(), "open": 100.2, "high": 100.3, "low": 99.9, "close": 100.0},
            {"time": ts[1].isoformat(), "open": 100.0, "high": 100.2, "low": 99.8, "close": 99.9},
            {"time": ts[2].isoformat(), "open": 99.9, "high": 100.1, "low": 99.7, "close": 99.8},
            {"time": ts[3].isoformat(), "open": 99.8, "high": 100.0, "low": 99.7, "close": 99.85},
            {"time": ts[4].isoformat(), "open": 99.85, "high": 100.1, "low": 99.8, "close": 99.92},
            {"time": ts[5].isoformat(), "open": 99.92, "high": 100.0, "low": 99.85, "close": 99.88},
            {"time": ts[6].isoformat(), "open": 99.88, "high": 99.95, "low": 99.78, "close": 99.8},
            {"time": ts[7].isoformat(), "open": 99.8, "high": 100.3, "low": 99.75, "close": 100.2},
            {"time": ts[8].isoformat(), "open": 100.2, "high": 101.1, "low": 100.0, "close": 101.0},
            {"time": ts[9].isoformat(), "open": 101.0, "high": 101.2, "low": 100.8, "close": 101.1},
            {"time": ts[10].isoformat(), "open": 100.4, "high": 100.5, "low": 100.2, "close": 100.45},
            {"time": ts[11].isoformat(), "open": 100.45, "high": 100.6, "low": 100.4, "close": 100.5},
            {"time": ts[12].isoformat(), "open": 100.5, "high": 100.65, "low": 100.45, "close": 100.55},
            {"time": ts[13].isoformat(), "open": 100.55, "high": 100.56, "low": 99.95, "close": 100.0},
            {"time": ts[14].isoformat(), "open": 100.0, "high": 100.1, "low": 99.9, "close": 100.0},
        ]
        _write_csv(raw_dir / "TEST_M15.csv", raw_rows)

        _write_csv(
            run_dir / "blueprint_candle_audit.csv",
            [
                {
                    "time": ts[0].isoformat(),
                    "symbol": "TEST",
                    "final_reason": "SIGNAL_ACCEPTED",
                    "itee_entry_reason": "WAIT_H4_RANGE",
                    "avandra_killzone": "ASIA",
                    "avandra_side": "SELL",
                    "emitted_signal_rearm_key": "TEST|SELL|K1",
                    "emitted_signal_rr": 2.0,
                    "emitted_signal_entry": 100.0,
                    "emitted_signal_sl": 101.0,
                    "emitted_signal_tp1": 98.0,
                },
                {
                    "time": ts[1].isoformat(),
                    "symbol": "TEST",
                    "final_reason": "SIGNAL_ACCEPTED",
                    "itee_entry_reason": "WAIT_H4_RANGE",
                    "avandra_killzone": "ASIA",
                    "avandra_side": "SELL",
                    "emitted_signal_rearm_key": "TEST|SELL|K1",
                    "emitted_signal_rr": 1.9,
                    "emitted_signal_entry": 99.9,
                    "emitted_signal_sl": 101.0,
                    "emitted_signal_tp1": 98.0,
                },
                {
                    "time": ts[11].isoformat(),
                    "symbol": "TEST",
                    "final_reason": "SIGNAL_ACCEPTED",
                    "itee_entry_reason": "WAIT_H4_RANGE",
                    "avandra_killzone": "ASIA",
                    "avandra_side": "BUY",
                    "emitted_signal_rearm_key": "TEST|BUY|K2",
                    "emitted_signal_rr": 2.0,
                    "emitted_signal_entry": 100.5,
                    "emitted_signal_sl": 100.0,
                    "emitted_signal_tp1": 101.5,
                },
            ],
        )

        _write_csv(
            run_dir / "backtest_trades.csv",
            [
                {
                    "ticket": "1",
                    "symbol": "TEST",
                    "side": "SELL",
                    "signal_time": ts[0].isoformat(),
                    "entry_time": ts[1].isoformat(),
                    "exit_time": ts[6].isoformat(),
                    "entry_price": 100.0,
                    "initial_sl": 101.0,
                    "initial_tp": 98.0,
                    "exit_reason": "EDGE_INVALID_AFTER_TIME",
                    "rr_realized": 0.2,
                    "net_pnl": 10.0,
                    "mfe_price": 0.3,
                    "mae_price": 0.2,
                    "duration_bars": 5,
                },
                {
                    "ticket": "2",
                    "symbol": "TEST",
                    "side": "BUY",
                    "signal_time": ts[11].isoformat(),
                    "entry_time": ts[12].isoformat(),
                    "exit_time": ts[13].isoformat(),
                    "entry_price": 100.5,
                    "initial_sl": 100.0,
                    "initial_tp": 101.5,
                    "exit_reason": "stop_loss",
                    "rr_realized": -1.0,
                    "net_pnl": -10.0,
                    "mfe_price": 0.1,
                    "mae_price": 0.55,
                    "duration_bars": 1,
                },
            ],
        )

        _write_csv(
            run_dir / "management_events.csv",
            [
                {
                    "time": ts[1].isoformat(),
                    "event_type": "SIGNAL_DEDUP_BLOCK",
                    "direction": "SELL",
                    "key": "REARM|TEST|SELL|K1",
                },
                {
                    "time": ts[4].isoformat(),
                    "ticket": "1",
                    "event_type": "TIME_MGMT_PROTECT_UPDATE",
                    "reason_code": "",
                    "direction": "SELL",
                },
                {
                    "time": ts[6].isoformat(),
                    "ticket": "1",
                    "event_type": "TIME_MGMT_CLOSE_EDGE_INVALID",
                    "reason_code": "EDGE_INVALID_AFTER_TIME",
                    "direction": "SELL",
                },
            ],
        )

        report = build_report(
            run_dir,
            symbol="TEST",
            timeframe="M15",
            start=pd.Timestamp(ts[0]),
            end=pd.Timestamp(ts[13]),
            grace_bars=2,
        )

        assert "Dominant issue: entry semantic quality dominates this family" in report
        assert "Time management helped on `1` trade(s)" in report
        assert "`1` trade(s) hit stop-loss before leaving grace" in report
        assert "| C2 | 2026-01-01 | SELL | TEST|SELL|K1 | 2 | 1 | 1 |" in report
        assert "SL_BEFORE_TP" in report
        assert "Time management salvaged a weak entry into a small gain." in report
        assert "Stopped out before protection; management had no intervention window." in report
    finally:
        shutil.rmtree(root_tmp, ignore_errors=True)
