from pathlib import Path
import shutil

import pandas as pd

from tools.signal_fill_bridge_audit import build_report, build_summary_report


def _write_csv(path: Path, rows: list[dict]) -> None:
    pd.DataFrame(rows).to_csv(path, index=False)


def test_signal_fill_bridge_audit_explains_market_fill_drift() -> None:
    root_tmp = Path("tests") / "_tmp_signal_fill_bridge_audit_tool"
    if root_tmp.exists():
        shutil.rmtree(root_tmp, ignore_errors=True)
    run_dir = root_tmp / "run"
    raw_dir = run_dir / "raw_data"
    try:
        raw_dir.mkdir(parents=True)

        _write_csv(
            run_dir / "backtest_trades.csv",
            [
                {
                    "ticket": "15",
                    "symbol": "TEST",
                    "side": "BUY",
                    "signal_time": "2026-02-09T12:00:00+00:00",
                    "entry_time": "2026-02-09T12:15:00+00:00",
                    "entry_price": "100.500",
                    "initial_sl": "97.500",
                    "initial_tp": "103.500",
                    "exit_reason": "stop_loss",
                    "rr_realized": "-1.0",
                    "duration_bars": "6",
                    "net_pnl": "-30.0",
                }
            ],
        )
        _write_csv(
            run_dir / "trade_execution_audit.csv",
            [
                {
                    "timestamp": "2026-02-09T12:15:00+00:00",
                    "symbol": "TEST",
                    "direction": "BUY",
                    "signal_entry": "102.000",
                    "fill_price_open": "100.500",
                    "sl": "97.500",
                    "tp": "103.500",
                    "rr_ratio": "1.0",
                    "post_fill_reanchor_applied": "True",
                }
            ],
        )
        _write_csv(
            run_dir / "blueprint_candle_audit.csv",
            [
                {
                    "time": "2026-02-09T12:00:00+00:00",
                    "symbol": "TEST",
                    "final_reason": "SIGNAL_ACCEPTED",
                    "avandra_status": "SET-READY",
                    "avandra_score": "79",
                    "avandra_h4_zone": "DISCOUNT",
                    "avandra_killzone": "ASIA",
                    "ghost_risk_status": "OK",
                    "ghost_sl": "",
                    "itee_combined_bias": "Choppy_Wait",
                    "itee_entry_ready": "False",
                    "itee_entry_reason": "D1_RANGE",
                    "emitted_signal_entry": "102.000",
                    "emitted_signal_sl": "99.000",
                    "emitted_signal_tp1": "105.000",
                    "emitted_signal_rr": "1.0",
                    "emitted_signal_json": '{"entry": 102.0, "sl": 99.0, "tp1": 105.0, "rr": 1.0}',
                    "avandra_json": '{"entry_zone": {"bottom": 101.9, "top": 102.1, "tf": "M15", "kind": "OB_FVG"}}',
                    "ghost_sl_json": '{"risk_status": "OK"}',
                    "itee_json": '{"entry_reason": "D1_RANGE"}',
                }
            ],
        )
        _write_csv(
            raw_dir / "TEST_M15.csv",
            [
                {
                    "time": "2026-02-09T12:00:00+00:00",
                    "open": "100.0",
                    "high": "101.0",
                    "low": "99.7",
                    "close": "100.2",
                },
                {
                    "time": "2026-02-09T12:15:00+00:00",
                    "open": "100.5",
                    "high": "100.9",
                    "low": "100.2",
                    "close": "100.4",
                },
            ],
        )

        report = build_report(
            run_dir,
            symbol="TEST",
            timeframe="M15",
            signal_time="2026-02-09T12:00:00+00:00",
        )

        assert "outside both the signal bar and the next execution bar" in report
        assert "Post-fill re-anchor applied: `yes`" in report
        assert "Risk distance preserved: `yes`" in report
        assert "Emitted entry sat `1.000` away from the signal bar range." in report
        assert "Emitted entry sat `1.100` away from the execution bar range." in report
        assert "Next-bar fill shifted the trade entry by `-1.500`" in report
    finally:
        shutil.rmtree(root_tmp, ignore_errors=True)


def test_signal_fill_bridge_summary_counts_contract_mismatch_frequency() -> None:
    root_tmp = Path("tests") / "_tmp_signal_fill_bridge_audit_tool"
    if root_tmp.exists():
        shutil.rmtree(root_tmp, ignore_errors=True)
    run_dir = root_tmp / "run"
    raw_dir = run_dir / "raw_data"
    try:
        raw_dir.mkdir(parents=True)

        _write_csv(
            run_dir / "backtest_trades.csv",
            [
                {
                    "ticket": "15",
                    "symbol": "TEST",
                    "side": "BUY",
                    "signal_time": "2026-02-09T12:00:00+00:00",
                    "entry_time": "2026-02-09T12:15:00+00:00",
                    "entry_price": "100.500",
                    "initial_sl": "97.500",
                    "initial_tp": "103.500",
                    "exit_reason": "stop_loss",
                    "rr_realized": "-1.0",
                    "duration_bars": "6",
                    "net_pnl": "-30.0",
                },
                {
                    "ticket": "16",
                    "symbol": "TEST",
                    "side": "SELL",
                    "signal_time": "2026-02-10T08:00:00+00:00",
                    "entry_time": "2026-02-10T08:15:00+00:00",
                    "entry_price": "99.400",
                    "initial_sl": "100.000",
                    "initial_tp": "98.800",
                    "exit_reason": "take_profit",
                    "rr_realized": "1.0",
                    "duration_bars": "2",
                    "net_pnl": "12.0",
                },
            ],
        )
        _write_csv(
            run_dir / "trade_execution_audit.csv",
            [
                {
                    "timestamp": "2026-02-09T12:15:00+00:00",
                    "symbol": "TEST",
                    "direction": "BUY",
                    "signal_entry": "102.000",
                    "fill_price_open": "100.500",
                    "sl": "97.500",
                    "tp": "103.500",
                    "rr_ratio": "1.0",
                    "post_fill_reanchor_applied": "True",
                },
                {
                    "timestamp": "2026-02-10T08:15:00+00:00",
                    "symbol": "TEST",
                    "direction": "SELL",
                    "signal_entry": "99.400",
                    "fill_price_open": "99.400",
                    "sl": "100.000",
                    "tp": "98.800",
                    "rr_ratio": "1.0",
                    "post_fill_reanchor_applied": "False",
                },
            ],
        )
        _write_csv(
            run_dir / "blueprint_candle_audit.csv",
            [
                {
                    "time": "2026-02-09T12:00:00+00:00",
                    "symbol": "TEST",
                    "final_reason": "SIGNAL_ACCEPTED",
                    "avandra_status": "SET-READY",
                    "avandra_score": "79",
                    "avandra_h4_zone": "DISCOUNT",
                    "avandra_killzone": "ASIA",
                    "ghost_risk_status": "OK",
                    "ghost_sl": "",
                    "itee_combined_bias": "Choppy_Wait",
                    "itee_entry_ready": "False",
                    "itee_entry_reason": "D1_RANGE",
                    "emitted_signal_entry": "102.000",
                    "emitted_signal_sl": "99.000",
                    "emitted_signal_tp1": "105.000",
                    "emitted_signal_rr": "1.0",
                    "emitted_signal_json": '{"entry": 102.0, "sl": 99.0, "tp1": 105.0, "rr": 1.0}',
                    "avandra_json": '{"entry_zone": {"bottom": 101.9, "top": 102.1, "tf": "M15", "kind": "OB_FVG"}}',
                    "ghost_sl_json": '{"risk_status": "OK"}',
                    "itee_json": '{"entry_reason": "D1_RANGE"}',
                },
                {
                    "time": "2026-02-10T08:00:00+00:00",
                    "symbol": "TEST",
                    "final_reason": "SIGNAL_ACCEPTED",
                    "avandra_status": "SET-READY",
                    "avandra_score": "92",
                    "avandra_h4_zone": "PREMIUM",
                    "avandra_killzone": "LONDON",
                    "ghost_risk_status": "OK",
                    "ghost_sl": "",
                    "itee_combined_bias": "Trend_Down",
                    "itee_entry_ready": "True",
                    "itee_entry_reason": "OK",
                    "emitted_signal_entry": "99.400",
                    "emitted_signal_sl": "100.000",
                    "emitted_signal_tp1": "98.800",
                    "emitted_signal_rr": "1.0",
                    "emitted_signal_json": '{"entry": 99.4, "sl": 100.0, "tp1": 98.8, "rr": 1.0}',
                    "avandra_json": '{"entry_zone": {"bottom": 99.3, "top": 99.5, "tf": "M15", "kind": "OB_FVG"}}',
                    "ghost_sl_json": '{"risk_status": "OK"}',
                    "itee_json": '{"entry_reason": "OK"}',
                },
            ],
        )
        _write_csv(
            raw_dir / "TEST_M15.csv",
            [
                {
                    "time": "2026-02-09T12:00:00+00:00",
                    "open": "100.0",
                    "high": "101.0",
                    "low": "99.7",
                    "close": "100.2",
                },
                {
                    "time": "2026-02-09T12:15:00+00:00",
                    "open": "100.5",
                    "high": "100.9",
                    "low": "100.2",
                    "close": "100.4",
                },
                {
                    "time": "2026-02-10T08:00:00+00:00",
                    "open": "99.6",
                    "high": "99.7",
                    "low": "99.3",
                    "close": "99.5",
                },
                {
                    "time": "2026-02-10T08:15:00+00:00",
                    "open": "99.4",
                    "high": "99.5",
                    "low": "99.0",
                    "close": "99.1",
                },
            ],
        )

        report = build_summary_report(
            run_dir,
            symbol="TEST",
            timeframe="M15",
            top=5,
        )

        assert "Trades found: `2`" in report
        assert "Joined signal/execution cases: `2 / 2`" in report
        assert "Fill differed from emitted entry: `1 / 2 (50.00%)`" in report
        assert "Post-fill re-anchor applied: `1 / 2 (50.00%)`" in report
        assert "Emitted entry outside both bars: `1 / 2 (50.00%)`" in report
        assert "`2026-02-09`: `1` outside-both cases" in report
    finally:
        shutil.rmtree(root_tmp, ignore_errors=True)
