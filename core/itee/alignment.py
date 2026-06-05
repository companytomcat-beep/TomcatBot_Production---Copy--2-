"""Data normalization, gap handling, and multi-timeframe alignment for ITEE."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Sequence, Tuple

from .models import Candle, ITEEDataError


TF_SECONDS: Dict[str, int] = {
    "D1": 86400,
    "H4": 14400,
    "H1": 3600,
    "M15": 900,
}


@dataclass(slots=True)
class AlignmentResult:
    d1: List[Candle]
    h4: List[Candle]
    h1: List[Candle]
    mapping: List[Dict[str, Any]]


def _is_year_end_holiday_bucket(dt: datetime) -> bool:
    month = int(dt.month)
    day = int(dt.day)
    hour = int(dt.hour)
    if month == 12 and day == 24 and hour >= 20:
        return True
    if month == 12 and day == 25:
        return True
    if month == 12 and day == 31 and hour >= 20:
        return True
    if month == 1 and day == 1:
        return True
    return False


def _coerce_candles(raw: Sequence[Any]) -> List[Candle]:
    out = [Candle.from_obj(item) for item in raw]
    out = sorted(out, key=lambda c: int(c.timestamp))
    dedup: List[Candle] = []
    seen = set()
    for c in out:
        ts = int(c.timestamp)
        if ts in seen:
            continue
        seen.add(ts)
        dedup.append(c)
    return dedup


def _drop_last(candles: List[Candle], *, exclude_last_candle: bool) -> List[Candle]:
    if not exclude_last_candle:
        return list(candles)
    if len(candles) <= 1:
        raise ITEEDataError(
            f"Insufficient candles after excluding open bar: need >1, got {len(candles)}"
        )
    return list(candles[:-1])


def _is_tolerable_calendar_gap(prev_ts: int, cur_ts: int, step: int) -> bool:
    """
    Return True when all missing bars between prev->cur are during market-closed calendar windows:
    - weekend UTC (Sat/Sun)
    - Friday late session edge (>=21:00 UTC)
    - Monday early session edge (<=03:00 UTC)
    """
    if cur_ts <= (prev_ts + step):
        return False
    saw_missing = False
    edge_count = 0
    ts = int(prev_ts) + int(step)
    while ts < int(cur_ts):
        saw_missing = True
        dt = datetime.fromtimestamp(int(ts), tz=timezone.utc)
        wd = dt.weekday()
        hr = dt.hour
        if wd >= 5:
            ts += int(step)
            continue
        if _is_year_end_holiday_bucket(dt):
            ts += int(step)
            continue
        if (wd == 4 and hr >= 21) or (wd == 0 and hr <= 3):
            edge_count += 1
            if edge_count > 6:
                return False
            ts += int(step)
            continue
        return False
        ts += int(step)
    return saw_missing


def _is_tolerable_bucket_missing(ts: int, *, tf: str) -> bool:
    """
    Allow missing timestamps caused by known session-closed windows.
    For H1, tolerate one missing maintenance-hour candle in addition to weekend edges.
    """
    dt = datetime.fromtimestamp(int(ts), tz=timezone.utc)
    wd = dt.weekday()
    hr = dt.hour
    if wd >= 5:
        return True
    if _is_year_end_holiday_bucket(dt):
        return True
    if (wd == 4 and hr >= 21) or (wd == 0 and hr <= 3):
        return True
    if str(tf).upper() == "H1" and hr in {21, 22, 23, 0}:
        return True
    return False


def _fill_small_gaps(candles: List[Candle], tf_seconds: int, *, analysis_window: int) -> List[Candle]:
    if len(candles) <= 1:
        return list(candles)

    out: List[Candle] = [candles[0]]
    step = int(tf_seconds)
    window = max(5, int(analysis_window))
    tail_start = max(1, len(candles) - window)

    for j, cur in enumerate(candles[1:], start=1):
        prev = out[-1]
        dt = int(cur.timestamp) - int(prev.timestamp)
        if dt <= 0:
            raise ITEEDataError("Non-monotonic timestamp sequence detected")
        # Enforce/fill gaps only inside the active analysis tail window.
        if j < tail_start:
            out.append(cur)
            continue
        missing = (dt // step) - 1
        if missing <= 0:
            out.append(cur)
            continue
        if _is_tolerable_calendar_gap(int(prev.timestamp), int(cur.timestamp), step):
            out.append(cur)
            continue
        # Spec: minor gaps up to 3 are tolerated via synthetic forward-fill.
        if missing <= 3:
            prev_close = float(prev.close)
            for i in range(missing):
                ts = int(prev.timestamp) + step * (i + 1)
                synth = Candle(
                    timestamp=ts,
                    open=prev_close,
                    high=prev_close,
                    low=prev_close,
                    close=prev_close,
                    volume=0.0,
                    synthetic=True,
                )
                out.append(synth)
            out.append(cur)
            continue
        raise ITEEDataError(f"Large gap unresolved: missing={missing} tf_seconds={step}")
    return out


def _validate_window_gaps(candles: List[Candle], tf_seconds: int, *, analysis_window: int) -> None:
    if len(candles) <= 1:
        return
    window = max(5, int(analysis_window))
    start = max(1, len(candles) - window)
    step = int(tf_seconds)
    for i in range(start, len(candles)):
        dt = int(candles[i].timestamp) - int(candles[i - 1].timestamp)
        if dt == step:
            continue
        if dt > step and _is_tolerable_calendar_gap(
            int(candles[i - 1].timestamp),
            int(candles[i].timestamp),
            step,
        ):
            continue
        if dt != step:
            raise ITEEDataError(
                f"Gap validation failed in analysis window at idx={i} dt={dt} expected={step}"
            )


def normalize_timeframe(
    raw: Sequence[Any],
    tf: str,
    *,
    min_candles: int = 200,
    exclude_last_candle: bool = True,
    analysis_window: int = 200,
) -> List[Candle]:
    tf_u = str(tf).upper()
    if tf_u not in TF_SECONDS:
        raise ITEEDataError(f"Unsupported timeframe: {tf}")
    candles = _coerce_candles(raw)
    candles = _drop_last(candles, exclude_last_candle=exclude_last_candle)
    candles = _fill_small_gaps(candles, TF_SECONDS[tf_u], analysis_window=analysis_window)
    if len(candles) < int(min_candles):
        raise ITEEDataError(f"{tf_u} candles below minimum: {len(candles)} < {min_candles}")
    _validate_window_gaps(candles, TF_SECONDS[tf_u], analysis_window=analysis_window)
    return candles


def _resolve_bucket_indices(
    candles: Sequence[Candle],
    target_ts: Sequence[int],
    *,
    step: int,
) -> Tuple[List[int], List[int]]:
    by_ts = {int(c.timestamp): i for i, c in enumerate(candles)}
    ts_sorted = sorted(by_ts.keys())
    half_step = max(1, int(step) // 2)
    indices: List[int] = []
    missing: List[int] = []
    for ts in target_ts:
        ts_i = int(ts)
        if ts_i in by_ts:
            indices.append(by_ts[ts_i])
            continue
        nearest: int | None = None
        for cand in ts_sorted:
            if abs(int(cand) - ts_i) <= half_step:
                nearest = int(cand)
                break
        if nearest is not None:
            indices.append(by_ts[nearest])
        else:
            missing.append(ts_i)
    return indices, missing


def build_topdown_mapping(d1: Sequence[Candle], h4: Sequence[Candle], h1: Sequence[Candle]) -> List[Dict[str, Any]]:
    map_rows: List[Dict[str, Any]] = []
    validated = 0

    for i, d in enumerate(d1):
        start = int(d.timestamp)
        h4_ts = [start + (k * TF_SECONDS["H4"]) for k in range(6)]
        h1_ts = [start + (k * TF_SECONDS["H1"]) for k in range(24)]
        h4_idx, missing_h4 = _resolve_bucket_indices(h4, h4_ts, step=TF_SECONDS["H4"])
        h1_idx, missing_h1 = _resolve_bucket_indices(h1, h1_ts, step=TF_SECONDS["H1"])
        row = {"d1_index": i, "d1_timestamp": start, "h4_indices": h4_idx, "h1_indices": h1_idx}
        map_rows.append(row)

        # Validate full buckets only where data coverage exists in both lower TFs.
        h4_covered = all((ts >= int(h4[0].timestamp) and ts <= int(h4[-1].timestamp)) for ts in h4_ts)
        h1_covered = all((ts >= int(h1[0].timestamp) and ts <= int(h1[-1].timestamp)) for ts in h1_ts)
        if h4_covered and h1_covered:
            validated += 1
            h4_missing_ok = len(missing_h4) == 0 or all(
                _is_tolerable_bucket_missing(ts, tf="H4") for ts in missing_h4
            )
            h1_missing_ok = len(missing_h1) == 0 or all(
                _is_tolerable_bucket_missing(ts, tf="H1") for ts in missing_h1
            )
            if not (h4_missing_ok and h1_missing_ok):
                raise ITEEDataError(
                    "Top-down alignment failed at D1 ts="
                    f"{start}: h4={len(h4_idx)} missing_h4={len(missing_h4)} "
                    f"h1={len(h1_idx)} missing_h1={len(missing_h1)}"
                )

    if validated == 0:
        raise ITEEDataError("No fully-covered D1 buckets available for top-down alignment validation")
    return map_rows


def normalize_and_align(
    d1_raw: Sequence[Any],
    h4_raw: Sequence[Any],
    h1_raw: Sequence[Any],
    *,
    min_candles: int = 200,
    exclude_last_candle: bool = True,
    analysis_window: int = 200,
) -> AlignmentResult:
    d1 = normalize_timeframe(
        d1_raw,
        "D1",
        min_candles=min_candles,
        exclude_last_candle=exclude_last_candle,
        analysis_window=analysis_window,
    )
    h4 = normalize_timeframe(
        h4_raw,
        "H4",
        min_candles=min_candles,
        exclude_last_candle=exclude_last_candle,
        analysis_window=analysis_window,
    )
    h1 = normalize_timeframe(
        h1_raw,
        "H1",
        min_candles=min_candles,
        exclude_last_candle=exclude_last_candle,
        analysis_window=analysis_window,
    )
    mapping = build_topdown_mapping(d1, h4, h1)
    return AlignmentResult(d1=d1, h4=h4, h1=h1, mapping=mapping)
