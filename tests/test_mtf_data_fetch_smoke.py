import os
import sys
from datetime import timezone

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.mtf_utils import load_symbol_mtf_data


def _make_df(start: str, freq: str, periods: int) -> pd.DataFrame:
    base = pd.to_datetime(start, utc=True)
    times = pd.date_range(base, periods=periods, freq=freq, tz=timezone.utc)
    data = {
        "time": times,
        "open": [1.0 + (i * 0.001) for i in range(periods)],
        "high": [1.001 + (i * 0.001) for i in range(periods)],
        "low": [0.999 + (i * 0.001) for i in range(periods)],
        "close": [1.0 + (i * 0.001) for i in range(periods)],
        "tick_volume": [100 + i for i in range(periods)],
        "volume": [100 + i for i in range(periods)],
    }
    return pd.DataFrame(data)


class DummyEngine:
    def __init__(self):
        self.frames = {
            "H4": _make_df("2026-01-01T00:00:00Z", "4h", 10),
            "H1": _make_df("2026-01-01T00:00:00Z", "1h", 20),
            "M15": _make_df("2026-01-01T00:00:00Z", "15min", 40),
        }

    def fetch_symbol_data(self, symbol: str, timeframe: str) -> pd.DataFrame:
        _ = symbol
        return self.frames.get(str(timeframe).upper(), pd.DataFrame()).copy()


def test_mtf_data_fetch_smoke():
    cfg = {
        "strategy": {
            "mtf_enabled": True,
            "trend_tf": "H4",
            "confirm_tf": "H1",
            "confirm_tf_enabled": True,
            "entry_tf": "M15",
        }
    }
    bundle = load_symbol_mtf_data(ROOT, "EURUSD", DummyEngine(), cfg)

    assert bundle["mtf_enabled"] is True
    assert bundle["entry_tf"] == "M15"
    assert not bundle["df_entry"].empty
    assert not bundle["df_trend"].empty
    assert bundle["df_confirm"] is not None
    assert not bundle["df_confirm"].empty
    assert "trend_state" in bundle["df_entry"].columns
    assert "entry_structure_state" in bundle["df_entry"].columns
    assert "entry_structure_event_type" in bundle["df_entry"].columns
    assert "entry_structure_event_direction" in bundle["df_entry"].columns
    assert set(bundle["df_entry"]["trend_state"].dropna().astype(str).str.upper().unique()).issubset(
        {"BULLISH", "BEARISH", "NEUTRAL"}
    )
    assert set(bundle["df_entry"]["entry_structure_state"].dropna().astype(str).str.upper().unique()).issubset(
        {"BULLISH", "BEARISH", "NEUTRAL"}
    )
    assert set(bundle["df_entry"]["entry_structure_event_type"].dropna().astype(str).str.upper().unique()).issubset(
        {"BOS", "CHOCH", "NONE"}
    )

    aligned = bundle["df_entry"][["time", "trend_time"]].dropna()
    assert not aligned.empty
    assert (aligned["trend_time"] <= aligned["time"]).all()


def test_mtf_disabled_uses_single_timeframe():
    cfg = {
        "strategy": {
            "mtf_enabled": False,
            "trend_tf": "H4",
            "confirm_tf": "H1",
            "confirm_tf_enabled": True,
            "entry_tf": "M15",
        }
    }
    bundle = load_symbol_mtf_data(ROOT, "EURUSD", DummyEngine(), cfg)
    assert bundle["mtf_enabled"] is False
    assert bundle["entry_tf"] == "H4"
    assert bundle["df_confirm"] is None
    assert not bundle["df_entry"].empty
    assert not bundle["df_trend"].empty
    assert (bundle["df_entry"]["trend_state"] == "NEUTRAL").all()
    assert (bundle["df_entry"]["entry_structure_state"] == "NEUTRAL").all()
    assert (bundle["df_entry"]["entry_structure_event_type"] == "NONE").all()
