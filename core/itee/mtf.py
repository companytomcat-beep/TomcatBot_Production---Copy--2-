"""MTF trend labels and combined bias logic for ITEE."""

from __future__ import annotations

from typing import Any

from .models import MTFBiasResult


LABEL_SLOPE_THRESHOLD = 0.05
INTERNAL_BREAK_SLOPE_THRESHOLD = 0.045


def _label_to_side(label: str) -> str:
    text = str(label or "RANGE").upper()
    if text == "UP":
        return "BUY"
    if text == "DOWN":
        return "SELL"
    return "NONE"


def _event_direction_to_side(direction: str) -> str:
    text = str(direction or "").upper()
    if text in {"UP", "BULL"}:
        return "BUY"
    if text in {"DOWN", "BEAR"}:
        return "SELL"
    return "NONE"


def _recent_structure_side(tf_result: Any, *, max_events: int = 6, min_score_gap: float = 0.6) -> tuple[str, str]:
    events = list(getattr(tf_result, "structure_events", []) or [])
    if not events:
        return "NONE", "NO_STRUCTURE_EVENTS"
    recent = list(events[-int(max_events) :])
    bull_score = 0.0
    bear_score = 0.0
    for idx, ev in enumerate(reversed(recent)):
        direction = _event_direction_to_side(
            getattr(ev, "direction", getattr(ev, "event_direction", "NONE"))
        )
        if direction == "NONE":
            continue
        event_type = str(
            getattr(ev, "event_type", getattr(ev, "type", "UNKNOWN")) or "UNKNOWN"
        ).upper()
        base = 1.0
        if "CHOCH" in event_type:
            base = 1.2
        elif "INTERNAL_BREAK" in event_type:
            base = 0.85
        if bool(getattr(ev, "major", True)) or bool(getattr(ev, "institutional_confirmed", False)):
            base += 0.15
        recency_weight = max(0.35, 1.0 - float(idx) * 0.12)
        weight = float(base) * float(recency_weight)
        if direction == "BUY":
            bull_score += weight
        elif direction == "SELL":
            bear_score += weight
    score_gap = abs(float(bull_score) - float(bear_score))
    if bull_score <= 0.0 and bear_score <= 0.0:
        return "NONE", "NO_DIRECTIONAL_STRUCTURE"
    if score_gap < float(min_score_gap):
        return "NONE", "STRUCTURE_MIXED"
    if bull_score > bear_score:
        return "BUY", "RECENT_STRUCTURE_UP"
    return "SELL", "RECENT_STRUCTURE_DOWN"


def label_from_mse_mid(*, mse_score: float, slope_norm: float) -> str:
    mse = float(mse_score)
    s = float(slope_norm)
    threshold = LABEL_SLOPE_THRESHOLD
    if mse >= 70.0:
        threshold = INTERNAL_BREAK_SLOPE_THRESHOLD
    if mse >= 100.0 or abs(s) <= threshold:
        return "RANGE"
    if s > LABEL_SLOPE_THRESHOLD:
        return "UP"
    if s < -LABEL_SLOPE_THRESHOLD:
        return "DOWN"
    return "RANGE"


def resolve_direction_side(
    d1_label: str,
    h4_label: str,
    h1_label: str,
    *,
    combined_bias: str = "",
) -> tuple[str, str]:
    d1 = str(d1_label or "RANGE").upper()
    h4 = str(h4_label or "RANGE").upper()
    h1 = str(h1_label or "RANGE").upper()
    combined_key = str(combined_bias or "").strip().upper()

    if combined_key == "BULLISH_PULLBACK":
        return "BUY", "PULLBACK_TREND_DIRECTION_BUY"
    if combined_key == "BEARISH_PULLBACK":
        return "SELL", "PULLBACK_TREND_DIRECTION_SELL"

    if combined_key == "BULLISH_TREND":
        return "BUY", "D1_H4_TREND_ALIGNED_BUY"
    if combined_key == "BEARISH_TREND":
        return "SELL", "D1_H4_TREND_ALIGNED_SELL"

    if combined_key in {"RANGE_BULLISH_PROBE", "BULLISH_TREND_PROBE"}:
        return "BUY", f"PROBE_{combined_key}"
    if combined_key in {"RANGE_BEARISH_PROBE", "BEARISH_TREND_PROBE"}:
        return "SELL", f"PROBE_{combined_key}"

    if combined_key in {"CHOPPY_WAIT", "CONFLICT"} and d1 == "RANGE":
        if h4 == "UP" and h1 == "UP":
            return "BUY", "RANGE_PROBE_ALIGNED_BUY"
        if h4 == "DOWN" and h1 == "DOWN":
            return "SELL", "RANGE_PROBE_ALIGNED_SELL"
        return "NONE", "RANGE_WAIT_NO_ALIGNMENT"

    if h4 in {"UP", "DOWN"}:
        side = _label_to_side(h4)
        if d1 in {"RANGE", h4}:
            return side, f"H4_PRIMARY_{h4}"
        if h1 == h4:
            return side, f"H4_H1_ALIGNED_{h4}"

    if h1 in {"UP", "DOWN"} and h4 == "RANGE":
        return _label_to_side(h1), f"H1_PRIMARY_H4_RANGE_{h1}"

    return "NONE", "NO_DIRECTION"


def resolve_direction_side_from_tf_results(d1_result: Any, h4_result: Any, h1_result: Any) -> tuple[str, str]:
    d1_side = _label_to_side(getattr(d1_result, "label", "RANGE"))
    h4_label = str(getattr(h4_result, "label", "RANGE") or "RANGE").upper()
    h1_label = str(getattr(h1_result, "label", "RANGE") or "RANGE").upper()
    h1_side, h1_reason = _recent_structure_side(h1_result)
    h4_side, h4_reason = _recent_structure_side(h4_result)

    if h1_side in {"BUY", "SELL"}:
        if h4_side == h1_side:
            return h1_side, f"H1_STRUCT_H4_STRUCT_ALIGNED_{h1_side}"
        if h4_label == "RANGE":
            return h1_side, f"H1_STRUCT_H4_RANGE_{h1_side}"
        if d1_side == h1_side:
            return h1_side, f"H1_STRUCT_D1_ALIGNED_{h1_side}"
        if h4_side == "NONE":
            return h1_side, f"H1_STRUCT_PRIMARY_{h1_side}"

    if h4_side in {"BUY", "SELL"}:
        if d1_side in {"NONE", h4_side}:
            return h4_side, f"H4_STRUCT_PRIMARY_{h4_side}"
        if h1_label == "RANGE":
            return h4_side, f"H4_STRUCT_H1_RANGE_{h4_side}"

    if h1_reason == "STRUCTURE_MIXED" and h4_side in {"BUY", "SELL"}:
        return h4_side, f"H4_STRUCT_MIXED_H1_{h4_side}"
    if h4_reason == "STRUCTURE_MIXED" and h1_side in {"BUY", "SELL"}:
        return h1_side, f"H1_STRUCT_MIXED_H4_{h1_side}"
    return "NONE", "NO_STRUCTURE_DIRECTION"


def calculate_mtf_bias(d1_trend: str, h4_trend: str) -> str:
    d1 = str(d1_trend or "RANGE").upper()
    h4 = str(h4_trend or "RANGE").upper()
    if d1 == "UP" and h4 == "UP":
        return "Bullish_Trend"
    if d1 == "UP" and h4 == "DOWN":
        return "Bullish_Pullback"
    if d1 == "DOWN" and h4 == "DOWN":
        return "Bearish_Trend"
    if d1 == "DOWN" and h4 == "UP":
        return "Bearish_Pullback"
    if d1 == "RANGE":
        return "Choppy_Wait"
    return "Conflict"


def build_mtf_bias(d1_label: str, h4_label: str, h1_label: str) -> MTFBiasResult:
    d1 = str(d1_label or "RANGE").upper()
    combined = calculate_mtf_bias(d1_label, h4_label)
    h1 = str(h1_label or "RANGE").upper()
    h4 = str(h4_label or "RANGE").upper()
    entry_ready = False
    reason = "WAIT"

    if combined in ("Bullish_Trend", "Bearish_Trend"):
        entry_ready = True
        reason = "TREND_ALIGNED"
    elif combined == "Bullish_Pullback":
        # In a pullback regime, H4 owns the active flow and H1 should confirm that
        # same flow rather than reverting immediately back to the D1 side.
        entry_ready = h1 == "DOWN"
        reason = "H1_FLIP_CONFIRMED" if entry_ready else "WAIT_H1_BEARISH_FLIP"
    elif combined == "Bearish_Pullback":
        entry_ready = h1 == "UP"
        reason = "H1_FLIP_CONFIRMED" if entry_ready else "WAIT_H1_BULLISH_FLIP"
    elif combined == "Choppy_Wait":
        if h4 == "UP" and h1 == "UP":
            combined = "Range_Bullish_Probe"
            entry_ready = True
            reason = "D1_RANGE_H4_H1_BULLISH"
        elif h4 == "DOWN" and h1 == "DOWN":
            combined = "Range_Bearish_Probe"
            entry_ready = True
            reason = "D1_RANGE_H4_H1_BEARISH"
        else:
            entry_ready = False
            reason = "D1_RANGE"
    else:
        if d1 == "UP" and h4 == "RANGE" and h1 == "UP":
            combined = "Bullish_Trend_Probe"
            entry_ready = True
            reason = "D1_H1_BULLISH_H4_RANGE"
        elif d1 == "DOWN" and h4 == "RANGE" and h1 == "DOWN":
            combined = "Bearish_Trend_Probe"
            entry_ready = True
            reason = "D1_H1_BEARISH_H4_RANGE"
        elif d1 in ("UP", "DOWN") and h4 == "RANGE":
            entry_ready = False
            reason = "WAIT_H4_RANGE"
        else:
            entry_ready = False
            reason = "MTF_CONFLICT"

    direction_side, direction_reason = resolve_direction_side(d1, h4, h1, combined_bias=combined)

    return MTFBiasResult(
        D1=d1,
        H4=str(h4_label or "RANGE").upper(),
        H1=h1,
        combined_bias=combined,
        entry_ready=bool(entry_ready),
        entry_reason=reason,
        direction_side=str(direction_side),
        direction_reason=str(direction_reason),
    )
