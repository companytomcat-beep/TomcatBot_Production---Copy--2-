"""MTF trend labels and combined bias logic for ITEE."""

from __future__ import annotations

from dataclasses import dataclass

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


def resolve_direction_side(d1_label: str, h4_label: str, h1_label: str) -> tuple[str, str]:
    d1 = str(d1_label or "RANGE").upper()
    h4 = str(h4_label or "RANGE").upper()
    h1 = str(h1_label or "RANGE").upper()

    if h1 in {"UP", "DOWN"}:
        side = _label_to_side(h1)
        if h4 == h1:
            return side, f"H1_H4_ALIGNED_{h1}"
        if h4 == "RANGE":
            return side, f"H1_PRIMARY_H4_RANGE_{h1}"
        if d1 == h1:
            return side, f"H1_PRIMARY_D1_ALIGNED_{h1}"
        return side, f"H1_COUNTER_HIGHER_TF_{h1}"

    if h4 in {"UP", "DOWN"}:
        side = _label_to_side(h4)
        if d1 == h4:
            return side, f"H4_PRIMARY_D1_ALIGNED_{h4}"
        if d1 == "RANGE":
            return side, f"H4_PRIMARY_D1_RANGE_{h4}"
        return side, f"H4_COUNTER_D1_{h4}"

    return "NONE", "NO_DIRECTION"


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
        entry_ready = h1 == "UP"
        reason = "H1_FLIP_CONFIRMED" if entry_ready else "WAIT_H1_BULLISH_FLIP"
    elif combined == "Bearish_Pullback":
        entry_ready = h1 == "DOWN"
        reason = "H1_FLIP_CONFIRMED" if entry_ready else "WAIT_H1_BEARISH_FLIP"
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

    direction_side, direction_reason = resolve_direction_side(d1, h4, h1)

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
