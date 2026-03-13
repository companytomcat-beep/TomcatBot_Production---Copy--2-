from datetime import datetime, timezone

from backtest.run_backtest import _build_guardian_position_from_open_position


def test_guardian_payload_keeps_entry_metadata_for_time_management():
    t0 = datetime(2026, 3, 12, 12, 0, tzinfo=timezone.utc)
    src = {
        "ticket": "7",
        "symbol": "EURUSD",
        "type": "BUY",
        "entry_price": 1.1000,
        "sl": 1.0950,
        "tp": 1.1200,
        "initial_sl": 1.0950,
        "volume_open": 0.01,
        "partial_taken": False,
        "entry_time": t0,
        "signal_time": t0,
        "entry_bar_index": 321,
        "_tm_initial_risk": 0.0050,
    }

    out = _build_guardian_position_from_open_position(src)

    assert out["position_ticket"] == "7"
    assert out["type"] == "buy"
    assert out["entry_time"] == t0
    assert out["signal_time"] == t0
    assert out["entry_bar_index"] == 321
    assert out["_tm_initial_risk"] == 0.0050
