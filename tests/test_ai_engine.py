import pytest
from ai_engine.scoring_matrix import apply_contextual_scoring
from core.config_loader import config


def test_eurusd_buy_rejected_on_bullish_dxy():
    # Conservative DXY bias: EURUSD BUY under Bullish DXY gets a small penalty.
    loader = config
    loader._data = {
        'mt5': {},
        'risk': {'max_lot_cap': 100.0, 'min_stop_points': 10, 'risk_percent': 1.0},
        'symbols': ['EURUSD'],
        'strategy': {'atr_window': 14, 'swing_window': 1, 'session_times': {'london': [0, 24], 'ny': [0,24]}},
        'ai': {'dxy_bias': 'Bullish', 'dxy_bias_enabled': True, 'dxy_bias_strength': 5.0}
    }
    loader._loaded = True
    res = apply_contextual_scoring(78.0, 'EURUSD', 'buy')
    assert res['technical_score'] == 78.0
    assert res['context_score'] == -5.0
    assert res['final_score'] == 73.0
    assert res['allowed'] is False


def test_eurusd_buy_allowed_on_bearish_dxy():
    # Conservative DXY bias: EURUSD BUY under Bearish DXY gets a small boost.
    loader = config
    loader._data = {
        'mt5': {},
        'risk': {'max_lot_cap': 100.0, 'min_stop_points': 10, 'risk_percent': 1.0},
        'symbols': ['EURUSD'],
        'strategy': {'atr_window': 14, 'swing_window': 1, 'session_times': {'london': [0, 24], 'ny': [0,24]}},
        'ai': {'dxy_bias': 'Bearish', 'dxy_bias_enabled': True, 'dxy_bias_strength': 5.0}
    }
    loader._loaded = True
    res = apply_contextual_scoring(74.0, 'EURUSD', 'buy')
    assert res['technical_score'] == 74.0
    assert res['context_score'] == 5.0
    assert res['final_score'] == 79.0
    assert res['allowed'] is True
