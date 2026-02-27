"""MID: Momentum Integrity Detector."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import pandas as pd


@dataclass(slots=True)
class MIDResult:
    score: float
    slope: float
    slope_norm: float
    status: str


def linear_regression_slope(values: Sequence[float]) -> float:
    vals = [float(v) for v in values]
    n = len(vals)
    if n <= 1:
        return 0.0
    x = list(range(n))
    x_mean = sum(x) / float(n)
    y_mean = sum(vals) / float(n)
    num = sum((xi - x_mean) * (yi - y_mean) for xi, yi in zip(x, vals))
    den = sum((xi - x_mean) ** 2 for xi in x)
    if den == 0:
        return 0.0
    return float(num / den)


def _interpolate(v: float, left_x: float, right_x: float, left_y: float, right_y: float) -> float:
    if right_x == left_x:
        return float(left_y)
    t = (v - left_x) / (right_x - left_x)
    return float(left_y + t * (right_y - left_y))


def _mid_score_from_aligned_slope(aligned: float) -> float:
    # Strong trend: aligned slope > 0.5 -> MID [0..20]
    if aligned > 0.5:
        # map 0.5 -> 20, 1.0 -> 0 (cap outside range)
        clamped = min(max(aligned, 0.5), 1.0)
        return max(0.0, min(20.0, _interpolate(clamped, 0.5, 1.0, 20.0, 0.0)))
    # Weakening: 0.1..0.5 -> MID [20..60]
    if 0.1 <= aligned <= 0.5:
        return max(20.0, min(60.0, _interpolate(aligned, 0.1, 0.5, 60.0, 20.0)))
    # Exhaustion: <0.1 -> MID [60..100]
    clamped = max(min(aligned, 0.1), -0.5)
    return max(60.0, min(100.0, _interpolate(clamped, 0.1, -0.5, 60.0, 100.0)))


def compute_mid(
    ema20_series: Sequence[float] | pd.Series,
    atr14_last: float,
    *,
    trend_context: str = "UP",
) -> MIDResult:
    ema_vals = list(pd.Series(ema20_series, dtype="float64").dropna())
    if len(ema_vals) < 10:
        return MIDResult(score=50.0, slope=0.0, slope_norm=0.0, status="INSUFFICIENT_DATA")

    slope = linear_regression_slope(ema_vals[-10:])
    atr = float(atr14_last or 0.0)
    slope_norm = 0.0 if atr <= 0 else float(slope / atr)

    t = str(trend_context or "UP").upper()
    if t.startswith("DOWN"):
        aligned = -slope_norm
    elif t.startswith("UP"):
        aligned = slope_norm
    else:
        aligned = abs(slope_norm)

    score = _mid_score_from_aligned_slope(aligned)
    if score <= 20:
        status = "STRONG"
    elif score <= 60:
        status = "WEAKENING"
    else:
        status = "EXHAUSTION"
    return MIDResult(score=float(score), slope=float(slope), slope_norm=float(slope_norm), status=status)
