import pandas as pd
from signal_layers.sweep_detector import check_liquidity_sweep


def df_from_recs(recs):
    return pd.DataFrame(recs)


def test_sweep_low_volume_no_signal():
    # level at 1.0; candle 2 wick to 1.05 then close back 0.99 within same candle
    recs = [
        {'open': 0.98, 'high': 0.99, 'low': 0.97, 'close': 0.98, 'volume': 100},
        {'open': 0.98, 'high': 1.0, 'low': 0.95, 'close': 0.99, 'volume': 100},
        {'open': 0.99, 'high': 1.05, 'low': 0.98, 'close': 0.99, 'volume': 90},  # sweep wick but low volume
        {'open': 0.99, 'high': 1.01, 'low': 0.98, 'close': 0.995, 'volume': 95},
    ]
    df = df_from_recs(recs)
    res = check_liquidity_sweep(df, level_price=1.0, direction='bullish', sweep_idx=2)
    assert res['swept'] is True
    assert res['volume_confirmed'] is False


def test_sweep_high_volume_signal():
    recs = [
        {'open': 0.98, 'high': 0.99, 'low': 0.97, 'close': 0.98, 'volume': 100},
        {'open': 0.98, 'high': 1.0, 'low': 0.95, 'close': 0.99, 'volume': 100},
        {'open': 0.99, 'high': 1.05, 'low': 0.98, 'close': 0.99, 'volume': 500},  # sweep wick high volume
        {'open': 0.99, 'high': 1.01, 'low': 0.98, 'close': 0.995, 'volume': 120},
    ]
    df = df_from_recs(recs)
    res = check_liquidity_sweep(df, level_price=1.0, direction='bullish', sweep_idx=2)
    assert res['swept'] is True
    assert res['volume_confirmed'] is True
    assert 'divergence' in res


def test_full_bullish_alignment_generates_signal():
    # Construct a short series where prior swings produce bullish structure and an EQL is swept
    recs = [
        {'open': 0.98, 'high': 1.05, 'low': 0.97, 'close': 1.02, 'volume': 100},
        {'open': 1.02, 'high': 1.03, 'low': 0.99, 'close': 1.01, 'volume': 110},
        # swing low around 0.98
        {'open': 1.01, 'high': 1.02, 'low': 0.98, 'close': 1.00, 'volume': 120},
        # sweep: wick down to 0.96 then close back at 0.99 with high volume
        {'open': 1.00, 'high': 1.02, 'low': 0.96, 'close': 0.99, 'volume': 500},
        {'open': 0.99, 'high': 1.01, 'low': 0.98, 'close': 1.00, 'volume': 150},
        # follow-up bullish close to create bullish market state
        {'open': 1.00, 'high': 1.07, 'low': 1.00, 'close': 1.06, 'volume': 200},
    ]
    df = pd.DataFrame(recs)

    # ensure sessions allow signal: set config to always include sessions covering current UTC hour
    from core.config_loader import config
    loader = config
    loader._data = {
        'mt5': {},
        'risk': {'max_lot_cap': 100.0, 'min_stop_points': 10, 'risk_percent': 1.0},
        'symbols': ['EURUSD'],
        'strategy': {'atr_window': 14, 'swing_window': 1, 'score_threshold': 60, 'session_times': {'london': [0, 24], 'ny': [0, 24]}},
        'ai': {'dxy_bias': 'Bearish', 'dxy_bias_enabled': True, 'dxy_bias_strength': 20.0}
    }
    loader._loaded = True
    from signal_layers.signal_generator import generate_signals, Signal
    sigs = generate_signals('EURUSD', df)
    assert isinstance(sigs, list)
    assert len(sigs) >= 1
    s = sigs[0]
    assert isinstance(s, Signal)
    assert s.direction == 'buy'
    assert s.confidence_score > 0


def test_low_velocity_sweep_rejected():
    # sweep occurs but return candle body is very small and volume is low -> should be rejected
    recs = [
        {'open': 1.02, 'high': 1.03, 'low': 1.00, 'close': 1.01, 'volume': 100},
        {'open': 1.01, 'high': 1.02, 'low': 0.95, 'close': 1.00, 'volume': 110},
        # sweep down wick to 0.95 then close back 0.99 with low volume and tiny body
        {'open': 1.00, 'high': 1.01, 'low': 0.95, 'close': 0.99, 'volume': 80},
        {'open': 0.99, 'high': 1.00, 'low': 0.98, 'close': 0.991, 'volume': 90},
        {'open': 0.991, 'high': 1.02, 'low': 0.99, 'close': 1.015, 'volume': 100},
    ]
    df = pd.DataFrame(recs)
    from core.config_loader import config
    loader = config
    loader._data = {
        'mt5': {},
        'risk': {'max_lot_cap': 100.0, 'min_stop_points': 10, 'risk_percent': 1.0},
        'symbols': ['TEST'],
        'strategy': {
            'atr_window': 14,
            'swing_window': 1,
            'score_threshold': 60,
            'liquidity_fallback_mode': 'LEGACY',
            'session_times': {'london': [0, 24], 'ny': [0, 24]},
        }
    }
    loader._loaded = True
    from signal_layers.signal_generator import generate_signals
    sigs = generate_signals('TEST', df)
    assert isinstance(sigs, list)
    assert len(sigs) == 0


def test_high_velocity_displacement_passes():
    # sweep down then strong impulsive return candle with large body -> should pass
    recs = [
        {'open': 1.02, 'high': 1.03, 'low': 1.00, 'close': 1.01, 'volume': 100},
        {'open': 1.01, 'high': 1.02, 'low': 0.99, 'close': 1.00, 'volume': 110},
        # sweep down wick to 0.94 then close back 0.99 with moderate volume
        {'open': 1.00, 'high': 1.01, 'low': 0.93, 'close': 0.99, 'volume': 120},
        # return with a large bullish candle (large body relative to prior avg)
        {'open': 0.99, 'high': 1.08, 'low': 0.99, 'close': 1.06, 'volume': 130},
        {'open': 1.06, 'high': 1.09, 'low': 1.05, 'close': 1.08, 'volume': 140},
    ]
    df = pd.DataFrame(recs)
    from core.config_loader import config
    loader = config
    loader._data = {
        'mt5': {},
        'risk': {'max_lot_cap': 100.0, 'min_stop_points': 10, 'risk_percent': 1.0},
        'symbols': ['TEST'],
        'strategy': {
            'atr_window': 14,
            'swing_window': 1,
            'score_threshold': 60,
            'liquidity_fallback_mode': 'LEGACY',
            'session_times': {'london': [0, 24], 'ny': [0, 24]},
        }
    }
    loader._loaded = True
    from signal_layers.signal_generator import generate_signals
    sigs = generate_signals('TEST', df)
    assert isinstance(sigs, list)
    assert len(sigs) >= 1
    s = sigs[0]
    assert s.confidence_score >= 60
