import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.data_engine import _verify_position_row_after_fill


def test_verify_position_row_fails_on_wrong_side_after_fill():
    ok, reasons = _verify_position_row_after_fill(
        expected_side="BUY",
        requested_volume=0.10,
        requested_sl=1.36359,
        requested_tp=1.36400,
        point=0.00001,
        position_row={
            "type": "BUY",
            "volume": 0.10,
            "price_open": 1.36404,
            "sl": 1.36359,
            "tp": 1.36400,
        },
    )
    assert ok is False
    assert "TP_WRONG_SIDE_AFTER_FILL" in reasons


def test_verify_position_row_passes_when_fill_side_levels_ok():
    ok, reasons = _verify_position_row_after_fill(
        expected_side="SELL",
        requested_volume=0.20,
        requested_sl=1.20100,
        requested_tp=1.19850,
        point=0.0001,
        position_row={
            "type": "SELL",
            "volume": 0.20,
            "price_open": 1.20020,
            "sl": 1.20100,
            "tp": 1.19850,
        },
    )
    assert ok is True
    assert reasons == []
