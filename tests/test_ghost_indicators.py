from __future__ import annotations

from core.sl_finder_ghost.indicators import atr14_series, sma_volume20_series, true_range
from core.sl_finder_ghost.models import Candle


def _mk(ts: int, o: float, h: float, l: float, c: float, v: float) -> Candle:
    return Candle(timestamp=ts, open=o, high=h, low=l, close=c, volume=v)


def test_true_range_and_atr14():
    candles = []
    ts = 1_700_000_000
    for i in range(15):
        o = 100.0 + i
        h = o + 1.0
        l = o - 1.0
        c = o + 0.5
        candles.append(_mk(ts + i * 60, o, h, l, c, 100 + i))

    tr = true_range(candles)
    assert len(tr) == 15
    assert abs(tr[0] - 2.0) < 1e-9
    atr = atr14_series(candles)
    assert atr[12] is None
    assert atr[13] is not None
    assert abs(float(atr[13]) - 2.0) < 1e-9


def test_sma_volume20():
    candles = []
    ts = 1_700_100_000
    for i in range(20):
        candles.append(_mk(ts + i * 60, 1.0, 2.0, 0.5, 1.2, float(i + 1)))

    sma = sma_volume20_series(candles)
    assert sma[18] is None
    assert sma[19] is not None
    assert abs(float(sma[19]) - 10.5) < 1e-9
