import pandas as pd
from core.strategy_blueprint.market_structure import identify_swings, detect_structure


def make_candles(records):
    """Helper to build DataFrame from list of dicts with open/high/low/close."""
    df = pd.DataFrame(records)
    return df


def test_wick_break_then_body_confirm():
    # Build a sequence where a wick breaks above previous swing high but the body does not,
    # followed by a candle that closes above => only the latter confirms BOS.

    # Candle 0..2: form an initial swing high at index 1 (price 100)
    # Candle 3: wick breaks to 101 but close=99.5 -> should NOT be BOS
    # Candle 4: close=100.5 -> should be BOS (body close beyond 100)

    recs = [
        {'open': 95, 'high': 99, 'low': 94, 'close': 98},
        {'open': 98, 'high': 100, 'low': 97, 'close': 99},  # swing high at 100
        {'open': 99, 'high': 99.5, 'low': 98, 'close': 99.2},
        {'open': 99.2, 'high': 101.0, 'low': 99.0, 'close': 99.5},  # wick break only
        {'open': 99.5, 'high': 101.2, 'low': 99.4, 'close': 100.5},  # body close beyond 100 -> BOS
    ]

    df = make_candles(recs)

    swings = identify_swings(df, window=1)
    # expect at least one swing high at index 1
    highs = [s for s in swings if s['type'] == 'high']
    assert any(s['idx'] == 1 for s in highs)

    res = detect_structure(df, swings)
    # Check events: only one BOS at index 4
    events = res.get('events', [])
    assert len(events) == 1, f"unexpected events: {events}"
    ev = events[0]
    assert ev['index'] == 4
    assert ev['direction'] == 'bullish'
