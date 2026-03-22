from pathlib import Path
import shutil

from tools.wait_h4_range_candidate_audit import build_report


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    headers: list[str] = []
    for row in rows:
        for key in row.keys():
            if key not in headers:
                headers.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(",".join(headers) + "\n")
        for row in rows:
            values = []
            for key in headers:
                value = str(row.get(key, "")).replace('"', '""')
                if any(ch in value for ch in [",", "\n", '"']):
                    value = f'"{value}"'
                values.append(value)
            handle.write(",".join(values) + "\n")


def test_wait_h4_range_audit_splits_clean_and_unsafe_clusters() -> None:
    root_tmp = Path("tests") / "_tmp_wait_h4_range_candidate_audit_tool"
    if root_tmp.exists():
        shutil.rmtree(root_tmp, ignore_errors=True)
    run_dir = root_tmp / "run"
    try:
        _write_csv(
            run_dir / "blueprint_candle_audit.csv",
            [
                {
                    "time": "2026-01-21T08:30:00+00:00",
                    "symbol": "TEST",
                    "final_state": "EXECUTE_READY",
                    "final_reason": "WAIT_H4_RANGE",
                    "itee_entry_reason": "WAIT_H4_RANGE",
                    "itee_phase": "Weakening",
                    "itee_combined_bias": "Conflict",
                    "avandra_status": "SET-READY",
                    "avandra_side": "SELL",
                    "avandra_score": "69",
                    "avandra_killzone": "ASIA",
                    "ghost_coherence_failed": "False",
                    "orchestrator_entry": "101.40",
                    "orchestrator_sl": "101.80",
                    "orchestrator_tp1": "99.00",
                    "orchestrator_rr": "1.846",
                    "avandra_json": '{"entry_zone": {"bottom": 100.00, "top": 101.00, "tf": "M15", "kind": "OB_FVG"}, "execution_entry": 100.50, "execution_sl": 101.80, "execution_tp": [99.00], "execution_side": "SELL"}',
                },
                {
                    "time": "2026-01-22T15:30:00+00:00",
                    "symbol": "TEST",
                    "final_state": "EXECUTE_READY",
                    "final_reason": "WAIT_H4_RANGE",
                    "itee_entry_reason": "WAIT_H4_RANGE",
                    "itee_phase": "Weakening",
                    "itee_combined_bias": "Conflict",
                    "avandra_status": "SET-READY",
                    "avandra_side": "SELL",
                    "avandra_score": "69",
                    "avandra_killzone": "NY",
                    "ghost_coherence_failed": "True",
                    "orchestrator_entry": "201.60",
                    "orchestrator_sl": "200.80",
                    "orchestrator_tp1": "199.00",
                    "orchestrator_rr": "",
                    "avandra_json": '{"entry_zone": {"bottom": 200.00, "top": 201.00, "tf": "M15", "kind": "OB_FVG"}, "execution_entry": 200.50, "execution_sl": 200.80, "execution_tp": [199.00], "execution_side": "SELL"}',
                },
            ],
        )
        _write_csv(
            run_dir / "raw_data" / "TEST_M15.csv",
            [
                {"time": "2026-01-21T08:30:00+00:00", "open": "101.45", "high": "101.50", "low": "101.20", "close": "101.40"},
                {"time": "2026-01-21T08:45:00+00:00", "open": "101.35", "high": "101.36", "low": "100.90", "close": "101.00"},
                {"time": "2026-01-21T09:00:00+00:00", "open": "101.00", "high": "101.05", "low": "100.10", "close": "100.30"},
                {"time": "2026-01-21T09:15:00+00:00", "open": "100.25", "high": "100.30", "low": "98.90", "close": "99.10"},
                {"time": "2026-01-22T15:30:00+00:00", "open": "201.55", "high": "201.70", "low": "201.40", "close": "201.60"},
                {"time": "2026-01-22T15:45:00+00:00", "open": "201.58", "high": "201.62", "low": "201.30", "close": "201.50"},
                {"time": "2026-01-22T16:00:00+00:00", "open": "201.45", "high": "201.10", "low": "200.40", "close": "200.60"},
                {"time": "2026-01-22T16:15:00+00:00", "open": "200.60", "high": "200.70", "low": "198.90", "close": "199.20"},
            ],
        )

        report = build_report(run_dir, symbol="TEST", timeframe="M15")

        assert "Candidate rows found: `2`" in report
        assert "Signal-close RR remained market-valid: `1 / 2 (50.00%)`" in report
        assert "Signal-close market-style rows reaching `TP1_BEFORE_SL`: `1 / 2 (50.00%)`" in report
        assert "Signal-close market-style rows with invalid geometry: `1 / 2 (50.00%)`" in report
        assert "Rows carrying Ghost coherence failure: `1 / 2 (50.00%)`" in report
        assert "2026-01-21 | ASIA" in report
        assert "2026-01-22 | NY" in report
        assert "TP1_BEFORE_SL" in report
        assert "INVALID_SIGNAL_CLOSE_GEOMETRY" in report
        assert "ENTRY_TOUCH_BAR_SL_OVERLAP" in report
        assert "immediate signal-close market entry" in report
        assert "The family is not homogeneous" in report
    finally:
        shutil.rmtree(root_tmp, ignore_errors=True)
