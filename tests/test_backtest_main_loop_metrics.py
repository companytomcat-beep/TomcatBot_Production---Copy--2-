import os
import sys
from datetime import datetime, timedelta, timezone

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backtest.run_backtest import (
    _build_entry_runtime_metrics,
    _bundle_runtime_atr,
    _bundle_runtime_regime,
)
from core.signal_dedup import atr_from_frame
from core.volatility_analyzer import analyze_volatility


def _mk_df(rows: int, start: datetime, step_minutes: int, base: float) -> pd.DataFrame:
    times = [start + timedelta(minutes=step_minutes * i) for i in range(rows)]
    return pd.DataFrame(
        {
            "time": times,
            "open": [base + (i * 0.0001) for i in range(rows)],
            "high": [base + 0.0003 + (i * 0.0001) for i in range(rows)],
            "low": [base - 0.0003 + (i * 0.0001) for i in range(rows)],
            "close": [base + 0.0001 + (i * 0.0001) for i in range(rows)],
            "tick_volume": [100 + i for i in range(rows)],
            "volume": [100 + i for i in range(rows)],
        }
    )


def test_cached_atr_matches_prefix_helper_for_multiple_periods():
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    df = _mk_df(120, start, 15, 1.0900)
    bundle = {"runtime_metrics": _build_entry_runtime_metrics(df)}

    for period in (5, 14, 21):
        for idx in (0, 5, 20, 50, 119):
            hist = df.iloc[: idx + 1]
            expected = atr_from_frame(hist, period=period)
            actual = _bundle_runtime_atr(bundle, idx, period=period)
            assert abs(actual - expected) < 1e-12


def test_cached_regime_matches_prefix_volatility_analysis():
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    df = _mk_df(120, start, 15, 1.0900)
    bundle = {"runtime_metrics": _build_entry_runtime_metrics(df)}

    for idx in (0, 5, 20, 50, 119):
        hist = df.iloc[: idx + 1]
        expected = str(analyze_volatility(hist).get("regime", "NORMAL")).upper()
        actual = _bundle_runtime_regime(bundle, idx, atr_window=14)
        assert actual == expected
