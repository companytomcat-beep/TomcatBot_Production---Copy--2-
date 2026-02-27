from __future__ import annotations

from core.sl_finder_ghost.anchors import catalog_anchors, detect_fvg_candidates
from core.sl_finder_ghost.indicators import sma_volume20_series
from core.sl_finder_ghost.models import Candle


def _c(ts: int, o: float, h: float, l: float, c: float, v: float) -> Candle:
    return Candle(timestamp=ts, open=o, high=h, low=l, close=c, volume=v)


def test_fvg_detection_and_grade():
    candles = [
        _c(1, 100, 101.0, 99.5, 100.8, 100),
        _c(2, 100.8, 101.2, 100.0, 100.5, 100),
        _c(3, 102.0, 102.5, 101.6, 102.2, 200),  # low=101.6 > high[0]=101.0 => bullish FVG
    ]
    # pad to make SMA20 valid
    candles = [
        _c(100 + i, 99.0, 99.5, 98.5, 99.0, 100.0) for i in range(20)
    ] + candles

    vol = sma_volume20_series(candles)
    fvg = detect_fvg_candidates(candles, vol)
    assert any(a.anchor_type == "FVG" for a in fvg)
    assert any(a.direction == "BUY" for a in fvg)


def test_ob_grade_a_with_volume_spike():
    candles = []
    ts = 1_700_200_000
    price = 100.0
    # Build stable history for ATR/SMA
    for i in range(20):
        candles.append(_c(ts + i * 60, price, price + 0.4, price - 0.4, price + 0.1, 100.0))
        price += 0.05

    # Opposite bearish candle candidate OB with spike
    candles.append(_c(ts + 20 * 60, 101.0, 101.2, 99.8, 100.0, 220.0))
    # 3 strong bullish displacement candles
    candles.append(_c(ts + 21 * 60, 100.0, 101.5, 99.9, 101.4, 180.0))
    candles.append(_c(ts + 22 * 60, 101.4, 102.7, 101.2, 102.6, 175.0))
    candles.append(_c(ts + 23 * 60, 102.6, 104.0, 102.5, 103.9, 170.0))
    # continue up to support BOS detection
    candles.append(_c(ts + 24 * 60, 103.9, 104.3, 103.4, 104.2, 150.0))
    candles.append(_c(ts + 25 * 60, 104.2, 104.8, 103.8, 104.7, 140.0))

    cat = catalog_anchors(candles)
    anchors = cat["anchors"]
    ob_candidates = [a for a in anchors if a.anchor_type == "OB"]
    assert len(ob_candidates) >= 1
    assert any(a.grade == "A" for a in ob_candidates)
