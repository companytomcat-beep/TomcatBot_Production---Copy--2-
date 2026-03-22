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


def test_blueprint_rearm_audit_prefers_explicit_rearm_and_family_keys() -> None:
    root_tmp = Path("tests") / "_tmp_blueprint_rearm_audit_tool_explicit"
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
                    "time": "2026-02-18T08:00:00+00:00",
                    "symbol": "TEST",
                    "final_reason": "SIGNAL_ACCEPTED",
                    "final_direction": "SELL",
                    "emitted_signal_entry": "153.448",
                    "emitted_signal_sl": "153.769",
                    "emitted_signal_id": "bp-test-1-sell",
                    "emitted_signal_setup_type": "BLUEPRINT",
                    "emitted_signal_rearm_key": "TEST|SELL|BLUEPRINT|M15|OB_FVG|153.220000|153.254000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT",
                    "emitted_signal_setup_family_key": "TEST|SELL|BLUEPRINT|M15|OB_FVG|153.220000|153.254000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT",
                },
                {
                    "time": "2026-02-18T08:15:00+00:00",
                    "symbol": "TEST",
                    "final_reason": "SIGNAL_ACCEPTED",
                    "final_direction": "SELL",
                    "emitted_signal_entry": "153.461",
                    "emitted_signal_sl": "153.769",
                    "emitted_signal_id": "bp-test-2-sell",
                    "emitted_signal_setup_type": "BLUEPRINT",
                    "emitted_signal_rearm_key": "TEST|SELL|BLUEPRINT|M15|OB_FVG|153.220000|153.254000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT",
                    "emitted_signal_setup_family_key": "TEST|SELL|BLUEPRINT|M15|OB_FVG|153.220000|153.254000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT",
                },
                {
                    "time": "2026-02-18T08:30:00+00:00",
                    "symbol": "TEST",
                    "final_reason": "SIGNAL_ACCEPTED",
                    "final_direction": "SELL",
                    "emitted_signal_entry": "153.430",
                    "emitted_signal_sl": "153.765",
                    "emitted_signal_id": "bp-test-3-sell",
                    "emitted_signal_setup_type": "BLUEPRINT",
                    "emitted_signal_rearm_key": "TEST|SELL|BLUEPRINT|M15|OB_FVG|153.220000|153.254000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT",
                    "emitted_signal_setup_family_key": "TEST|SELL|BLUEPRINT|M15|OB_FVG|153.220000|153.254000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT",
                },
            ],
        )

        _write_csv(
            run_dir / "backtest_trades.csv",
            [
                {
                    "ticket": "20",
                    "symbol": "TEST",
                    "side": "SELL",
                    "signal_time": "2026-02-18T08:00:00+00:00",
                    "entry_time": "2026-02-18T08:15:00+00:00",
                    "exit_time": "2026-02-18T10:30:00+00:00",
                },
            ],
        )

        _write_csv(
            run_dir / "management_events.csv",
            [
                {
                    "time": "2026-02-18T08:15:00+00:00",
                    "symbol": "TEST",
                    "event_type": "SIGNAL_DEDUP_BLOCK",
                    "reason": "COOLDOWN_ACTIVE",
                    "direction": "SELL",
                    "key": "REARM|TEST|SELL|BLUEPRINT|M15|OB_FVG|153.220000|153.254000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT",
                    "cooldown_remaining": "11",
                },
                {
                    "time": "2026-02-18T08:30:00+00:00",
                    "symbol": "TEST",
                    "event_type": "SIGNAL_DEDUP_BLOCK",
                    "reason": "COOLDOWN_ACTIVE",
                    "direction": "SELL",
                    "key": "REARM|TEST|SELL|BLUEPRINT|M15|OB_FVG|153.220000|153.254000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT",
                    "cooldown_remaining": "10",
                },
            ],
        )

        _write_csv(
            raw_dir / "TEST_M15.csv",
            [
                {"time": "2026-02-18T07:45:00+00:00", "open": "153.44", "high": "153.52", "low": "153.42", "close": "153.45"},
                {"time": "2026-02-18T08:00:00+00:00", "open": "153.45", "high": "153.52", "low": "153.44", "close": "153.46"},
                {"time": "2026-02-18T08:15:00+00:00", "open": "153.46", "high": "153.48", "low": "153.40", "close": "153.43"},
                {"time": "2026-02-18T08:30:00+00:00", "open": "153.43", "high": "153.51", "low": "153.40", "close": "153.45"},
            ],
        )

        (run_dir / "backtest_report.json").write_text(
            json.dumps({"runtime_flow_stats": {"max_open_trades": 10}}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        report = build_report(
            run_dir,
            symbol="TEST",
            timeframe="M15",
            start="2026-02-18T08:00:00+00:00",
            end="2026-02-18T08:30:00+00:00",
            direction="SELL",
        )

        assert "Unique effective dedup keys: `1 / 3`" in report
        assert "Unique setup-family keys: `1 / 3`" in report
        assert "Accepted rows carrying explicit rearm keys: `3`" in report
        assert "Accepted rows carrying explicit setup-family keys: `3`" in report
        assert "Accepted-yet-unexecuted rows with direct block links: `2 / 2`" in report
        assert "Accepted-yet-unexecuted rows still unresolved after direct matching: `0`" in report
        assert "SIGNAL_DEDUP_BLOCK / COOLDOWN_ACTIVE: `2`" in report
        assert "EVENT_KEY_EXACT" in report
        assert "DIRECT_EVENT_LINKED" in report
        assert "REARM|TEST|SELL|BLUEPRINT|M15|OB_FVG|153.220000|153.254000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT" in report
    finally:
        shutil.rmtree(root_tmp, ignore_errors=True)


def test_blueprint_rearm_audit_reports_executed_trade_outcomes() -> None:
    root_tmp = Path("tests") / "_tmp_blueprint_rearm_audit_tool_executed"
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
                    "time": "2026-02-18T08:00:00+00:00",
                    "symbol": "TEST",
                    "final_reason": "SIGNAL_ACCEPTED",
                    "final_direction": "SELL",
                    "emitted_signal_entry": "153.460",
                    "emitted_signal_sl": "153.768",
                    "emitted_signal_rr": "1.31",
                    "emitted_signal_id": "bp-test-1-sell",
                    "emitted_signal_setup_type": "BLUEPRINT",
                    "emitted_signal_rearm_key": "TEST|SELL|BLUEPRINT|M15|OB_FVG|153.546000|153.546000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT",
                    "emitted_signal_setup_family_key": "TEST|SELL|BLUEPRINT|M15|OB_FVG|153.546000|153.546000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT",
                    "emitted_signal_blueprint_killzone": "ASIA",
                    "emitted_signal_blueprint_bias": "Choppy_Wait",
                    "itee_entry_reason": "D1_RANGE",
                    "itee_combined_bias": "Choppy_Wait",
                    "avandra_h4_zone": "PREMIUM",
                    "avandra_killzone": "ASIA",
                    "itee_json": json.dumps(
                        {
                            "tes": 54.963868652114584,
                            "phase": "Near Exhaustion",
                            "labels": {"D1": "RANGE", "H4": "RANGE", "H1": "UP"},
                            "uncertain_regime": True,
                        }
                    ),
                    "orchestrator_json": json.dumps(
                        {
                            "entry_zone": {"bottom": 153.546, "top": 153.546, "kind": "OB_FVG", "tf": "M15"},
                            "size_factor": 0.5,
                            "reasons": ["SOFT_UNCERTAIN_REGIME"],
                        }
                    ),
                },
                {
                    "time": "2026-02-18T08:15:00+00:00",
                    "symbol": "TEST",
                    "final_reason": "SIGNAL_ACCEPTED",
                    "final_direction": "SELL",
                    "emitted_signal_entry": "153.433",
                    "emitted_signal_sl": "153.768",
                    "emitted_signal_rr": "1.12",
                    "emitted_signal_id": "bp-test-2-sell",
                    "emitted_signal_setup_type": "BLUEPRINT",
                    "emitted_signal_rearm_key": "TEST|SELL|BLUEPRINT|M15|OB_FVG|153.523000|153.523000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT",
                    "emitted_signal_setup_family_key": "TEST|SELL|BLUEPRINT|M15|OB_FVG|153.523000|153.523000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT",
                    "emitted_signal_blueprint_killzone": "ASIA",
                    "emitted_signal_blueprint_bias": "Choppy_Wait",
                    "itee_entry_reason": "D1_RANGE",
                    "itee_combined_bias": "Choppy_Wait",
                    "avandra_h4_zone": "PREMIUM",
                    "avandra_killzone": "ASIA",
                    "itee_json": json.dumps(
                        {
                            "tes": 51.25970820296448,
                            "phase": "Near Exhaustion",
                            "labels": {"D1": "RANGE", "H4": "RANGE", "H1": "UP"},
                            "uncertain_regime": True,
                        }
                    ),
                    "orchestrator_json": json.dumps(
                        {
                            "entry_zone": {"bottom": 153.523, "top": 153.523, "kind": "OB_FVG", "tf": "M15"},
                            "size_factor": 0.5,
                            "reasons": ["SOFT_UNCERTAIN_REGIME"],
                        }
                    ),
                },
            ],
        )

        _write_csv(
            run_dir / "backtest_trades.csv",
            [
                {
                    "ticket": "31",
                    "symbol": "TEST",
                    "side": "SELL",
                    "signal_time": "2026-02-18T08:00:00+00:00",
                    "entry_time": "2026-02-18T08:15:00+00:00",
                    "exit_time": "2026-02-18T10:30:00+00:00",
                    "entry_price": "153.461",
                    "exit_price": "153.769",
                    "initial_sl": "153.769",
                    "initial_tp": "153.057",
                    "net_pnl": "-13.54",
                    "exit_reason": "stop_loss",
                    "duration_bars": "10",
                    "mfe_price": "0.078",
                    "mae_price": "0.316",
                    "rr_realized": "-0.876",
                    "trail_updates_count": "0",
                    "be_updates_count": "0",
                    "sltp_modifications": "0",
                    "last_sl_update_reason": "",
                },
                {
                    "ticket": "32",
                    "symbol": "TEST",
                    "side": "SELL",
                    "signal_time": "2026-02-18T08:15:00+00:00",
                    "entry_time": "2026-02-18T08:30:00+00:00",
                    "exit_time": "2026-02-18T10:30:00+00:00",
                    "entry_price": "153.430",
                    "exit_price": "153.765",
                    "initial_sl": "153.765",
                    "initial_tp": "153.053",
                    "net_pnl": "-14.73",
                    "exit_reason": "stop_loss",
                    "duration_bars": "9",
                    "mfe_price": "0.047",
                    "mae_price": "0.347",
                    "rr_realized": "-0.952",
                    "trail_updates_count": "0",
                    "be_updates_count": "0",
                    "sltp_modifications": "0",
                    "last_sl_update_reason": "",
                },
            ],
        )

        _write_csv(
            run_dir / "management_events.csv",
            [
                {
                    "time": "2026-02-18T09:15:00+00:00",
                    "ticket": "31",
                    "symbol": "TEST",
                    "event_type": "TIME_MGMT_PROTECT_UPDATE",
                    "reason": "TIME_MGMT_PROTECT",
                    "direction": "",
                    "key": "",
                    "cooldown_remaining": "",
                },
            ],
        )

        _write_csv(
            raw_dir / "TEST_M15.csv",
            [
                {"time": "2026-02-18T07:45:00+00:00", "open": "153.44", "high": "153.52", "low": "153.42", "close": "153.45"},
                {"time": "2026-02-18T08:00:00+00:00", "open": "153.45", "high": "153.52", "low": "153.44", "close": "153.46"},
                {"time": "2026-02-18T08:15:00+00:00", "open": "153.46", "high": "153.48", "low": "153.40", "close": "153.43"},
                {"time": "2026-02-18T08:30:00+00:00", "open": "153.43", "high": "153.51", "low": "153.40", "close": "153.45"},
                {"time": "2026-02-18T08:45:00+00:00", "open": "153.45", "high": "153.47", "low": "153.38", "close": "153.41"},
                {"time": "2026-02-18T09:00:00+00:00", "open": "153.41", "high": "153.54", "low": "153.409", "close": "153.531"},
                {"time": "2026-02-18T10:30:00+00:00", "open": "153.648", "high": "153.777", "low": "153.628", "close": "153.770"},
            ],
        )

        (run_dir / "backtest_report.json").write_text(
            json.dumps({"runtime_flow_stats": {"max_open_trades": 10}}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        report = build_report(
            run_dir,
            symbol="TEST",
            timeframe="M15",
            start="2026-02-18T08:00:00+00:00",
            end="2026-02-18T08:15:00+00:00",
            direction="SELL",
        )

        assert "## Executed Trade Outcomes" in report
        assert "Distinct executed effective dedup keys: `2 / 2`" in report
        assert "Executed trades exiting via stop-loss: `2 / 2`" in report
        assert "Executed trades with any protect update event: `1 / 2`" in report
        assert "Executed trades with any stop-loss movement: `0 / 2`" in report
        assert "Distinct executed exit timestamps: `1 / 2`" in report
        assert "Dominant executed exit timestamp: `2026-02-18T10:30:00+00:00` (`2` trades)" in report
        assert "## Accepted ITEE Regime Context" in report
        assert "Dominant ITEE phase on accepted rows: `Near Exhaustion` `2 / 2`" in report
        assert "Accepted rows carrying ITEE uncertain regime: `2 / 2`" in report
        assert "Accepted rows carrying `SOFT_UNCERTAIN_REGIME`: `2 / 2`" in report
        assert "Accepted rows sharing ITEE label signature: `RANGE / RANGE / UP` `2 / 2`" in report
        assert "Accepted ITEE TES span: `51.260 .. 54.964`" in report
        assert "Accepted orchestrator size-factor span: `0.500 .. 0.500`" in report
        assert "Dominant accepted reason signature: `SOFT_UNCERTAIN_REGIME` `2 / 2`" in report
        assert "## Executed Setup Structure" in report
        assert "Shared blueprint killzone: `ASIA` `2 / 2`" in report
        assert "Shared ITEE entry reason: `D1_RANGE` `2 / 2`" in report
        assert "Shared blueprint bias: `Choppy_Wait` `2 / 2`" in report
        assert "Shared H4 zone: `PREMIUM` `2 / 2`" in report
        assert "Executed rows carrying `SOFT_UNCERTAIN_REGIME`: `2 / 2`" in report
        assert "Executed emitted entries already outside their entry zone in trade direction: `2 / 2`" in report
        assert "Raw path reaching TP1 before exit: `0 / 2`" in report
        assert "## Common Exit Candle Context" in report
        assert "Dominant exit candle on `M15`: `2026-02-18T10:30:00+00:00` O/H/L/C `153.648 / 153.777 / 153.628 / 153.770`" in report
        assert "Executed SL band: `153.765 .. 153.769`" in report
        assert "Dominant exit candle swept the full executed SL band: `yes`" in report
        assert "| 2026-02-18T08:00:00+00:00 | 54.964 | Near Exhaustion | RANGE | RANGE | UP | yes | 0.500 | SOFT_UNCERTAIN_REGIME |" in report
        assert "| 2026-02-18T08:15:00+00:00 | 51.260 | Near Exhaustion | RANGE | RANGE | UP | yes | 0.500 | SOFT_UNCERTAIN_REGIME |" in report
        assert "| 2026-02-18T08:00:00+00:00 | 31 | REARM|TEST|SELL|BLUEPRINT|M15|OB_FVG|153.546000|153.546000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT |" in report
        assert "| 2026-02-18T08:15:00+00:00 | 32 | REARM|TEST|SELL|BLUEPRINT|M15|OB_FVG|153.523000|153.523000|PREMIUM|ASIA|D1_RANGE|CHOPPY_WAIT |" in report
        assert "| 2026-02-18T08:00:00+00:00 | 31 | M15 | OB_FVG | 153.546 | 153.546 | 153.460 | 153.769 | 153.057 | PREMIUM | ASIA | D1_RANGE | Choppy_Wait | yes | no |" in report
    finally:
        shutil.rmtree(root_tmp, ignore_errors=True)
