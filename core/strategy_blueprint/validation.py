"""Validation helpers for Strategy Blueprint inputs."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Dict, List

from .contracts import Candle, DataBundle


def _is_strictly_ascending(candles: List[Candle]) -> bool:
    if len(candles) <= 1:
        return True
    prev = candles[0].ts_utc
    for c in candles[1:]:
        if int(c.ts_utc) <= int(prev):
            return False
        prev = c.ts_utc
    return True


def _check_tail_gaps(tf: str, candles: List[Candle], tf_seconds: int, analysis_window_bars: int) -> None:
    if len(candles) <= 1:
        return
    window = max(2, int(analysis_window_bars))
    tail = candles[-window:]
    prev = int(tail[0].ts_utc)
    for cur in tail[1:]:
        ts = int(cur.ts_utc)
        diff = ts - prev
        if diff != int(tf_seconds):
            if _is_market_closed_calendar_gap(prev, ts, int(tf_seconds)):
                prev = ts
                continue
            raise ValueError(
                f"Gap/step mismatch in {tf}: expected {tf_seconds}s, got {diff}s "
                f"between {prev} and {ts}"
            )
        prev = ts


def _is_year_end_holiday_bucket(probe: datetime) -> bool:
    month = int(probe.month)
    day = int(probe.day)
    hour = int(probe.hour)
    if month == 12 and day == 24 and hour >= 20:
        return True
    if month == 12 and day == 25:
        return True
    if month == 12 and day == 31 and hour >= 20:
        return True
    if month == 1 and day == 1:
        return True
    return False


def _is_market_closed_calendar_gap(prev_ts: int, cur_ts: int, tf_seconds: int) -> bool:
    if int(tf_seconds) <= 0 or int(cur_ts) <= int(prev_ts):
        return False
    if (int(cur_ts) - int(prev_ts)) <= int(tf_seconds):
        return False
    probe = datetime.fromtimestamp(int(prev_ts), tz=timezone.utc) + timedelta(seconds=int(tf_seconds))
    end_dt = datetime.fromtimestamp(int(cur_ts), tz=timezone.utc)
    saw_missing = False
    edge_count = 0
    maintenance_count = 0
    while probe < end_dt:
        saw_missing = True
        wd = probe.weekday()
        hr = probe.hour
        minute = probe.minute
        if wd >= 5:
            probe += timedelta(seconds=int(tf_seconds))
            continue
        if _is_year_end_holiday_bucket(probe):
            probe += timedelta(seconds=int(tf_seconds))
            continue
        if (wd == 4 and hr >= 21) or (wd == 0 and hr <= 3):
            edge_count += 1
            if edge_count > 6:
                return False
            probe += timedelta(seconds=int(tf_seconds))
            continue
        if int(tf_seconds) <= 900 and (
            hr == 23
            or (hr == 22 and minute >= 45)
            or (hr == 0 and minute in {0, 15, 30, 45})
        ):
            maintenance_count += 1
            # Allow short overnight maintenance pauses common on CFDs/Metals.
            if maintenance_count > 8:
                return False
            probe += timedelta(seconds=int(tf_seconds))
            continue
        return False
    return bool(saw_missing)


def drop_last_unclosed_candles(data_bundle: DataBundle) -> DataBundle:
    if not bool(data_bundle.meta.exclude_last_unclosed):
        return data_bundle
    updated: Dict[str, List[Candle]] = {}
    for tf, candles in (data_bundle.timeframes or {}).items():
        seq = list(candles or [])
        updated[str(tf).upper()] = seq[:-1] if len(seq) > 0 else []
    return replace(data_bundle, timeframes=updated)


def validate_data_bundle(data_bundle: DataBundle, analysis_window_bars: int = 200) -> None:
    if data_bundle is None:
        raise ValueError("DataBundle is required")
    if not data_bundle.asset:
        raise ValueError("DataBundle.asset is required")
    if not isinstance(data_bundle.timeframes, dict) or not data_bundle.timeframes:
        raise ValueError("DataBundle.timeframes is required and must be non-empty")

    expected = data_bundle.meta.expected_tf_seconds or {}
    for tf, candles in data_bundle.timeframes.items():
        tf_key = str(tf).upper()
        seq = list(candles or [])
        if not _is_strictly_ascending(seq):
            raise ValueError(f"Non-ascending timestamps in {tf_key}")
        step = int(expected.get(tf_key, 0) or 0)
        if step > 0 and len(seq) >= 2:
            _check_tail_gaps(tf_key, seq, step, analysis_window_bars=analysis_window_bars)


def sanitize_data_bundle(data_bundle: DataBundle, analysis_window_bars: int = 200) -> DataBundle:
    cleaned = drop_last_unclosed_candles(data_bundle)
    validate_data_bundle(cleaned, analysis_window_bars=analysis_window_bars)
    return cleaned


__all__ = [
    "drop_last_unclosed_candles",
    "validate_data_bundle",
    "sanitize_data_bundle",
]
