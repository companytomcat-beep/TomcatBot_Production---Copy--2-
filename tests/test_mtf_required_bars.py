import os
import sys
from datetime import timezone

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.mtf_utils import compute_required_mtf_bar_counts, load_symbol_mtf_data


def _make_df(start: str, freq: str, periods: int) -> pd.DataFrame:
    base = pd.to_datetime(start, utc=True)
    times = pd.date_range(base, periods=periods, freq=freq, tz=timezone.utc)
    return pd.DataFrame(
        {
            "time": times,
            "open": [1.0 + (i * 0.001) for i in range(periods)],
            "high": [1.001 + (i * 0.001) for i in range(periods)],
            "low": [0.999 + (i * 0.001) for i in range(periods)],
            "close": [1.0 + (i * 0.001) for i in range(periods)],
            "tick_volume": [100 + i for i in range(periods)],
            "volume": [100 + i for i in range(periods)],
        }
    )


class CaptureEngine:
    def __init__(self):
        self.calls = []

    def fetch_symbol_data(self, symbol: str, timeframe: str, count: int = 100) -> pd.DataFrame:
        self.calls.append((symbol, str(timeframe).upper(), int(count)))
        tf = str(timeframe).upper()
        freq = "4h" if tf == "H4" else ("1h" if tf == "H1" else "15min")
        periods = max(30, int(count))
        return _make_df("2026-01-01T00:00:00Z", freq, periods)


def test_required_mtf_bars_requested_from_engine():
    cfg = {
        "strategy": {
            "mtf_enabled": True,
            "trend_tf": "H4",
            "confirm_tf": "H1",
            "confirm_tf_enabled": True,
            "entry_tf": "M15",
            "swing_window": 5,
            "trend_swing_window": 7,
            "entry_swing_window": 6,
            "trend_structure_lookback": 260,
            "confirm_structure_lookback": 240,
            "entry_structure_lookback": 220,
            "liquidity_context_lookback_bars": 300,
            "sweep_anchor_lookback_bars": 120,
            "structure_warmup_bars": 40,
        }
    }
    expected = compute_required_mtf_bar_counts(cfg)
    eng = CaptureEngine()
    bundle = load_symbol_mtf_data(ROOT, "EURUSD", eng, cfg)

    assert bundle["mtf_enabled"] is True
    assert bundle["bars_required"]["trend"] == expected["trend"]
    assert bundle["bars_required"]["confirm"] == expected["confirm"]
    assert bundle["bars_required"]["entry"] == expected["entry"]

    by_tf = {}
    for _, tf, cnt in eng.calls:
        by_tf[tf] = cnt

    assert by_tf.get("H4", 0) >= expected["trend"]
    assert by_tf.get("H1", 0) >= expected["confirm"]
    assert by_tf.get("M15", 0) >= expected["entry"]
