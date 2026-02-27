"""Anchor catalog (OB/FVG/Swing) and grading for Ghost SL Finder."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from .bias import detect_structure_events
from .indicators import atr14_series, sma_volume20_series
from .models import AnchorCandidate, Candle
from .pivots import detect_pivots_n1


_GRADE_PRIORITY = {"A": 0, "B": 1, "C": 2}


def _is_bullish(c: Candle) -> bool:
    return float(c.close) > float(c.open)


def _is_bearish(c: Candle) -> bool:
    return float(c.close) < float(c.open)


def _volume_spike(candles: Sequence[Candle], idx: int, vol_sma20: Sequence[Optional[float]]) -> bool:
    if idx < 0 or idx >= len(candles):
        return False
    sma_val = vol_sma20[idx] if idx < len(vol_sma20) else None
    if sma_val is None or float(sma_val) <= 0:
        return False
    return float(candles[idx].volume) > (1.25 * float(sma_val))


def detect_fvg_candidates(candles: Sequence[Candle], vol_sma20: Sequence[Optional[float]]) -> List[AnchorCandidate]:
    out: List[AnchorCandidate] = []
    if len(candles) < 3:
        return out

    for n in range(0, len(candles) - 2):
        c0 = candles[n]
        c2 = candles[n + 2]
        # Bullish FVG
        bull_gap = float(c2.low) - float(c0.high)
        if bull_gap > 0:
            idx = n + 2
            spike = _volume_spike(candles, idx, vol_sma20)
            out.append(
                AnchorCandidate(
                    anchor_type="FVG",
                    grade="A" if spike else "B",
                    direction="BUY",
                    zone_top=float(c2.low),
                    zone_bottom=float(c0.high),
                    index=idx,
                    timestamp=int(candles[idx].timestamp),
                    volume_spike=spike,
                    metadata={"gap_size": float(bull_gap)},
                )
            )

        # Bearish FVG (symmetrical)
        bear_gap = float(c0.low) - float(c2.high)
        if bear_gap > 0:
            idx = n + 2
            spike = _volume_spike(candles, idx, vol_sma20)
            out.append(
                AnchorCandidate(
                    anchor_type="FVG",
                    grade="A" if spike else "B",
                    direction="SELL",
                    zone_top=float(c0.low),
                    zone_bottom=float(c2.high),
                    index=idx,
                    timestamp=int(candles[idx].timestamp),
                    volume_spike=spike,
                    metadata={"gap_size": float(bear_gap)},
                )
            )
    return out


def detect_ob_candidates(
    candles: Sequence[Candle],
    atr14: Sequence[Optional[float]],
    vol_sma20: Sequence[Optional[float]],
) -> List[AnchorCandidate]:
    out: List[AnchorCandidate] = []
    if len(candles) < 6:
        return out
    events = detect_structure_events(candles)
    if not events:
        return out

    latest_valid_atr = next((float(v) for v in reversed(atr14) if v is not None and float(v) > 0), None)
    for ev in events:
        if str(ev.event_type) != "BOS":
            continue
        direction = "BUY" if str(ev.direction) == "UP" else "SELL"
        start = max(0, int(ev.index) - 12)
        found = None
        for j in range(int(ev.index) - 1, start - 1, -1):
            cj = candles[j]
            if direction == "BUY" and not _is_bearish(cj):
                continue
            if direction == "SELL" and not _is_bullish(cj):
                continue
            end3 = min(len(candles), j + 4)
            if end3 - (j + 1) < 3:
                continue
            body_sum = sum(abs(float(candles[k].close) - float(candles[k].open)) for k in range(j + 1, j + 4))
            atr_ref = atr14[j] if j < len(atr14) and atr14[j] is not None else latest_valid_atr
            if atr_ref is None or float(atr_ref) <= 0:
                continue
            if float(body_sum) <= (1.8 * float(atr_ref)):
                continue
            spike = _volume_spike(candles, j, vol_sma20)
            found = AnchorCandidate(
                anchor_type="OB",
                grade="A" if spike else "B",
                direction=direction,
                zone_top=float(cj.high),
                zone_bottom=float(cj.low),
                index=j,
                timestamp=int(cj.timestamp),
                volume_spike=spike,
                metadata={
                    "body_sum_3": float(body_sum),
                    "atr_ref": float(atr_ref),
                    "bos_index": int(ev.index),
                },
            )
            break
        if found is not None:
            out.append(found)

    # De-duplicate by direction+index+type.
    dedup: Dict[str, AnchorCandidate] = {}
    for a in out:
        key = f"{a.anchor_type}:{a.direction}:{a.index}"
        if key not in dedup:
            dedup[key] = a
    return list(dedup.values())


def detect_swing_grade_c(candles: Sequence[Candle]) -> List[AnchorCandidate]:
    highs, lows = detect_pivots_n1(candles)
    out: List[AnchorCandidate] = []
    for p in highs:
        out.append(
            AnchorCandidate(
                anchor_type="SWING",
                grade="C",
                direction="SELL",
                zone_top=float(p.price),
                zone_bottom=float(p.price),
                index=int(p.index),
                timestamp=int(p.timestamp),
                volume_spike=False,
                metadata={"kind": "HIGH"},
            )
        )
    for p in lows:
        out.append(
            AnchorCandidate(
                anchor_type="SWING",
                grade="C",
                direction="BUY",
                zone_top=float(p.price),
                zone_bottom=float(p.price),
                index=int(p.index),
                timestamp=int(p.timestamp),
                volume_spike=False,
                metadata={"kind": "LOW"},
            )
        )
    return out


def catalog_anchors(candles: Sequence[Candle]) -> Dict[str, object]:
    atr = atr14_series(candles)
    vol = sma_volume20_series(candles)
    fvg = detect_fvg_candidates(candles, vol)
    ob = detect_ob_candidates(candles, atr, vol)
    swing = detect_swing_grade_c(candles)
    anchors = sorted(
        [*ob, *fvg, *swing],
        key=lambda a: (_GRADE_PRIORITY.get(a.grade, 99), -int(a.index), abs(float(a.zone_top - a.zone_bottom))),
    )
    return {
        "anchors": anchors,
        "atr14": atr,
        "vol_sma20": vol,
    }


def select_primary_anchor(
    anchors: Sequence[AnchorCandidate],
    *,
    bias: str,
    entry: float,
) -> Optional[AnchorCandidate]:
    if not anchors:
        return None
    want_side = "BUY" if str(bias) == "Bullish" else "SELL"

    filtered: List[AnchorCandidate] = []
    for a in anchors:
        if str(a.direction) != want_side:
            continue
        if want_side == "BUY":
            # Support-side anchors must sit below/at entry.
            if float(a.zone_top) <= float(entry):
                filtered.append(a)
        else:
            # Resistance-side anchors must sit above/at entry.
            if float(a.zone_bottom) >= float(entry):
                filtered.append(a)
    if not filtered:
        return None

    def _dist(a: AnchorCandidate) -> float:
        if want_side == "BUY":
            return abs(float(entry) - float(a.zone_top))
        return abs(float(a.zone_bottom) - float(entry))

    return sorted(
        filtered,
        key=lambda a: (
            _GRADE_PRIORITY.get(a.grade, 99),
            _dist(a),
            -int(a.index),
        ),
    )[0]
