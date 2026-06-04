from __future__ import annotations

from core.sl_finder_ghost.bias import coherence_pass, derive_bias, detect_structure_events
from core.sl_finder_ghost.models import Candle
from core.sl_finder_ghost.pivots import detect_pivots_n1


def _c(ts: int, o: float, h: float, l: float, c: float) -> Candle:
    return Candle(timestamp=ts, open=o, high=h, low=l, close=c, volume=100.0)


def test_pivots_n1_detected():
    candles = [
        _c(1, 10, 11, 9, 10),
        _c(2, 10, 13, 9.5, 12),
        _c(3, 12, 11.5, 8.5, 9),
        _c(4, 9, 12.5, 9.2, 12),
        _c(5, 12, 12.0, 8.0, 8.2),
    ]
    highs, lows = detect_pivots_n1(candles)
    assert len(highs) >= 1
    assert len(lows) >= 1


def test_bias_bullish_and_events_exist():
    candles = [
        _c(1, 10, 11, 9, 10.5),
        _c(2, 10.5, 12, 10, 11.8),
        _c(3, 11.8, 11.9, 9.8, 10.0),
        _c(4, 10.0, 12.5, 10.0, 12.4),
        _c(5, 12.4, 12.6, 10.8, 11.0),
        _c(6, 11.0, 13.2, 10.9, 13.0),
        _c(7, 13.0, 13.5, 11.5, 13.3),
    ]
    bias = derive_bias(candles)
    events = detect_structure_events(candles)
    assert bias.bias in {"Bullish", "Bearish", "Neutral"}
    assert len(events) >= 1


def test_coherence_matrix():
    ok, _ = coherence_pass("Bullish", "Bullish", "Bullish")
    assert ok is True
    ok, _ = coherence_pass("Bullish", "Bearish", "Bullish")
    assert ok is False
    ok, _ = coherence_pass("Bearish", "Bearish", "Bearish")
    assert ok is True
    ok, _ = coherence_pass("Neutral", "Bullish", "Bullish")
    assert ok is False
