"""Asia liquidity core (P15/P85) using M15 close prices of current Tehran day."""

from __future__ import annotations

from datetime import date, time
from typing import Dict, List, Optional

from .models import Candle
from .timezones import TEHRAN_OFFSET_MINUTES, utc_to_tehran


def percentile_linear(values_sorted: List[float], pct: float) -> float:
    vals = [float(v) for v in values_sorted]
    if not vals:
        return 0.0
    if len(vals) == 1:
        return float(vals[0])
    p = max(0.0, min(100.0, float(pct)))
    rank = (len(vals) - 1) * (p / 100.0)
    lo = int(rank)
    hi = min(lo + 1, len(vals) - 1)
    frac = rank - lo
    return float(vals[lo] + (vals[hi] - vals[lo]) * frac)


def _in_asia_window(local_t: time) -> bool:
    return (local_t >= time(3, 30)) and (local_t < time(9, 0))


def compute_asia_liquidity_core(
    m15_candles: List[Candle],
    *,
    offset_minutes: int = TEHRAN_OFFSET_MINUTES,
    min_candles: int = 8,
) -> Dict[str, object]:
    if not m15_candles:
        return {"ok": False, "reason": "NO_M15_DATA"}

    day_last = utc_to_tehran(int(m15_candles[-1].timestamp), offset_minutes=offset_minutes).date()
    rows_by_day: Dict[date, List[Candle]] = {}
    for c in m15_candles:
        local_dt = utc_to_tehran(int(c.timestamp), offset_minutes=offset_minutes)
        if _in_asia_window(local_dt.timetz().replace(tzinfo=None)):
            rows_by_day.setdefault(local_dt.date(), []).append(c)

    day_rows = list(rows_by_day.get(day_last, []))
    selected_day = day_last
    if len(day_rows) < int(min_candles):
        completed_days = sorted(day for day, rows in rows_by_day.items() if day < day_last and len(rows) >= int(min_candles))
        if completed_days:
            selected_day = completed_days[-1]
            day_rows = list(rows_by_day[selected_day])
        else:
            return {"ok": False, "reason": "ASIA_WINDOW_INSUFFICIENT_CANDLES", "count": len(day_rows)}

    closes = sorted(float(c.close) for c in day_rows)
    highs = [float(c.high) for c in day_rows]
    lows = [float(c.low) for c in day_rows]
    core_high = percentile_linear(closes, 85.0)
    core_low = percentile_linear(closes, 15.0)
    core_mid = (core_high + core_low) * 0.5

    return {
        "ok": True,
        "day_tehran": str(selected_day),
        "count": len(day_rows),
        "core_high": float(core_high),
        "core_low": float(core_low),
        "core_mid": float(core_mid),
        "asia_high": float(max(highs)),
        "asia_low": float(min(lows)),
    }
