from datetime import datetime, timezone

import pandas as pd

from backtest.engine.timeline import (
    bars_at_time,
    build_time_index,
    resolve_simulation_timeline,
)


def test_build_time_index_and_resolve_timeline():
    t0 = datetime(2024, 1, 1, 12, 0, tzinfo=timezone.utc)
    t1 = datetime(2024, 1, 1, 13, 0, tzinfo=timezone.utc)
    frames = {
        "EURUSD": {
            "df_entry": pd.DataFrame(
                {"time": [t0, t1], "open": [1.1, 1.2], "high": [1.2, 1.3], "low": [1.0, 1.1], "close": [1.15, 1.25]}
            )
        },
        "GBPUSD": {
            "df_entry": pd.DataFrame(
                {"time": [t0], "open": [1.3], "high": [1.4], "low": [1.2], "close": [1.35]}
            )
        },
    }
    idx = build_time_index(frames, ["EURUSD", "GBPUSD"])
    assert len(idx[t0]) == 2
    assert len(idx[t1]) == 1
    timeline, timeline_all, total = resolve_simulation_timeline(idx, t0)
    assert timeline == [t0, t1]
    assert timeline_all == [t0, t1]
    assert total == 3
    assert bars_at_time(idx, t0) == [("EURUSD", 0), ("GBPUSD", 0)]
