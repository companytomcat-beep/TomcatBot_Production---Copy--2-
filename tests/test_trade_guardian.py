import pandas as pd
from execution_layer.trade_guardian import manage_open_positions
from core.config_loader import config


def test_break_even_moves_sl_to_entry():
    # buy position: entry 1.00, sl 0.98 -> price goes to 1.02 (RR = (1.02-1.00)/(1.00-0.98)=1)
    recs = [
        {'open': 0.99, 'high': 1.00, 'low': 0.98, 'close': 0.995},
        {'open': 0.995, 'high': 1.01, 'low': 0.99, 'close': 1.00},
        {'open': 1.00, 'high': 1.02, 'low': 0.99, 'close': 1.02},
    ]
    df = pd.DataFrame(recs)
    positions = [{'symbol': 'TEST', 'type': 'buy', 'entry': 1.00, 'sl': 0.98, 'tp': 1.04, 'position_ticket': 1}]
    out = manage_open_positions(positions, df)
    assert len(out) == 1
    assert out[0]['sl'] == 1.00  # moved to break-even


def test_trailing_sl_moves_to_recent_swing():
    # initial buy position with SL lower; later a new swing low appears at 1.01 -> SL should move to 1.01
    recs = [
        {'open': 1.06, 'high': 1.07, 'low': 1.05, 'close': 1.06},
        {'open': 1.04, 'high': 1.06, 'low': 1.03, 'close': 1.05},
        # new swing low at index 2 (1.01) with neighbors higher
        {'open': 1.02, 'high': 1.03, 'low': 1.01, 'close': 1.02},
    ]
    df = pd.DataFrame(recs)
    # ensure swing window is small so recent low is detected in this short series
    loader = config
    loader._data = {'strategy': {'swing_window': 1}}
    loader._loaded = True
    positions = [{'symbol': 'TEST', 'type': 'buy', 'entry': 1.015, 'sl': 0.99, 'tp': 1.05, 'position_ticket': 2}]
    out = manage_open_positions(positions, df)
    assert len(out) == 1
    # trailing SL should be moved up to swing low minus ATR-buffer (0.2 * ATR)
    def _compute_atr_local(df, period=14):
        high = df['high'].astype(float)
        low = df['low'].astype(float)
        close = df['close'].astype(float)
        prev = close.shift(1)
        tr1 = (high - low).abs()
        tr2 = (high - prev).abs()
        tr3 = (low - prev).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(window=period, min_periods=1).mean()
        return float(atr.iloc[-1])

    atr_val = _compute_atr_local(df, period=14)
    expected = 1.01 - (0.2 * atr_val)
    assert round(float(out[0]['sl']), 6) == round(expected, 6)


def test_partial_not_marked_when_close_fails():
    class FailingEngine:
        def close_position(self, *args, **kwargs):
            raise RuntimeError('close failed')

    recs = [
        {'open': 0.99, 'high': 1.01, 'low': 0.98, 'close': 1.00},
        {'open': 1.00, 'high': 1.12, 'low': 0.99, 'close': 1.10},
        {'open': 1.10, 'high': 1.15, 'low': 1.08, 'close': 1.12},
    ]
    df = pd.DataFrame(recs)
    positions = [{
        'symbol': 'TEST',
        'type': 'buy',
        'entry': 1.00,
        'sl': 0.95,
        'tp': 1.20,
        'position_ticket': 99,
        'volume': 1.0,
        'partial_taken': False,
    }]

    out = manage_open_positions(positions, df, partial_rr=0.5, engine=FailingEngine())
    assert len(out) == 1
    assert out[0]['partial_taken'] is False


def test_partial_not_marked_when_close_returns_unsuccessful():
    class UnsuccessfulEngine:
        def close_position(self, *args, **kwargs):
            return {'success': False, 'error': 'broker_reject'}

    recs = [
        {'open': 0.99, 'high': 1.01, 'low': 0.98, 'close': 1.00},
        {'open': 1.00, 'high': 1.12, 'low': 0.99, 'close': 1.10},
        {'open': 1.10, 'high': 1.15, 'low': 1.08, 'close': 1.12},
    ]
    df = pd.DataFrame(recs)
    positions = [{
        'symbol': 'TEST',
        'type': 'buy',
        'entry': 1.00,
        'sl': 0.95,
        'tp': 1.20,
        'position_ticket': 100,
        'volume': 1.0,
        'partial_taken': False,
    }]

    out = manage_open_positions(positions, df, partial_rr=0.5, engine=UnsuccessfulEngine())
    assert len(out) == 1
    assert out[0]['partial_taken'] is False


def test_break_even_uses_fill_entry_price_when_available():
    recs = [
        {'open': 1.0005, 'high': 1.0010, 'low': 0.9995, 'close': 1.0008},
        {'open': 1.0008, 'high': 1.0032, 'low': 1.0006, 'close': 1.0030},
    ]
    df = pd.DataFrame(recs)
    positions = [{
        'symbol': 'TEST',
        'type': 'buy',
        'entry': 1.0000,          # signal entry (legacy)
        'entry_price': 1.0010,    # broker fill price (canonical)
        'sl': 0.9990,
        'tp': 1.0050,
        'position_ticket': 101,
    }]
    out = manage_open_positions(positions, df, be_enabled=True, be_trigger_rr=1.0, trailing_enabled=False)
    assert len(out) == 1
    assert round(float(out[0]['sl']), 6) == round(1.0010, 6)


def test_management_logs_are_quiet_by_default(caplog):
    recs = [
        {'open': 0.99, 'high': 1.00, 'low': 0.98, 'close': 0.995},
        {'open': 0.995, 'high': 1.01, 'low': 0.99, 'close': 1.00},
        {'open': 1.00, 'high': 1.02, 'low': 0.99, 'close': 1.02},
    ]
    df = pd.DataFrame(recs)
    positions = [{'symbol': 'TEST', 'type': 'buy', 'entry': 1.00, 'sl': 0.98, 'tp': 1.04, 'position_ticket': 1}]

    with caplog.at_level('INFO'):
        out = manage_open_positions(positions, df, trailing_enabled=False)

    assert len(out) == 1
    assert not any('Moving SL to break-even+offset' in rec.getMessage() for rec in caplog.records)
