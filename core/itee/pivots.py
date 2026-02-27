"""Pivot/swing and structure-event detection for ITEE."""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, Iterable, List, Sequence, Tuple

from .models import Candle, PivotPoint, StructureEvent


def detect_fractal_pivots(candles: Sequence[Candle], n: int, *, strength: str) -> List[PivotPoint]:
    """Detect fractal pivots with deterministic tie-free rules."""
    w = int(max(1, n))
    if len(candles) < (2 * w + 1):
        return []
    pivots: List[PivotPoint] = []
    highs = [float(c.high) for c in candles]
    lows = [float(c.low) for c in candles]

    for i in range(w, len(candles) - w):
        h = highs[i]
        l = lows[i]
        left_h = highs[i - w : i]
        right_h = highs[i + 1 : i + w + 1]
        left_l = lows[i - w : i]
        right_l = lows[i + 1 : i + w + 1]

        if all(h > x for x in left_h) and all(h > x for x in right_h):
            pivots.append(
                PivotPoint(
                    index=i,
                    timestamp=int(candles[i].timestamp),
                    price=float(h),
                    kind="HIGH",
                    strength=strength,
                )
            )
        if all(l < x for x in left_l) and all(l < x for x in right_l):
            pivots.append(
                PivotPoint(
                    index=i,
                    timestamp=int(candles[i].timestamp),
                    price=float(l),
                    kind="LOW",
                    strength=strength,
                )
            )
    pivots.sort(key=lambda p: (p.index, 0 if p.kind == "LOW" else 1))
    return pivots


def detect_major_swings(candles: Sequence[Candle]) -> List[PivotPoint]:
    return detect_fractal_pivots(candles, n=2, strength="MAJOR")


def detect_minor_swings(candles: Sequence[Candle]) -> List[PivotPoint]:
    return detect_fractal_pivots(candles, n=1, strength="MINOR")


def _latest_two(prices: List[PivotPoint], kind: str) -> Tuple[PivotPoint | None, PivotPoint | None]:
    filtered = [p for p in prices if p.kind == kind]
    if len(filtered) < 2:
        return (None, None)
    return filtered[-2], filtered[-1]


def infer_trend_context(major_swings: Sequence[PivotPoint]) -> str:
    """Infer UP/DOWN/RANGE from latest major highs/lows."""
    h1, h2 = _latest_two(list(major_swings), "HIGH")
    l1, l2 = _latest_two(list(major_swings), "LOW")
    if h1 is None or h2 is None or l1 is None or l2 is None:
        return "RANGE"
    hh = float(h2.price) > float(h1.price)
    hl = float(l2.price) > float(l1.price)
    lh = float(h2.price) < float(h1.price)
    ll = float(l2.price) < float(l1.price)
    if hh and hl:
        return "UP"
    if lh and ll:
        return "DOWN"
    return "RANGE"


def _confirm_map(swings: Sequence[PivotPoint], confirm_delay: int) -> Dict[int, List[PivotPoint]]:
    out: Dict[int, List[PivotPoint]] = defaultdict(list)
    d = max(0, int(confirm_delay))
    for s in swings:
        out[int(s.index + d)].append(s)
    return out


def detect_structure_events(
    candles: Sequence[Candle],
    major_swings: Sequence[PivotPoint],
    minor_swings: Sequence[PivotPoint],
) -> List[StructureEvent]:
    """Detect close-only BOS/CHoCH/internal-break events."""
    if not candles:
        return []

    major_confirmed_at = _confirm_map(major_swings, 2)
    minor_confirmed_at = _confirm_map(minor_swings, 1)

    active_major: List[PivotPoint] = []
    active_minor: List[PivotPoint] = []
    events: List[StructureEvent] = []
    broken_major_high_ts = set()
    broken_major_low_ts = set()
    broken_minor_high_ts = set()
    broken_minor_low_ts = set()

    trend = "RANGE"
    last_major_high: PivotPoint | None = None
    last_major_low: PivotPoint | None = None
    last_minor_high: PivotPoint | None = None
    last_minor_low: PivotPoint | None = None

    for i, c in enumerate(candles):
        for s in major_confirmed_at.get(i, []):
            active_major.append(s)
            if s.kind == "HIGH":
                last_major_high = s
            else:
                last_major_low = s
        for s in minor_confirmed_at.get(i, []):
            active_minor.append(s)
            if s.kind == "HIGH":
                last_minor_high = s
            else:
                last_minor_low = s

        trend = infer_trend_context(active_major)
        close = float(c.close)

        if last_major_high is not None and close > float(last_major_high.price):
            key = int(last_major_high.timestamp)
            if key not in broken_major_high_ts:
                evt_type = "CHOCH" if trend == "DOWN" else "BOS"
                events.append(
                    StructureEvent(
                        index=i,
                        timestamp=int(c.timestamp),
                        event_type=evt_type,
                        direction="UP",
                        level_price=float(last_major_high.price),
                        close_price=close,
                        major=True,
                    )
                )
                broken_major_high_ts.add(key)

        if last_major_low is not None and close < float(last_major_low.price):
            key = int(last_major_low.timestamp)
            if key not in broken_major_low_ts:
                evt_type = "CHOCH" if trend == "UP" else "BOS"
                events.append(
                    StructureEvent(
                        index=i,
                        timestamp=int(c.timestamp),
                        event_type=evt_type,
                        direction="DOWN",
                        level_price=float(last_major_low.price),
                        close_price=close,
                        major=True,
                    )
                )
                broken_major_low_ts.add(key)

        if trend == "UP" and last_minor_low is not None and close < float(last_minor_low.price):
            key = int(last_minor_low.timestamp)
            if key not in broken_minor_low_ts:
                events.append(
                    StructureEvent(
                        index=i,
                        timestamp=int(c.timestamp),
                        event_type="INTERNAL_BREAK",
                        direction="DOWN",
                        level_price=float(last_minor_low.price),
                        close_price=close,
                        major=False,
                    )
                )
                broken_minor_low_ts.add(key)

        if trend == "DOWN" and last_minor_high is not None and close > float(last_minor_high.price):
            key = int(last_minor_high.timestamp)
            if key not in broken_minor_high_ts:
                events.append(
                    StructureEvent(
                        index=i,
                        timestamp=int(c.timestamp),
                        event_type="INTERNAL_BREAK",
                        direction="UP",
                        level_price=float(last_minor_high.price),
                        close_price=close,
                        major=False,
                    )
                )
                broken_minor_high_ts.add(key)

    return events


def last_major_bounds(major_swings: Sequence[PivotPoint]) -> Tuple[float | None, float | None]:
    highs = [p for p in major_swings if p.kind == "HIGH"]
    lows = [p for p in major_swings if p.kind == "LOW"]
    high = float(highs[-1].price) if highs else None
    low = float(lows[-1].price) if lows else None
    return low, high
