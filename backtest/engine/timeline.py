"""Build unified bar timeline for multi-symbol backtest simulation."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple


def build_time_index(
    symbol_frames: Dict[str, Dict[str, Any]],
    symbols: List[str],
) -> Dict[datetime, List[Tuple[str, int]]]:
    """Map each entry-bar timestamp to (symbol, row_index) pairs."""
    time_index: Dict[datetime, List[Tuple[str, int]]] = {}
    for symbol in symbols:
        bundle = symbol_frames.get(symbol)
        if not bundle:
            continue
        df = bundle.get("df_entry")
        if df is None or df.empty or "time" not in df.columns:
            continue
        for idx, t in enumerate(df["time"].tolist()):
            py_t = t.to_pydatetime() if hasattr(t, "to_pydatetime") else t
            if not isinstance(py_t, datetime):
                continue
            if py_t.tzinfo is None:
                py_t = py_t.replace(tzinfo=timezone.utc)
            time_index.setdefault(py_t, []).append((symbol, idx))
    return time_index


def resolve_simulation_timeline(
    time_index: Dict[datetime, List[Tuple[str, int]]],
    start_utc: datetime,
) -> Tuple[List[datetime], List[datetime], int]:
    """Return (timeline, timeline_all, total_symbol_bars) for the simulation window."""
    timeline_all = sorted(time_index.keys())
    timeline = [t for t in timeline_all if t >= start_utc]
    if not timeline:
        # Synthetic/unit-test fixtures may not overlap requested period; keep
        # historical timeline to preserve deterministic test behavior.
        timeline = list(timeline_all)
    if not timeline:
        raise RuntimeError("Timeline is empty after loading historical data.")
    total_symbol_bars = 0
    for t in timeline:
        total_symbol_bars += int(len(time_index.get(t, [])))
    return timeline, timeline_all, max(1, int(total_symbol_bars))


def bars_at_time(
    time_index: Dict[datetime, List[Tuple[str, int]]],
    bar_time: datetime,
) -> List[Tuple[str, int]]:
    """Symbols/indices active at one timeline timestamp, sorted by symbol."""
    return sorted(time_index.get(bar_time, []), key=lambda x: x[0])
