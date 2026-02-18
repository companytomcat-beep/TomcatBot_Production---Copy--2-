import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.order_validation import (
    TP_WRONG_SIDE_AFTER_FILL,
    reanchor_levels_to_fill,
    validate_levels_relative_to_fill,
)


def test_buy_reanchor_detects_wrong_side_and_fixes():
    signal_entry = 1.36373
    signal_sl = 1.36359
    signal_tp = 1.36400
    fill_price = 1.36404

    ok, reason = validate_levels_relative_to_fill("BUY", fill_price, signal_sl, signal_tp)
    assert ok is False
    assert reason == TP_WRONG_SIDE_AFTER_FILL

    re_sl, re_tp = reanchor_levels_to_fill("BUY", signal_entry, signal_sl, signal_tp, fill_price)
    assert re_sl is not None and re_tp is not None
    ok2, _ = validate_levels_relative_to_fill("BUY", fill_price, re_sl, re_tp)
    assert ok2 is True


def test_sell_reanchor_detects_wrong_side_and_fixes():
    signal_entry = 1.20000
    signal_sl = 1.20100
    signal_tp = 1.19850
    fill_price = 1.19820

    ok, reason = validate_levels_relative_to_fill("SELL", fill_price, signal_sl, signal_tp)
    assert ok is False
    assert reason == TP_WRONG_SIDE_AFTER_FILL

    re_sl, re_tp = reanchor_levels_to_fill("SELL", signal_entry, signal_sl, signal_tp, fill_price)
    assert re_sl is not None and re_tp is not None
    ok2, _ = validate_levels_relative_to_fill("SELL", fill_price, re_sl, re_tp)
    assert ok2 is True
