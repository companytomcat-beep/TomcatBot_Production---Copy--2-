"""Validation helpers for Strategy Blueprint inputs."""

from __future__ import annotations

from dataclasses import replace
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
            raise ValueError(
                f"Gap/step mismatch in {tf}: expected {tf_seconds}s, got {diff}s "
                f"between {prev} and {ts}"
            )
        prev = ts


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
