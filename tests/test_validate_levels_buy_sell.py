import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.order_validation import (
    BROKER_FREEZE_LEVEL,
    LEVEL_OK,
    NAN_OR_ZERO,
    NOT_ALIGNED_TO_TICK,
    SPREAD_FLOOR_ADJUSTED,
    SL_TOO_CLOSE_FOR_SPREAD,
    SL_TOO_CLOSE,
    SL_WRONG_SIDE,
    SPREAD_TOO_HIGH,
    TP_WRONG_SIDE,
    validate_levels,
    widen_levels_for_spread_floor,
)


def test_validate_levels_buy_sell_ok_and_normalization():
    ok_b, reason_b, sl_b, tp_b = validate_levels(
        symbol="EURUSD",
        direction="BUY",
        entry_price=1.10000,
        sl=1.09937,
        tp=1.10163,
        tick_size=0.0001,
        min_stop_distance=0.0002,
    )
    assert ok_b is True
    assert reason_b == LEVEL_OK
    assert abs(sl_b - 1.0994) < 1e-9
    assert abs(tp_b - 1.1016) < 1e-9

    ok_s, reason_s, sl_s, tp_s = validate_levels(
        symbol="EURUSD",
        direction="SELL",
        entry_price=1.10000,
        sl=1.10073,
        tp=1.09861,
        tick_size=0.0001,
        min_stop_distance=0.0002,
    )
    assert ok_s is True
    assert reason_s == LEVEL_OK
    assert abs(sl_s - 1.1007) < 1e-9
    assert abs(tp_s - 1.0986) < 1e-9


def test_validate_levels_reason_codes():
    ok, reason, _, _ = validate_levels("XAUUSD", "BUY", 2500.0, 2501.0, 2502.0)
    assert ok is False and reason == SL_WRONG_SIDE

    ok, reason, _, _ = validate_levels("XAUUSD", "SELL", 2500.0, 2499.0, 2498.0)
    assert ok is False and reason == SL_WRONG_SIDE

    ok, reason, _, _ = validate_levels("XAUUSD", "BUY", 2500.0, 2499.5, 2499.9)
    assert ok is False and reason == TP_WRONG_SIDE

    ok, reason, _, _ = validate_levels(
        "EURUSD", "BUY", 1.1000, 1.09995, 1.1004, min_stop_distance=0.0001
    )
    assert ok is False and reason == SL_TOO_CLOSE

    ok, reason, _, _ = validate_levels(
        "EURUSD", "BUY", 1.1000, 1.0990, 1.1010, freeze_level=0.0011
    )
    assert ok is False and reason == BROKER_FREEZE_LEVEL

    ok, reason, _, _ = validate_levels(
        "EURUSD", "BUY", 1.1000, 1.0990, 1.1010, spread=0.0005, max_spread=0.0002
    )
    assert ok is False and reason == SPREAD_TOO_HIGH

    ok, reason, _, _ = validate_levels(
        "EURUSD",
        "BUY",
        1.1000,
        1.0997,
        1.1010,
        spread=0.0002,
        min_sl_spread_ratio=2.0,
    )
    assert ok is False and reason == SL_TOO_CLOSE_FOR_SPREAD

    ok, reason, _, _ = validate_levels(
        "EURUSD", "BUY", 1.1000, 1.09937, 1.10163, tick_size=0.0001, strict_tick_alignment=True
    )
    assert ok is False and reason == NOT_ALIGNED_TO_TICK

    ok, reason, _, _ = validate_levels("EURUSD", "BUY", 0.0, 1.0, 2.0)
    assert ok is False and reason == NAN_OR_ZERO


def test_widen_levels_for_spread_floor_preserves_rr_buy_sell():
    # BUY: sl is too close vs spread=0.0002 and ratio=2.5 -> required SL distance=0.0005
    b_sl, b_tp, b_reason = widen_levels_for_spread_floor(
        direction="BUY",
        entry_price=1.1000,
        sl=1.0997,   # 0.0003
        tp=1.1006,   # 0.0006 -> RR=2.0
        spread=0.0002,
        min_sl_spread_ratio=2.5,
        tick_size=0.0001,
    )
    assert b_reason == SPREAD_FLOOR_ADJUSTED
    assert abs(b_sl - 1.0995) < 1e-9
    assert abs(b_tp - 1.1010) < 1e-9
    ok_b, reason_b, _, _ = validate_levels(
        symbol="EURUSD",
        direction="BUY",
        entry_price=1.1000,
        sl=b_sl,
        tp=b_tp,
        spread=0.0002,
        min_sl_spread_ratio=2.5,
        tick_size=0.0001,
    )
    assert ok_b is True and reason_b == LEVEL_OK

    # SELL symmetric behavior.
    s_sl, s_tp, s_reason = widen_levels_for_spread_floor(
        direction="SELL",
        entry_price=1.1000,
        sl=1.1003,   # 0.0003
        tp=1.0994,   # 0.0006 -> RR=2.0
        spread=0.0002,
        min_sl_spread_ratio=2.5,
        tick_size=0.0001,
    )
    assert s_reason == SPREAD_FLOOR_ADJUSTED
    assert abs(s_sl - 1.1005) < 1e-9
    assert abs(s_tp - 1.0990) < 1e-9
    ok_s, reason_s, _, _ = validate_levels(
        symbol="EURUSD",
        direction="SELL",
        entry_price=1.1000,
        sl=s_sl,
        tp=s_tp,
        spread=0.0002,
        min_sl_spread_ratio=2.5,
        tick_size=0.0001,
    )
    assert ok_s is True and reason_s == LEVEL_OK
