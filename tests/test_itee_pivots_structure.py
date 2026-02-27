from __future__ import annotations

from core.itee.models import Candle, PivotPoint
from core.itee.pivots import (
    detect_fractal_pivots,
    detect_major_swings,
    detect_minor_swings,
    detect_structure_events,
    infer_trend_context,
)


def _mk(ts: int, o: float, h: float, l: float, c: float, v: float = 100.0) -> Candle:
    return Candle(timestamp=ts, open=o, high=h, low=l, close=c, volume=v)


def test_fractal_detection_major_and_minor():
    candles = [
        _mk(1000 + i, 1.0, h, l, 1.0)
        for i, (h, l) in enumerate(
            [
                (1.0, 0.9),
                (1.1, 0.8),
                (1.5, 0.7),
                (1.1, 0.8),
                (1.0, 0.9),
                (1.3, 0.6),
                (1.1, 0.8),
            ]
        )
    ]
    major = detect_fractal_pivots(candles, n=2, strength="MAJOR")
    minor = detect_fractal_pivots(candles, n=1, strength="MINOR")
    assert any(p.kind == "HIGH" and p.index == 2 for p in major)
    assert any(p.kind == "HIGH" and p.index == 2 for p in minor)
    assert any(p.kind == "LOW" and p.index == 5 for p in minor)


def test_structure_close_only_and_choch_priority():
    candles = [
        _mk(1000 + i * 3600, 1.00, 1.02, 0.98, 1.00)
        for i in range(10)
    ]
    # wick-only above major high at i=7 (high=1.25, close=1.18) should not trigger break.
    candles[7] = _mk(candles[7].timestamp, 1.17, 1.25, 1.10, 1.18)
    # close below major low at i=8 -> CHOCH DOWN in UP trend.
    candles[8] = _mk(candles[8].timestamp, 0.96, 0.98, 0.84, 0.86)

    major = [
        PivotPoint(index=1, timestamp=candles[1].timestamp, price=1.10, kind="HIGH", strength="MAJOR"),
        PivotPoint(index=2, timestamp=candles[2].timestamp, price=0.80, kind="LOW", strength="MAJOR"),
        PivotPoint(index=3, timestamp=candles[3].timestamp, price=1.20, kind="HIGH", strength="MAJOR"),
        PivotPoint(index=5, timestamp=candles[5].timestamp, price=0.90, kind="LOW", strength="MAJOR"),
    ]
    minor = [
        PivotPoint(index=6, timestamp=candles[6].timestamp, price=0.95, kind="LOW", strength="MINOR"),
    ]

    assert infer_trend_context(major) == "UP"
    events = detect_structure_events(candles, major, minor)
    # No wick-only break BOS on bar 7.
    assert not any(e.index == 7 and e.event_type in ("BOS", "CHOCH") for e in events)
    # CHOCH should be present on bar 8.
    assert any(e.index == 8 and e.event_type == "CHOCH" and e.direction == "DOWN" for e in events)


def test_internal_minor_break_against_trend():
    candles = [_mk(2000 + i * 3600, 1.0, 1.03, 0.97, 1.0) for i in range(10)]
    candles[8] = _mk(candles[8].timestamp, 0.97, 0.99, 0.93, 0.94)
    major = [
        PivotPoint(index=1, timestamp=candles[1].timestamp, price=1.10, kind="HIGH", strength="MAJOR"),
        PivotPoint(index=2, timestamp=candles[2].timestamp, price=0.80, kind="LOW", strength="MAJOR"),
        PivotPoint(index=3, timestamp=candles[3].timestamp, price=1.20, kind="HIGH", strength="MAJOR"),
        PivotPoint(index=5, timestamp=candles[5].timestamp, price=0.90, kind="LOW", strength="MAJOR"),
    ]
    minor = [PivotPoint(index=6, timestamp=candles[6].timestamp, price=0.95, kind="LOW", strength="MINOR")]
    events = detect_structure_events(candles, major, minor)
    assert any(e.event_type == "INTERNAL_BREAK" and e.direction == "DOWN" for e in events)


def test_major_minor_detectors_return_sorted_points():
    candles = [_mk(3000 + i, 1.0, 1.0 + (i % 3), 0.5 + ((i + 1) % 3), 1.0) for i in range(20)]
    major = detect_major_swings(candles)
    minor = detect_minor_swings(candles)
    assert major == sorted(major, key=lambda p: (p.index, 0 if p.kind == "LOW" else 1))
    assert minor == sorted(minor, key=lambda p: (p.index, 0 if p.kind == "LOW" else 1))
