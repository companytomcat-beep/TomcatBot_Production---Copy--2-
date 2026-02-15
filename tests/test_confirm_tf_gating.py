import os
import sys
from datetime import timezone

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import config_loader
from core.mtf_utils import attach_trend_state, compute_confirm_state_df, compute_trend_state_df


def _make_df(start: str, freq: str, closes) -> pd.DataFrame:
    base = pd.to_datetime(start, utc=True)
    times = pd.date_range(base, periods=len(closes), freq=freq, tz=timezone.utc)
    return pd.DataFrame(
        {
            "time": times,
            "open": closes,
            "high": [float(c) + 0.001 for c in closes],
            "low": [float(c) - 0.001 for c in closes],
            "close": closes,
            "tick_volume": [100 + i for i in range(len(closes))],
            "volume": [100 + i for i in range(len(closes))],
        }
    )


def test_confirm_tf_mismatch_downgrades_to_neutral():
    df_entry = _make_df("2026-01-01T00:30:00Z", "15min", [1.0 + (i * 0.001) for i in range(16)])
    df_trend = _make_df("2026-01-01T00:00:00Z", "1h", [1.1, 1.2, 1.3, 1.4])
    df_trend["trend_state"] = "BULLISH"
    df_confirm = _make_df("2026-01-01T00:00:00Z", "1h", [1.4, 1.3, 1.2, 1.1])
    df_confirm["confirm_state"] = "BEARISH"

    out = attach_trend_state(
        df_entry,
        df_trend,
        df_confirm=df_confirm,
        confirm_tf_enabled=True,
    )
    assert "trend_state" in out.columns
    assert "confirm_state" in out.columns
    assert (out["trend_state"] == "NEUTRAL").all()

    aligned_trend = out[["time", "trend_time"]].dropna()
    assert not aligned_trend.empty
    assert (aligned_trend["trend_time"] <= aligned_trend["time"]).all()
    aligned_confirm = out[["time", "confirm_time"]].dropna()
    assert not aligned_confirm.empty
    assert (aligned_confirm["confirm_time"] <= aligned_confirm["time"]).all()


def test_confirm_tf_match_keeps_bearish_state():
    df_entry = _make_df("2026-01-01T00:30:00Z", "15min", [2.0 - (i * 0.001) for i in range(16)])
    df_trend = _make_df("2026-01-01T00:00:00Z", "1h", [2.4, 2.3, 2.2, 2.1])
    df_trend["trend_state"] = "BEARISH"
    df_confirm = _make_df("2026-01-01T00:00:00Z", "1h", [2.35, 2.25, 2.15, 2.05])
    df_confirm["confirm_state"] = "BEARISH"

    out = attach_trend_state(
        df_entry,
        df_trend,
        df_confirm=df_confirm,
        confirm_tf_enabled=True,
    )
    assert (out["trend_state"] == "BEARISH").all()
    assert (out["confirm_state"] == "BEARISH").all()


def test_confirm_tf_incremental_stability_on_overlapping_timestamps():
    trend_closes_a = [
        100.0, 101.5, 99.0, 102.0, 100.0, 103.0, 101.0, 104.0, 102.0, 105.0, 103.0, 106.0
    ]
    confirm_closes_a = [
        100.0, 100.8, 99.4, 101.1, 99.7, 101.8, 100.3, 102.0, 100.5, 102.4, 100.9, 102.9
    ]
    trend_future = [107.0, 105.5, 108.0, 106.0]
    confirm_future = [103.3, 101.5, 103.8, 102.1]

    df_trend_a = _make_df("2026-01-01T00:00:00Z", "1h", trend_closes_a)
    df_confirm_a = _make_df("2026-01-01T00:00:00Z", "1h", confirm_closes_a)
    df_entry_a = _make_df("2026-01-01T00:15:00Z", "15min", [100.0 + (i * 0.05) for i in range(44)])

    df_trend_b = pd.concat(
        [df_trend_a, _make_df("2026-01-01T12:00:00Z", "1h", trend_future)],
        ignore_index=True,
    )
    df_confirm_b = pd.concat(
        [df_confirm_a, _make_df("2026-01-01T12:00:00Z", "1h", confirm_future)],
        ignore_index=True,
    )
    df_entry_b = pd.concat(
        [df_entry_a, _make_df("2026-01-01T11:15:00Z", "15min", [102.2, 102.3, 102.4, 102.5])],
        ignore_index=True,
    )

    old_loaded = config_loader.config._loaded
    old_data = dict(config_loader.config._data) if isinstance(config_loader.config._data, dict) else config_loader.config._data
    try:
        config_loader.config._loaded = True
        config_loader.config._data = {"strategy": {"swing_window": 2, "trend_swing_window": 2}}

        trend_a = compute_trend_state_df(df_trend_a, method="swing_bos")
        trend_b = compute_trend_state_df(df_trend_b, method="swing_bos")
        confirm_a = compute_confirm_state_df(df_confirm_a, method="swing_bos")
        confirm_b = compute_confirm_state_df(df_confirm_b, method="swing_bos")

        out_a = attach_trend_state(
            df_entry_a,
            trend_a,
            df_confirm=confirm_a,
            confirm_tf_enabled=True,
        )
        out_b = attach_trend_state(
            df_entry_b,
            trend_b,
            df_confirm=confirm_b,
            confirm_tf_enabled=True,
        )
    finally:
        config_loader.config._loaded = old_loaded
        config_loader.config._data = old_data

    lhs = out_a[["time", "trend_state"]].rename(columns={"trend_state": "state_a"})
    rhs = out_b[["time", "trend_state"]].rename(columns={"trend_state": "state_b"})
    merged = lhs.merge(rhs, on="time", how="inner")
    assert len(merged) == len(out_a)
    assert (merged["state_a"] == merged["state_b"]).all()

    aligned_trend = out_b[["time", "trend_time"]].dropna()
    assert (aligned_trend["trend_time"] <= aligned_trend["time"]).all()
    aligned_confirm = out_b[["time", "confirm_time"]].dropna()
    assert (aligned_confirm["confirm_time"] <= aligned_confirm["time"]).all()
