import pandas as pd

from core.data_engine import compute_incremental_fetch_count


def test_incremental_fetch_count_no_cache_uses_full_warmup():
    out = compute_incremental_fetch_count(
        req_count=260,
        probe_bars=6,
        tf_seconds=900,
        cache_max_time=None,
    )
    assert out == 262


def test_incremental_fetch_count_healthy_cache_uses_probe():
    now = pd.Timestamp("2026-02-25T12:00:00Z")
    cache_t = pd.Timestamp("2026-02-25T11:59:30Z")
    out = compute_incremental_fetch_count(
        req_count=260,
        probe_bars=6,
        tf_seconds=900,
        cache_max_time=cache_t,
        now_utc=now,
    )
    assert out == 6


def test_incremental_fetch_count_stale_cache_is_bounded():
    now = pd.Timestamp("2026-02-25T12:00:00Z")
    # ~20 missing M15 bars
    cache_t = pd.Timestamp("2026-02-25T07:00:00Z")
    out = compute_incremental_fetch_count(
        req_count=260,
        probe_bars=6,
        tf_seconds=900,
        cache_max_time=cache_t,
        now_utc=now,
        backfill_max_bars=40,
        gap_buffer_bars=2,
    )
    assert out == 28

