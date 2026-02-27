"""Public API for Ghost v4.0 SL Finder."""

from __future__ import annotations

from typing import Any, List, Sequence

from .models import Candle, GhostSLResult, GhostStatusCode
from .protocol import run_ghost_protocol


def _coerce(raw: Sequence[Any]) -> List[Candle]:
    out = [Candle.from_obj(x) for x in raw]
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


def _drop_last(candles: List[Candle], exclude_last_candle: bool) -> List[Candle]:
    if not exclude_last_candle:
        return list(candles)
    if len(candles) <= 1:
        return []
    return list(candles[:-1])


def compute_sl_package(
    *,
    h4: Sequence[Any],
    h1: Sequence[Any],
    m15: Sequence[Any],
    entry: float,
    tick_size: float,
    exclude_last_candle: bool = True,
) -> GhostSLResult:
    result = GhostSLResult.empty()
    try:
        h4_c = _drop_last(_coerce(h4), exclude_last_candle)
        h1_c = _drop_last(_coerce(h1), exclude_last_candle)
        m15_c = _drop_last(_coerce(m15), exclude_last_candle)
    except Exception:
        result.H4.status = GhostStatusCode.ERR_INCOMPLETE_DATA
        result.H1.status = GhostStatusCode.ERR_INCOMPLETE_DATA
        result.M15.status = GhostStatusCode.ERR_INCOMPLETE_DATA
        result.H4.gate_failed = "INPUT"
        result.H1.gate_failed = "INPUT"
        result.M15.gate_failed = "INPUT"
        return result

    return run_ghost_protocol(
        h4=h4_c,
        h1=h1_c,
        m15=m15_c,
        entry=float(entry),
        tick_size=float(tick_size),
    )
