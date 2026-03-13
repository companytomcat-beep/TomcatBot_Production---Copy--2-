import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backtest.run_backtest import _position_unrealized_r_at_price


def test_position_unrealized_r_buy():
    pos = {
        "type": "BUY",
        "entry_price": 1.2000,
        "initial_sl": 1.1980,  # risk=0.0020
    }
    r = _position_unrealized_r_at_price(pos, 1.2010)  # move=0.0010 => 0.5R
    assert r is not None
    assert abs(r - 0.5) < 1e-9


def test_position_unrealized_r_sell():
    pos = {
        "type": "SELL",
        "entry_price": 1.2000,
        "initial_sl": 1.2020,  # risk=0.0020
    }
    r = _position_unrealized_r_at_price(pos, 1.1990)  # move=0.0010 => 0.5R
    assert r is not None
    assert abs(r - 0.5) < 1e-9


def test_position_unrealized_r_none_when_missing_risk():
    pos = {
        "type": "BUY",
        "entry_price": 1.2000,
        "initial_sl": None,
        "sl": None,
    }
    assert _position_unrealized_r_at_price(pos, 1.2010) is None
