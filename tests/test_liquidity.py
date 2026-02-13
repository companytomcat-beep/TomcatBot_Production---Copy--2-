import pandas as pd
from analytic_layers.structure_analyzer import identify_swings
from analytic_layers.liquidity_finder import find_equal_levels, detect_fvg
from analytic_layers.gap_engine import rank_fvgs


def make_df(recs):
    return pd.DataFrame(recs)


def test_eqh_eql_detection_within_tolerance():
    # Create candles so two swing highs are within ATR*mult tolerance
    recs = [
        {'open': 1, 'high': 1.1, 'low': 0.9, 'close': 1.0},
        {'open': 1.0, 'high': 1.2, 'low': 0.95, 'close': 1.15},  # swing high ~1.2
        {'open': 1.15, 'high': 1.18, 'low': 1.0, 'close': 1.05},
        {'open': 1.05, 'high': 1.19, 'low': 1.02, 'close': 1.08},  # another high ~1.19 (close to 1.2)
        {'open': 1.08, 'high': 1.0, 'low': 0.95, 'close': 0.98},
        {'open': 0.98, 'high': 0.99, 'low': 0.85, 'close': 0.9},
        {'open': 0.9, 'high': 0.91, 'low': 0.7, 'close': 0.72},
    ]
    df = make_df(recs)
    swings = identify_swings(df, window=1)
    res = find_equal_levels(df, swings, atr_multiplier=1.0)
    eqh = res['eqh']
    # Expect at least one EQH group containing both highs indices
    assert isinstance(eqh, list)
    assert len(eqh) >= 1
    # Groups contain indices referencing swings; ensure group price near 1.19..1.2
    prices = [g['price'] for g in eqh]
    assert any(p > 1.15 and p < 1.25 for p in prices)


def test_fvg_detection():
    # Build candles with an obvious bullish FVG between candle 0 and 2
    recs = [
        {'open': 1, 'high': 1.0, 'low': 0.9, 'close': 0.95},
        {'open': 0.95, 'high': 0.96, 'low': 0.94, 'close': 0.95},
        {'open': 0.95, 'high': 1.05, 'low': 1.02, 'close': 1.03},
    ]
    df = make_df(recs)
    fvg = detect_fvg(df)
    assert isinstance(fvg, list)
    # bullish FVG expected when high[0] < low[2]
    assert any(e['type'] == 'bullish' for e in fvg)


def test_fvg_ranking_adds_rank_score():
    recs = [
        {'open': 1.0, 'high': 1.01, 'low': 0.99, 'close': 1.0},
        {'open': 1.0, 'high': 1.02, 'low': 1.00, 'close': 1.01},
        {'open': 1.01, 'high': 1.05, 'low': 1.03, 'close': 1.04},
        {'open': 1.04, 'high': 1.06, 'low': 1.02, 'close': 1.03},
        {'open': 1.03, 'high': 1.01, 'low': 0.98, 'close': 0.99},
    ]
    df = make_df(recs)
    fvgs = detect_fvg(df)
    ranked = rank_fvgs(fvgs, liquidity_levels=[1.03, 0.99], overlap_tolerance=0.01)
    assert isinstance(ranked, list)
    if ranked:
        assert 'rank_score' in ranked[0]
        assert 'rank' in ranked[0]
