from __future__ import annotations

from datetime import datetime, timezone

import pytest

from core.itee.alignment import TF_SECONDS, build_topdown_mapping, normalize_timeframe
from core.itee.models import Candle, ITEEDataError


def _series(start_ts: int, tf: str, count: int, *, gap_after: int | None = None, gap_bars: int = 0):
    step = TF_SECONDS[tf]
    rows = []
    ts = int(start_ts)
    for i in range(count):
        if gap_after is not None and i == gap_after:
            ts += step * int(gap_bars)
        rows.append(
            Candle(
                timestamp=ts,
                open=1.0 + i * 0.001,
                high=1.1 + i * 0.001,
                low=0.9 + i * 0.001,
                close=1.0 + i * 0.001,
                volume=100.0 + i,
            )
        )
        ts += step
    return rows


def test_normalize_drops_last_and_respects_min():
    rows = _series(1700000000, "H1", 12)
    out = normalize_timeframe(rows, "H1", min_candles=10, exclude_last_candle=True, analysis_window=10)
    assert len(out) == 11


def test_small_gap_is_forward_filled():
    rows = _series(1700000000, "H1", 20, gap_after=10, gap_bars=2)
    out = normalize_timeframe(rows, "H1", min_candles=15, exclude_last_candle=False, analysis_window=15)
    # gap_bars=2 means two missing candles between neighbors.
    assert len(out) == 22
    injected = out[10]
    assert injected.open == injected.high == injected.low == injected.close
    assert injected.volume == 0.0


def test_large_gap_raises_data_error():
    rows = _series(1700000000, "H1", 20, gap_after=10, gap_bars=6)
    with pytest.raises(ITEEDataError):
        normalize_timeframe(rows, "H1", min_candles=15, exclude_last_candle=False, analysis_window=15)


def test_weekend_only_gap_is_tolerated():
    fri_20 = int(datetime(2026, 1, 9, 20, 0, tzinfo=timezone.utc).timestamp())
    mon_00 = int(datetime(2026, 1, 12, 0, 0, tzinfo=timezone.utc).timestamp())
    rows = [
        Candle(timestamp=fri_20, open=1.0, high=1.1, low=0.9, close=1.0, volume=100.0),
        Candle(timestamp=mon_00, open=1.02, high=1.12, low=0.92, close=1.01, volume=110.0),
    ]
    out = normalize_timeframe(rows, "H4", min_candles=2, exclude_last_candle=False, analysis_window=10)
    assert len(out) == 2


def test_weekend_boundary_gap_is_tolerated():
    fri_22 = int(datetime(2026, 1, 9, 22, 0, tzinfo=timezone.utc).timestamp())
    mon_00 = int(datetime(2026, 1, 12, 0, 0, tzinfo=timezone.utc).timestamp())
    rows = [
        Candle(timestamp=fri_22, open=1.0, high=1.1, low=0.9, close=1.0, volume=100.0),
        Candle(timestamp=mon_00, open=1.01, high=1.12, low=0.91, close=1.02, volume=110.0),
    ]
    out = normalize_timeframe(rows, "H1", min_candles=2, exclude_last_candle=False, analysis_window=10)
    assert len(out) == 2


def test_h4_christmas_closure_gap_is_tolerated():
    dec24 = int(datetime(2025, 12, 24, 16, 0, tzinfo=timezone.utc).timestamp())
    dec26 = int(datetime(2025, 12, 26, 0, 0, tzinfo=timezone.utc).timestamp())
    rows = [
        Candle(timestamp=dec24, open=1.0, high=1.1, low=0.9, close=1.0, volume=100.0),
        Candle(timestamp=dec26, open=1.02, high=1.12, low=0.92, close=1.01, volume=110.0),
    ]
    out = normalize_timeframe(rows, "H4", min_candles=2, exclude_last_candle=False, analysis_window=10)
    assert len(out) == 2


def test_h4_new_year_closure_gap_is_tolerated():
    dec31 = int(datetime(2025, 12, 31, 20, 0, tzinfo=timezone.utc).timestamp())
    jan2 = int(datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc).timestamp())
    rows = [
        Candle(timestamp=dec31, open=1.0, high=1.1, low=0.9, close=1.0, volume=100.0),
        Candle(timestamp=jan2, open=1.02, high=1.12, low=0.92, close=1.01, volume=110.0),
    ]
    out = normalize_timeframe(rows, "H4", min_candles=2, exclude_last_candle=False, analysis_window=10)
    assert len(out) == 2


def test_topdown_mapping_counts():
    start = 1700006400
    d1 = _series(start, "D1", 5)
    h4 = _series(start, "H4", 40)
    h1 = _series(start, "H1", 200)
    mapping = build_topdown_mapping(d1, h4, h1)
    assert mapping
    full = [m for m in mapping if len(m["h4_indices"]) == 6 and len(m["h1_indices"]) == 24]
    assert full


def test_topdown_mapping_tolerates_single_h1_maintenance_missing():
    start = 1700006400
    d1 = _series(start, "D1", 4)
    h4 = _series(start, "H4", 40)
    h1 = _series(start, "H1", 200)
    # Remove one H1 bar at 22:00 UTC equivalent offset within a covered D1 bucket.
    drop_ts = int(start + 22 * TF_SECONDS["H1"])
    h1 = [c for c in h1 if int(c.timestamp) != drop_ts]
    mapping = build_topdown_mapping(d1, h4, h1)
    assert mapping


def test_topdown_mapping_tolerates_weekend_bucket_missing():
    start = int(datetime(2026, 1, 9, 0, 0, tzinfo=timezone.utc).timestamp())  # Friday
    d1 = [
        Candle(timestamp=start, open=1.0, high=1.1, low=0.9, close=1.0, volume=100.0),
        Candle(timestamp=int(datetime(2026, 1, 12, 0, 0, tzinfo=timezone.utc).timestamp()), open=1.01, high=1.11, low=0.91, close=1.02, volume=120.0),
    ]
    h4 = _series(start, "H4", 6)
    h1 = _series(start, "H1", 24)
    mapping = build_topdown_mapping(d1, h4, h1)
    assert mapping


def test_topdown_mapping_tolerates_year_end_bucket_missing():
    start = int(datetime(2025, 12, 24, 0, 0, tzinfo=timezone.utc).timestamp())
    d1 = [
        Candle(timestamp=start, open=1.0, high=1.1, low=0.9, close=1.0, volume=100.0),
        Candle(timestamp=int(datetime(2025, 12, 25, 0, 0, tzinfo=timezone.utc).timestamp()), open=1.01, high=1.11, low=0.91, close=1.02, volume=120.0),
    ]
    h4_full = _series(start, "H4", 8)
    h4 = [c for c in h4_full if int(c.timestamp) not in {int(datetime(2025, 12, 24, 20, 0, tzinfo=timezone.utc).timestamp()), int(datetime(2025, 12, 25, 0, 0, tzinfo=timezone.utc).timestamp())}]
    h1_full = _series(start, "H1", 48)
    blocked_hours = {
        int(datetime(2025, 12, 24, 20, 0, tzinfo=timezone.utc).timestamp()),
        int(datetime(2025, 12, 24, 21, 0, tzinfo=timezone.utc).timestamp()),
        int(datetime(2025, 12, 24, 22, 0, tzinfo=timezone.utc).timestamp()),
        int(datetime(2025, 12, 24, 23, 0, tzinfo=timezone.utc).timestamp()),
        int(datetime(2025, 12, 25, 0, 0, tzinfo=timezone.utc).timestamp()),
    }
    h1 = [c for c in h1_full if int(c.timestamp) not in blocked_hours]
    mapping = build_topdown_mapping(d1, h4, h1)
    assert mapping
