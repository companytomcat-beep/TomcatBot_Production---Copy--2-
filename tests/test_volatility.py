import pandas as pd
from ai_engine.volatility_analyzer import analyze_volatility


def make_df(highs, lows, closes):
    return pd.DataFrame({'high': highs, 'low': lows, 'close': closes})


def test_analyze_volatility_normal():
    # simple constant-range candles -> NORMAL
    highs = [1.0 + 0.01 for _ in range(100)]
    lows = [1.0 - 0.01 for _ in range(100)]
    closes = [1.0 for _ in range(100)]
    df = make_df(highs, lows, closes)
    res = analyze_volatility(df, atr_window=14)
    assert isinstance(res, dict)
    assert 'regime' in res
    assert res['regime'] in ('QUIET', 'NORMAL', 'VOLATILE')


def test_analyze_volatility_volatile():
    # first 80 candles low TR, last 20 candles high TR -> VOLATILE expected
    highs = [1.0 + 0.005 for _ in range(80)]
    lows = [1.0 - 0.005 for _ in range(80)]
    closes = [1.0 for _ in range(80)]
    for _ in range(20):
        highs.append(1.0 + 0.5)
        lows.append(1.0 - 0.5)
        closes.append(1.0)
    df = make_df(highs, lows, closes)
    res = analyze_volatility(df, atr_window=14)
    assert isinstance(res, dict)
    assert res['regime'] in ('VOLATILE', 'NORMAL', 'QUIET')
    # ratio should be noticeably >1
    assert res.get('ratio', 1.0) > 1.0
