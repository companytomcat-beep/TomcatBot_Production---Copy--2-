from __future__ import annotations

import pytest

from core.avandra_v9.engine import _validate_recent_gap
from core.avandra_v9.models import AvandraDataError, Candle


def _c(ts: int, close: float = 1.0) -> Candle:
    return Candle(
        timestamp=ts,
        open=close,
        high=close + 0.1,
        low=close - 0.1,
        close=close,
        volume=100.0,
        delta=0.0,
    )


def test_gap_across_window_boundary_not_rejected():
    # H4 step = 14400. The large jump crosses into the analysis window but does
    # not fully occur inside it, so it should not be treated as an in-window gap.
    last_ts = 10 * 86400
    candles = [
        _c(last_ts - 12 * 86400, 1.0),  # way outside window
        _c(last_ts - 6 * 3600, 1.1),    # inside last day window
        _c(last_ts - 2 * 3600, 1.2),    # inside last day window
    ]
    _validate_recent_gap(candles, tf="H4", max_gap_intervals=2)


def test_gap_inside_window_rejected_when_exceeds_limit():
    # H1 step = 3600, allowed=2 => max dt=7200.
    candles = [
        _c(1_000_000, 1.0),
        _c(1_003_600, 1.1),   # +1h
        _c(1_014_400, 1.2),   # +3h -> should fail (inside window)
    ]
    with pytest.raises(AvandraDataError):
        _validate_recent_gap(candles, tf="H1", max_gap_intervals=2)


def test_gap_inside_window_allowed_with_higher_tolerance():
    # M15 step = 900, allowed=5 => max dt=4500.
    candles = [
        _c(2_000_000, 1.0),
        _c(2_000_900, 1.1),   # +15m
        _c(2_005_400, 1.2),   # +75m == 5 intervals -> allowed
    ]
    _validate_recent_gap(candles, tf="M15", max_gap_intervals=5)
