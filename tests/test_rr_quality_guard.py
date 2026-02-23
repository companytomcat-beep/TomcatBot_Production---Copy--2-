import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.order_validation import LEVEL_OK, RR_BELOW_MIN_FLOOR, validate_rr_floor


def test_validate_rr_floor_buy_passes_when_above_floor():
    ok, reason, rr = validate_rr_floor(
        direction="BUY",
        entry_price=1.1000,
        sl=1.0990,
        tp=1.1020,
        min_rr_floor=1.5,
    )
    assert ok is True
    assert reason == LEVEL_OK
    assert rr is not None and rr >= 2.0 - 1e-12


def test_validate_rr_floor_sell_rejects_when_below_floor():
    ok, reason, rr = validate_rr_floor(
        direction="SELL",
        entry_price=1.1000,
        sl=1.1010,
        tp=1.0994,
        min_rr_floor=0.8,
    )
    assert ok is False
    assert reason == RR_BELOW_MIN_FLOOR
    assert rr is not None and rr < 0.8


def test_validate_rr_floor_disabled_when_floor_non_positive():
    ok, reason, rr = validate_rr_floor(
        direction="BUY",
        entry_price=1.2000,
        sl=1.1990,
        tp=1.2005,
        min_rr_floor=0.0,
    )
    assert ok is True
    assert reason == LEVEL_OK
    assert rr is not None and rr > 0
