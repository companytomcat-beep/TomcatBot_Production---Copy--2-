import pandas as pd

from core.strategy_blueprint.liquidity_levels import find_equal_levels
from core.strategy_blueprint.market_structure import identify_swings


def make_df(recs):
    return pd.DataFrame(recs)


def test_eqh_eql_detection_within_tolerance():
    recs = [
        {"open": 1, "high": 1.1, "low": 0.9, "close": 1.0},
        {"open": 1.0, "high": 1.2, "low": 0.95, "close": 1.15},
        {"open": 1.15, "high": 1.18, "low": 1.0, "close": 1.05},
        {"open": 1.05, "high": 1.19, "low": 1.02, "close": 1.08},
        {"open": 1.08, "high": 1.0, "low": 0.95, "close": 0.98},
        {"open": 0.98, "high": 0.99, "low": 0.85, "close": 0.9},
        {"open": 0.9, "high": 0.91, "low": 0.7, "close": 0.72},
    ]
    df = make_df(recs)
    swings = identify_swings(df, window=1)
    res = find_equal_levels(df, swings, atr_multiplier=1.0)
    eqh = res["eqh"]
    assert isinstance(eqh, list)
    assert len(eqh) >= 1
    prices = [g["price"] for g in eqh]
    assert any(p > 1.15 and p < 1.25 for p in prices)
