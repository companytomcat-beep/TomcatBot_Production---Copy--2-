import os
import sys
from datetime import datetime, timedelta, timezone

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.mtf_utils import compute_unified_timeframe_requirements, load_symbol_mtf_data


def _mk_df(rows: int, start: datetime, step_minutes: int) -> pd.DataFrame:
    times = [start + timedelta(minutes=step_minutes * i) for i in range(rows)]
    base = 1.0
    data = {
        "time": times,
        "open": [base + (i * 0.0001) for i in range(rows)],
        "high": [base + 0.0003 + (i * 0.0001) for i in range(rows)],
        "low": [base - 0.0003 + (i * 0.0001) for i in range(rows)],
        "close": [base + 0.00005 + (i * 0.0001) for i in range(rows)],
        "tick_volume": [100 + i for i in range(rows)],
    }
    return pd.DataFrame(data)


def test_compute_unified_timeframe_requirements_respects_module_needs():
    cfg = {
        "strategy": {
            "mtf_enabled": True,
            "trend_tf": "H4",
            "confirm_tf": "H1",
            "confirm_tf_enabled": True,
            "entry_tf": "M15",
            "trend_fetch_bars": 100,
            "confirm_fetch_bars": 120,
            "entry_fetch_bars": 140,
        },
        "itee": {"enabled": True, "recommended_candles": 500, "min_candles": 200},
        "avandra": {"enabled": True, "recommended_candles": 450},
        "ghost_sl": {"enabled": True, "recommended_candles": 120},
        "wall_hunter": {"enabled": True, "recommended_candles": 320},
    }
    req = compute_unified_timeframe_requirements(cfg)
    assert req["D1"] == 500
    assert req["H4"] == 500
    assert req["H1"] == 500
    assert req["M15"] == 450


def test_load_symbol_mtf_data_uses_preloaded_frames_without_engine_fetch():
    class _Engine:
        calls = 0

        def fetch_symbol_data(self, *args, **kwargs):
            self.calls += 1
            raise AssertionError("engine.fetch_symbol_data should not be called when preloaded frames are present")

    cfg = {
        "strategy": {
            "mtf_enabled": True,
            "trend_tf": "H4",
            "confirm_tf": "H1",
            "confirm_tf_enabled": True,
            "entry_tf": "M15",
            "trend_fetch_bars": 80,
            "confirm_fetch_bars": 70,
            "entry_fetch_bars": 90,
        },
        "execution": {
            "signal_use_closed_bars_only": True,
            "incremental_data_enabled": True,
        },
    }
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    preloaded = {
        "H4": _mk_df(300, start, 240),
        "H1": _mk_df(300, start, 60),
        "M15": _mk_df(300, start, 15),
    }
    eng = _Engine()
    out = load_symbol_mtf_data(
        ROOT,
        "EURUSD",
        eng,
        cfg,
        preloaded_by_tf=preloaded,
    )
    assert out["mtf_enabled"] is True
    assert out["df_entry"] is not None and not out["df_entry"].empty
    assert out["df_trend"] is not None and not out["df_trend"].empty
    assert out["df_confirm"] is not None and not out["df_confirm"].empty
    assert "trend_state" in out["df_entry"].columns
    assert eng.calls == 0


def test_compute_unified_timeframe_requirements_respects_blueprint_module_toggles():
    cfg = {
        "strategy": {
            "mtf_enabled": False,
            "trend_tf": "H4",
        },
        "strategy_blueprint": {"enabled": True},
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": True},
        },
        "itee": {"enabled": False, "recommended_candles": 500, "min_candles": 200},
        "avandra": {"enabled": False, "recommended_candles": 500},
        "ghost_sl": {"enabled": False, "recommended_candles": 120},
        "wall_hunter": {"enabled": False, "recommended_candles": 320},
    }
    req = compute_unified_timeframe_requirements(cfg)
    assert req["D1"] == 500
    assert req["H4"] == 500
    assert req["H1"] == 500
    assert req["M15"] == 500
