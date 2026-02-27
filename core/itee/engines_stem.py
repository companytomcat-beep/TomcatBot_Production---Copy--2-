"""STEM: Statistical Trend Extension Model."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class STEMResult:
    score: float
    extension: float
    status: str


def compute_stem(*, close_last: float, sma_close50_last: float, atr14_last: float) -> STEMResult:
    atr = float(atr14_last or 0.0)
    if atr <= 0:
        return STEMResult(score=0.0, extension=0.0, status="NO_ATR")
    extension = abs(float(close_last) - float(sma_close50_last)) / atr
    if extension >= 3.0:
        score = 100.0
    elif extension <= 1.0:
        score = 0.0
    else:
        score = ((extension - 1.0) / 2.0) * 100.0

    if score >= 80:
        status = "EXTENDED"
    elif score >= 40:
        status = "ELEVATED"
    else:
        status = "NORMAL"
    return STEMResult(score=float(score), extension=float(extension), status=status)
