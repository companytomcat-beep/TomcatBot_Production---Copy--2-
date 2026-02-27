"""MSE: Market Structure Engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Sequence

from .models import Candle, PivotPoint, StructureEvent
from .pivots import detect_structure_events, infer_trend_context, last_major_bounds


@dataclass(slots=True)
class MSEResult:
    score: float
    status: str
    trend_context: str
    last_event_type: str
    fatigue: bool
    details: dict


def _is_internal_break_against_trend(event: StructureEvent, trend: str) -> bool:
    t = str(trend).upper()
    if str(event.event_type).upper() != "INTERNAL_BREAK":
        return False
    d = str(event.direction).upper()
    if t == "UP" and d == "DOWN":
        return True
    if t == "DOWN" and d == "UP":
        return True
    return False


def _fatigue_state(
    candles: Sequence[Candle],
    major_swings: Sequence[PivotPoint],
    events: Sequence[StructureEvent],
    *,
    fatigue_bars: int,
) -> tuple[bool, str]:
    low_bound, high_bound = last_major_bounds(major_swings)
    if low_bound is None or high_bound is None:
        return (False, "NO_BOUNDS")

    if not candles:
        return (False, "NO_CANDLES")
    last_close = float(candles[-1].close)
    inside_now = float(low_bound) <= last_close <= float(high_bound)

    n = max(3, int(fatigue_bars))
    tail = candles[-n:] if len(candles) >= n else candles
    trapped = all((float(c.high) <= float(high_bound) and float(c.low) >= float(low_bound)) for c in tail)
    choch_present = any(str(e.event_type).upper() == "CHOCH" for e in events[-n:])

    if inside_now and trapped and not choch_present:
        return (True, "TRAPPED_INSIDE_SWING_RANGE")
    return (False, "NO_FATIGUE")


def compute_mse(
    candles: Sequence[Candle],
    major_swings: Sequence[PivotPoint],
    minor_swings: Sequence[PivotPoint],
    *,
    fatigue_bars: int = 12,
    precomputed_events: Sequence[StructureEvent] | None = None,
) -> MSEResult:
    trend = infer_trend_context(major_swings)
    events = list(precomputed_events) if precomputed_events is not None else detect_structure_events(
        candles, major_swings, minor_swings
    )
    last_event = events[-1] if events else None
    last_event_type = str(last_event.event_type).upper() if last_event is not None else "NONE"

    choch_event = None
    for e in reversed(events):
        if str(e.event_type).upper() == "CHOCH":
            choch_event = e
            break
    if choch_event is not None:
        return MSEResult(
            score=100.0,
            status="CHOCH",
            trend_context=trend,
            last_event_type="CHOCH",
            fatigue=False,
            details={
                "event_index": int(choch_event.index),
                "event_direction": str(choch_event.direction),
            },
        )

    last_internal = None
    for e in reversed(events):
        if str(e.event_type).upper() == "INTERNAL_BREAK":
            last_internal = e
            break
    if last_internal is not None and _is_internal_break_against_trend(last_internal, trend):
        return MSEResult(
            score=70.0,
            status="INTERNAL_BREAK",
            trend_context=trend,
            last_event_type=str(last_internal.event_type).upper(),
            fatigue=False,
            details={
                "event_index": int(last_internal.index),
                "event_direction": str(last_internal.direction),
            },
        )

    fatigue, fatigue_reason = _fatigue_state(
        candles,
        major_swings,
        events,
        fatigue_bars=fatigue_bars,
    )
    if fatigue:
        return MSEResult(
            score=40.0,
            status="FATIGUE",
            trend_context=trend,
            last_event_type=last_event_type,
            fatigue=True,
            details={"fatigue_reason": fatigue_reason},
        )

    if last_event is not None and str(last_event.event_type).upper() == "BOS":
        return MSEResult(
            score=10.0,
            status="BOS_HEALTHY",
            trend_context=trend,
            last_event_type="BOS",
            fatigue=False,
            details={
                "event_index": int(last_event.index),
                "event_direction": str(last_event.direction),
            },
        )

    return MSEResult(
        score=40.0,
        status="FATIGUE",
        trend_context=trend,
        last_event_type=last_event_type,
        fatigue=True,
        details={"fatigue_reason": "DEFAULT_NO_CLEAR_BOS"},
    )
