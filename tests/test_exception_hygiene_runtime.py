import os
import sys
from datetime import datetime, timedelta, timezone

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import main as main_mod
from core.exception_hygiene import reset_exception_counters, snapshot_exception_counters
from core.strategy_blueprint import runtime_bridge as rb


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
            "delta": [50 - i for i in range(rows)],
        }
    )


def test_runtime_bridge_records_runner_exception(monkeypatch):
    reset_exception_counters()
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {"enabled": True, "shadow_mode": False, "dump_json": False},
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": False},
            "ghost_sl": {"enabled": False},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    def _raise_v2(**kwargs):
        raise RuntimeError("v2 boom")

    monkeypatch.setattr(rb, "generate_blueprint_signals_v2", _raise_v2)
    signals, setup = rb.generate_runtime_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )
    assert isinstance(signals, list)
    assert setup is None
    snap = snapshot_exception_counters(reset=False)
    assert int(snap.get("exceptions_caught_count", 0)) >= 1
    by_loc = dict(snap.get("exceptions_by_location", {}) or {})
    assert int(by_loc.get("core.strategy_blueprint.runtime_bridge.generate_runtime_signals", 0)) >= 1


def test_main_post_fill_stat_no_silent_swallow(monkeypatch):
    reset_exception_counters()
    monkeypatch.setattr("live.state._post_fill_stats", None, raising=True)
    main_mod._bump_post_fill_stat("post_fill_reanchor_count", 1)
    snap = snapshot_exception_counters(reset=False)
    assert int(snap.get("exceptions_caught_count", 0)) >= 1
    by_loc = dict(snap.get("exceptions_by_location", {}) or {})
    assert int(by_loc.get("main._bump_post_fill_stat", 0)) >= 1
