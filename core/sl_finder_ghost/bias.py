"""Bias derivation (BOS/CHoCH close-only) for Ghost SL Finder."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from .models import Candle, StructureEvent
from .pivots import detect_pivots_n1


@dataclass(slots=True)
class BiasResult:
    bias: str  # Bullish | Bearish | Neutral
    reason: str
    events: List[StructureEvent]


def _last_pivot_before(idx: int, pivots):
    prev = [p for p in pivots if int(p.index) < int(idx)]
    if not prev:
        return None
    return sorted(prev, key=lambda p: int(p.index))[-1]


def detect_structure_events(candles: Sequence[Candle]) -> List[StructureEvent]:
    highs, lows = detect_pivots_n1(candles)
    events: List[StructureEvent] = []
    trend: Optional[str] = None  # UP | DOWN
    for i in range(len(candles)):
        c = candles[i]
        close = float(c.close)
        last_h = _last_pivot_before(i, highs)
        last_l = _last_pivot_before(i, lows)
        if last_h is not None and close > float(last_h.price):
            evt_type = "BOS" if trend in (None, "UP") else "CHoCH"
            events.append(
                StructureEvent(
                    index=i,
                    timestamp=int(c.timestamp),
                    event_type=evt_type,
                    direction="UP",
                    level_price=float(last_h.price),
                    close_price=close,
                )
            )
            trend = "UP"
            continue
        if last_l is not None and close < float(last_l.price):
            evt_type = "BOS" if trend in (None, "DOWN") else "CHoCH"
            events.append(
                StructureEvent(
                    index=i,
                    timestamp=int(c.timestamp),
                    event_type=evt_type,
                    direction="DOWN",
                    level_price=float(last_l.price),
                    close_price=close,
                )
            )
            trend = "DOWN"
            continue
    return events


def derive_bias(candles: Sequence[Candle]) -> BiasResult:
    if len(candles) < 3:
        return BiasResult(bias="Neutral", reason="INSUFFICIENT_CANDLES", events=[])

    highs, lows = detect_pivots_n1(candles)
    events = detect_structure_events(candles)
    if events:
        last = events[-1]
        return BiasResult(
            bias="Bullish" if str(last.direction) == "UP" else "Bearish",
            reason=f"{last.event_type}_{last.direction}",
            events=events,
        )

    last_close = float(candles[-1].close)
    last_h = highs[-1] if highs else None
    last_l = lows[-1] if lows else None
    if last_h is not None and last_l is not None and float(last_l.price) <= last_close <= float(last_h.price):
        return BiasResult(bias="Neutral", reason="RANGE_TRAPPED", events=[])
    return BiasResult(bias="Neutral", reason="NO_BOS_CHOCH", events=[])


def coherence_pass(h4_bias: str, h1_bias: str, m15_bias: str) -> Tuple[bool, str]:
    h4 = str(h4_bias)
    h1 = str(h1_bias)
    m15 = str(m15_bias)
    if h4 == "Neutral":
        return False, "H4_NEUTRAL"
    if h4 == "Bullish":
        if h1 == "Bullish" and m15 == "Bullish":
            return True, "ALIGNED_BULLISH"
        return False, "BULLISH_MASTER_CONFLICT"
    if h4 == "Bearish":
        if h1 == "Bearish" and m15 == "Bearish":
            return True, "ALIGNED_BEARISH"
        return False, "BEARISH_MASTER_CONFLICT"
    return False, "UNSUPPORTED_BIAS_STATE"
