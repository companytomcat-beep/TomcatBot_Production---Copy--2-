from __future__ import annotations

import pytest

from core.wall_hunter.indicators import atr14, sma_volume20, true_range
from core.wall_hunter.models import Candle


def _c(ts: int, o: float, h: float, l: float, cl: float, v: float) -> Candle:
    return Candle(timestamp=ts, open=o, high=h, low=l, close=cl, volume=v)


def test_true_range_uses_prev_close_gap():
    candles = [
        _c(1, 10.0, 10.5, 9.5, 10.0, 100.0),
        _c(2, 10.0, 10.2, 9.8, 9.9, 100.0),
        _c(3, 11.0, 11.2, 10.9, 11.1, 100.0),  # gap vs prev close(9.9)
    ]
    tr = true_range(candles)
    assert len(tr) == 3
    assert tr[0] == pytest.approx(1.0)
    assert tr[1] == pytest.approx(0.4)
    assert tr[2] == pytest.approx(1.3)


def test_atr14_tr_and_hl_modes_differ_on_gaps():
    candles = []
    for i in range(20):
        if i == 10:
            candles.append(_c(i, 110.0, 110.5, 109.5, 110.2, 100 + i))
        else:
            base = 100.0 + i * 0.1
            candles.append(_c(i, base, base + 0.4, base - 0.4, base + 0.1, 100 + i))
    atr_tr = atr14(candles, mode="TR", period=14)
    atr_hl = atr14(candles, mode="HL", period=14)
    assert len(atr_tr) == len(candles)
    assert len(atr_hl) == len(candles)
    assert atr_tr[-1] is not None
    assert atr_hl[-1] is not None
    assert float(atr_tr[-1]) > float(atr_hl[-1])


def test_sma_volume20():
    candles = [_c(i, 1, 2, 0, 1, float(i + 1)) for i in range(25)]
    sma = sma_volume20(candles, period=20)
    assert len(sma) == 25
    assert sma[18] is None
    assert sma[19] == 10.5
    assert sma[24] == 15.5
