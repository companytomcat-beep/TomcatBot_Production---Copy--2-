from pathlib import Path
import shutil

from tools.blocked_candidate_audit import build_report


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


def test_blocked_candidate_audit_prioritizes_set_ready_family() -> None:
    root_tmp = Path("tests") / "_tmp_blocked_candidate_audit_tool"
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
                    "avandra_flags_reason": "OK",
                    "orchestrator_rr": "1.10",
                    "itee_json": '{"labels": {"D1": "UP", "H4": "RANGE", "H1": "RANGE"}}',
                },
                {
                    "time": "2026-01-21T08:45:00+00:00",
                    "symbol": "TEST",
                    "final_state": "EXECUTE_READY",
                    "final_reason": "WAIT_H4_RANGE",
                    "itee_entry_reason": "WAIT_H4_RANGE",
                    "itee_phase": "Weakening",
                    "itee_combined_bias": "Conflict",
                    "avandra_status": "SET-READY",
                    "avandra_side": "SELL",
                    "avandra_score": "69",
                    "avandra_flags_reason": "OK",
                    "orchestrator_rr": "1.30",
                    "itee_json": '{"labels": {"D1": "UP", "H4": "RANGE", "H1": "RANGE"}}',
                },
                {
                    "time": "2026-01-20T08:00:00+00:00",
                    "symbol": "TEST",
                    "final_state": "EXECUTE_READY",
                    "final_reason": "WAIT_H1_BULLISH_FLIP",
                    "itee_entry_reason": "WAIT_H1_BULLISH_FLIP",
                    "itee_phase": "Weakening",
                    "itee_combined_bias": "Bullish_Pullback",
                    "avandra_status": "CONDITIONAL",
                    "avandra_side": "BUY",
                    "avandra_score": "69",
                    "avandra_flags_reason": "MTF_CONFLICT_H4_BEARISH_H1_BULLISH",
                    "orchestrator_rr": "-0.20",
                    "itee_json": '{"labels": {"D1": "UP", "H4": "DOWN", "H1": "RANGE"}}',
                },
                {
                    "time": "2026-01-19T08:00:00+00:00",
                    "symbol": "TEST",
                    "final_state": "EXECUTE_READY",
                    "final_reason": "D1_RANGE",
                    "itee_entry_reason": "D1_RANGE",
                    "itee_phase": "Weakening",
                    "itee_combined_bias": "Choppy_Wait",
                    "avandra_status": "SET-READY",
                    "avandra_side": "SELL",
                    "avandra_score": "92",
                    "avandra_flags_reason": "OK",
                    "orchestrator_rr": "1.80",
                    "itee_json": '{"labels": {"D1": "RANGE", "H4": "DOWN", "H1": "UP"}}',
                },
                {
                    "time": "2026-01-18T08:00:00+00:00",
                    "symbol": "TEST",
                    "final_state": "EXECUTE_READY",
                    "final_reason": "WAIT_H4_RANGE",
                    "itee_entry_reason": "WAIT_H4_RANGE",
                    "itee_phase": "Exhausted",
                    "itee_combined_bias": "Conflict",
                    "avandra_status": "SET-READY",
                    "avandra_side": "SELL",
                    "avandra_score": "69",
                    "avandra_flags_reason": "OK",
                    "orchestrator_rr": "0.90",
                    "itee_json": '{"labels": {"D1": "UP", "H4": "RANGE", "H1": "RANGE"}}',
                },
            ],
        )

        report = build_report(run_dir, symbol="TEST", top=5)

        assert "Candidate rows matched: `3`" in report
        assert "Candidate families found: `2`" in report
        assert "WAIT_H4_RANGE / SET-READY / SELL" in report
        assert "Median RR: `1.200`" in report
        assert "WAIT_H1_BULLISH_FLIP / CONDITIONAL / BUY" in report
        assert "D1_RANGE / SET-READY / SELL" not in report
        assert report.index("WAIT_H4_RANGE / SET-READY / SELL") < report.index("WAIT_H1_BULLISH_FLIP / CONDITIONAL / BUY")
    finally:
        shutil.rmtree(root_tmp, ignore_errors=True)
