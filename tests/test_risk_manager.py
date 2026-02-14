import pytest
import yaml
from unittest.mock import Mock
import core.config_loader as config_loader
from execution_layer.risk_manager import compute_lot_size_top


def write_yaml(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        yaml.safe_dump(data, f)


class SimpleEngineMock:
    def __init__(self, balance, info=None, tick_value=None, point=None):
        self._balance = balance
        self._info = info or {}
        self._tick_value = tick_value
        self._point = point

    def get_account_balance(self):
        return self._balance

    def get_symbol_info(self, symbol):
        return self._info

    def get_symbol_tick_value(self, symbol):
        if self._tick_value is None:
            raise Exception('tick value unavailable')
        return self._tick_value

    def get_symbol_point(self, symbol):
        if self._point is None:
            raise Exception('point unavailable')
        return self._point

    def normalize_volume(self, symbol, vol):
        # simple passthrough for tests
        return float(vol)


def load_tmp_config(tmp_path, risk_cfg):
    p = tmp_path / 'cfg.yaml'
    raw = {
        'mt5': {'host': '127.0.0.1'},
        'risk': risk_cfg,
        'symbols': ['XAUUSD'],
        'strategy': {'atr_window': 14, 'swing_window': 5, 'session_times': {}}
    }
    write_yaml(str(p), raw)
    loader = config_loader.ConfigLoader()
    loader._loaded = False
    loader.load(path=str(p))
    return loader


def test_normal_case_xauusd(tmp_path):
    # balance=10000, risk%=1 => risk_amount=100
    # tick_value=0.1, SL=50 => raw_volume = 100/(50*0.1)=20
    risk_cfg = {'max_lot_cap': 100.0, 'min_stop_points': 10, 'risk_percent': 1.0}
    load_tmp_config(tmp_path, risk_cfg)

    info = {'tick_value': 0.1, 'volume_step': 0.01, 'digits': 2}
    engine = SimpleEngineMock(balance=10000, info=info, tick_value=None, point=0.01)
    # compute
    vol = compute_lot_size_top(engine, 'XAUUSD', 50.0, 1.0)
    assert vol is not None
    assert pytest.approx(vol, rel=1e-6) == 20.0


def test_sl_zero_and_negative(tmp_path):
    risk_cfg = {'max_lot_cap': 100.0, 'min_stop_points': 10, 'risk_percent': 1.0}
    load_tmp_config(tmp_path, risk_cfg)
    info = {'tick_value': 0.1, 'volume_step': 0.01, 'digits': 2}
    engine = SimpleEngineMock(balance=10000, info=info, tick_value=None, point=0.01)

    # SL zero should return None (no crash)
    assert compute_lot_size_top(engine, 'XAUUSD', 0.0, 1.0) is None

    # Negative SL: outcome should match same magnitude positive SL
    pos = compute_lot_size_top(engine, 'XAUUSD', 50.0, 1.0)
    neg = compute_lot_size_top(engine, 'XAUUSD', -50.0, 1.0)
    assert pos is not None
    assert neg is not None
    assert pytest.approx(pos, rel=1e-6) == neg


def test_account_balance_zero(tmp_path):
    risk_cfg = {'max_lot_cap': 100.0, 'min_stop_points': 10, 'risk_percent': 1.0}
    load_tmp_config(tmp_path, risk_cfg)
    info = {'tick_value': 0.1, 'volume_step': 0.01, 'digits': 2}
    engine = SimpleEngineMock(balance=0, info=info, tick_value=None, point=0.01)
    assert compute_lot_size_top(engine, 'XAUUSD', 50.0, 1.0) is None


def test_cap_enforced(tmp_path):
    # set a small max cap so computed vol gets capped
    risk_cfg = {'max_lot_cap': 1.0, 'min_stop_points': 10, 'risk_percent': 1.0}
    load_tmp_config(tmp_path, risk_cfg)
    info = {'tick_value': 0.1, 'volume_step': 0.01, 'digits': 2}
    engine = SimpleEngineMock(balance=10000, info=info, tick_value=None, point=0.01)
    vol = compute_lot_size_top(engine, 'XAUUSD', 50.0, 1.0)
    assert vol == pytest.approx(1.0)


def test_min_stop_points_block(tmp_path):
    # min_stop_points=10, point=0.1 => min_stop_price=1.0
    risk_cfg = {'max_lot_cap': 100.0, 'min_stop_points': 10, 'risk_percent': 1.0}
    load_tmp_config(tmp_path, risk_cfg)
    info = {'tick_value': 0.1, 'volume_step': 0.01, 'digits': 2}
    # risk_distance_price < min_stop_price should be blocked
    engine = SimpleEngineMock(balance=10000, info=info, tick_value=None, point=0.1)
    assert compute_lot_size_top(engine, 'XAUUSD', 0.5, 1.0) is None


def test_missing_tick_value_returns_none(tmp_path):
    risk_cfg = {'max_lot_cap': 100.0, 'min_stop_points': 10, 'risk_percent': 1.0}
    load_tmp_config(tmp_path, risk_cfg)
    # engine that lacks tick_value completely
    engine = SimpleEngineMock(balance=10000, info={}, tick_value=None, point=0.01)
    assert compute_lot_size_top(engine, 'XAUUSD', 50.0, 1.0) is None


def test_tick_size_based_loss_per_lot_formula(tmp_path):
    # balance=10000, risk%=1 => risk_amount=100
    # distance=0.0010, tick_size=0.0001, tick_value=1.0 =>
    # loss_per_lot = (0.0010/0.0001)*1 = 10 ; lot = 100/10 = 10
    risk_cfg = {'max_lot_cap': 100.0, 'min_stop_points': 1, 'risk_percent': 1.0}
    load_tmp_config(tmp_path, risk_cfg)
    info = {
        'tick_value': 1.0,
        'tick_size': 0.0001,
        'point': 0.0001,
        'volume_step': 0.01,
        'digits': 2,
    }
    engine = SimpleEngineMock(balance=10000, info=info, tick_value=None, point=0.0001)
    vol = compute_lot_size_top(engine, 'EURUSD', 0.0010, 1.0)
    assert vol is not None
    assert pytest.approx(vol, rel=1e-6) == 10.0
