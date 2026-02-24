from datetime import datetime, timezone

from core.reject_report import update_reject_report


def test_reject_report_disabled():
    cfg = {"execution": {"reject_report_enabled": False}}
    out = update_reject_report(
        cfg,
        state={},
        symbol="EURUSD",
        signal_log_diag={"detected_count": 5, "rejected_count": 2, "reject_reasons": {"A": 2}},
        now_utc=datetime.now(timezone.utc),
    )
    assert out["enabled"] is False


def test_reject_report_flush_writes_file(tmp_path):
    cfg = {
        "execution": {
            "reject_report_enabled": True,
            "reject_report_flush_minutes": 1,
            "reject_report_top_n": 5,
            "reject_report_output_dir": str(tmp_path),
        }
    }
    state = {}
    now = datetime(2026, 2, 24, 12, 0, tzinfo=timezone.utc)
    out = update_reject_report(
        cfg,
        state=state,
        symbol="EURUSD",
        signal_log_diag={
            "detected_count": 10,
            "rejected_count": 7,
            "reject_reasons": {"SCORE": 4, "TIME": 3},
        },
        now_utc=now,
    )
    assert out["enabled"] is True
    assert out["flushed"] is True
    assert out["path"] is not None
