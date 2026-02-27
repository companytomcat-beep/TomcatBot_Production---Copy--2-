"""MTF trend labels and combined bias logic for ITEE."""

from __future__ import annotations

from dataclasses import dataclass

from .models import MTFBiasResult


def label_from_mse_mid(*, mse_score: float, slope_norm: float) -> str:
    mse = float(mse_score)
    s = float(slope_norm)
    if mse >= 70.0 or abs(s) <= 0.1:
        return "RANGE"
    if s > 0.1:
        return "UP"
    if s < -0.1:
        return "DOWN"
    return "RANGE"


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
    combined = calculate_mtf_bias(d1_label, h4_label)
    h1 = str(h1_label or "RANGE").upper()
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
        entry_ready = False
        reason = "D1_RANGE"
    else:
        entry_ready = False
        reason = "MTF_CONFLICT"

    return MTFBiasResult(
        D1=str(d1_label or "RANGE").upper(),
        H4=str(h4_label or "RANGE").upper(),
        H1=h1,
        combined_bias=combined,
        entry_ready=bool(entry_ready),
        entry_reason=reason,
    )
