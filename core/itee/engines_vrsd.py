"""VRSD: Volatility Range / Compression detector."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class VRSDResult:
    score: float
    r_vol: float
    status: str


def compute_vrsd(*, atr14_last: float, sma_atr50_last: float) -> VRSDResult:
    base = float(sma_atr50_last or 0.0)
    if base <= 0:
        return VRSDResult(score=0.0, r_vol=0.0, status="NO_BASELINE")
    r_vol = float(atr14_last) / base
    if r_vol <= 0.5:
        score = 100.0
    elif r_vol < 1.5:
        score = 100.0 * (1.5 - r_vol)
    else:
        score = 0.0

    if r_vol >= 1.0:
        status = "NORMAL_EXPANSION"
    elif r_vol >= 0.7:
        status = "COMPRESSION"
    else:
        status = "EXTREME_COMPRESSION"
    return VRSDResult(score=float(max(0.0, min(100.0, score))), r_vol=float(r_vol), status=status)
