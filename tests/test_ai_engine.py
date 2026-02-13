import pytest
from ai_engine.scoring_matrix import apply_contextual_scoring
from core.config_loader import config


def test_eurusd_buy_rejected_on_bullish_dxy():
    # technical score strong (90) but DXY is Bullish -> context -20 -> final 70 -> blocked
    loader = config
    loader._data = {
        'mt5': {},
        'risk': {'max_lot_cap': 100.0, 'min_stop_points': 10, 'risk_percent': 1.0},
        'symbols': ['EURUSD'],
        'strategy': {'atr_window': 14, 'swing_window': 1, 'session_times': {'london': [0, 24], 'ny': [0,24]}},
        'ai': {'dxy_bias': 'Bullish'}
    }
    loader._loaded = True
    res = apply_contextual_scoring(90.0, 'EURUSD', 'buy')
    assert res['technical_score'] == 90.0
    assert res['context_score'] == -20.0
    assert res['final_score'] == 70.0
    assert res['allowed'] is False


def test_eurusd_buy_allowed_on_bearish_dxy():
    # technical score strong (80) and DXY Bearish -> +15 -> final 95 -> allowed
    loader = config
    loader._data = {
        'mt5': {},
        'risk': {'max_lot_cap': 100.0, 'min_stop_points': 10, 'risk_percent': 1.0},
        'symbols': ['EURUSD'],
        'strategy': {'atr_window': 14, 'swing_window': 1, 'session_times': {'london': [0, 24], 'ny': [0,24]}},
        'ai': {'dxy_bias': 'Bearish'}
    }
    loader._loaded = True
    res = apply_contextual_scoring(80.0, 'EURUSD', 'buy')
    assert res['technical_score'] == 80.0
    assert res['context_score'] == 15.0
    assert res['final_score'] == 95.0
    assert res['allowed'] is True
