"""Swing and structure helpers for AVANDRA v9.1."""

from __future__ import annotations

from typing import Dict, List, Sequence

from .models import Candle


def detect_swings_n5(candles: Sequence[Candle]) -> List[Dict[str, float]]:
    """Fractal N=5 pivot detection (2 candles before and 2 after)."""
    if len(candles) < 5:
        return []
    highs = [float(c.high) for c in candles]
    lows = [float(c.low) for c in candles]
    out: List[Dict[str, float]] = []
    for i in range(2, len(candles) - 2):
        h = highs[i]
        l = lows[i]
        if all(h > x for x in highs[i - 2 : i]) and all(h > x for x in highs[i + 1 : i + 3]):
            out.append({"index": i, "timestamp": int(candles[i].timestamp), "kind": "HIGH", "price": float(h)})
        if all(l < x for x in lows[i - 2 : i]) and all(l < x for x in lows[i + 1 : i + 3]):
            out.append({"index": i, "timestamp": int(candles[i].timestamp), "kind": "LOW", "price": float(l)})
    out.sort(key=lambda r: (int(r["index"]), 0 if r["kind"] == "LOW" else 1))
    return out


def _latest_two(swings: Sequence[Dict[str, float]], kind: str):
    vals = [s for s in swings if str(s.get("kind")) == kind]
    if len(vals) < 2:
        return None, None
    return vals[-2], vals[-1]


def infer_trend_label(swings: Sequence[Dict[str, float]]) -> str:
    """BULLISH | BEARISH | NEUTRAL inferred from latest HH/HL or LH/LL."""
    h1, h2 = _latest_two(swings, "HIGH")
    l1, l2 = _latest_two(swings, "LOW")
    if h1 is None or h2 is None or l1 is None or l2 is None:
        return "NEUTRAL"
    hh = float(h2["price"]) > float(h1["price"])
    hl = float(l2["price"]) > float(l1["price"])
    lh = float(h2["price"]) < float(h1["price"])
    ll = float(l2["price"]) < float(l1["price"])
    if hh and hl:
        return "BULLISH"
    if lh and ll:
        return "BEARISH"
    return "NEUTRAL"


def classify_h4_zone(candles: Sequence[Candle]) -> Dict[str, float | str | None]:
    swings = detect_swings_n5(candles)
    highs = [s for s in swings if s["kind"] == "HIGH"]
    lows = [s for s in swings if s["kind"] == "LOW"]

    range_high = float(highs[-1]["price"]) if highs else max((float(c.high) for c in candles), default=0.0)
    range_low = float(lows[-1]["price"]) if lows else min((float(c.low) for c in candles), default=0.0)
    midpoint = (range_high + range_low) * 0.5
    rng = max(0.0, range_high - range_low)
    close_last = float(candles[-1].close) if candles else midpoint

    upper = midpoint + (0.05 * rng)
    lower = midpoint - (0.05 * rng)
    if close_last > upper:
        zone = "PREMIUM"
        bias = "BEARISH"
    elif close_last < lower:
        zone = "DISCOUNT"
        bias = "BULLISH"
    else:
        zone = "EQUILIBRIUM"
        bias = "NEUTRAL"

    return {
        "zone": zone,
        "bias": bias,
        "range_high": float(range_high),
        "range_low": float(range_low),
        "midpoint": float(midpoint),
        "range": float(rng),
        "trend_label": infer_trend_label(swings),
    }

