"""VEFF: Volume Efficiency Engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import pandas as pd

from .models import PivotPoint


@dataclass(slots=True)
class VEFFResult:
    score: float
    divergence: float
    status: str
    peak1_index: int | None = None
    peak2_index: int | None = None
    z1: float | None = None
    z2: float | None = None


def _find_last_divergence_pair(
    swings: Sequence[PivotPoint],
    *,
    trend_context: str,
) -> tuple[PivotPoint | None, PivotPoint | None]:
    t = str(trend_context or "UP").upper()
    if t.startswith("DOWN"):
        points = [s for s in swings if s.kind == "LOW"]
        comp = lambda b, a: float(b.price) < float(a.price)
    else:
        points = [s for s in swings if s.kind == "HIGH"]
        comp = lambda b, a: float(b.price) > float(a.price)
    if len(points) < 2:
        return (None, None)
    for i in range(len(points) - 1, 0, -1):
        p1 = points[i - 1]
        p2 = points[i]
        if comp(p2, p1):
            return (p1, p2)
    return (None, None)


def compute_veff(
    z_vol_series: Sequence[float] | pd.Series,
    major_swings: Sequence[PivotPoint],
    *,
    trend_context: str = "UP",
) -> VEFFResult:
    z = pd.Series(z_vol_series, dtype="float64")
    p1, p2 = _find_last_divergence_pair(major_swings, trend_context=trend_context)
    if p1 is None or p2 is None:
        return VEFFResult(score=0.0, divergence=0.0, status="NO_DIVERGENCE")

    if p1.index >= len(z) or p2.index >= len(z):
        return VEFFResult(score=0.0, divergence=0.0, status="INDEX_OUT_OF_RANGE")

    z1 = float(z.iloc[p1.index])
    z2 = float(z.iloc[p2.index])
    diff = z1 - z2
    if diff <= 0:
        score = 0.0
    elif diff >= 1.0:
        score = 100.0
    else:
        score = float(diff * 100.0)

    status = "NO_DIVERGENCE"
    if score >= 100.0:
        status = "FULL_DIVERGENCE"
    elif score > 0:
        status = "PARTIAL_DIVERGENCE"

    return VEFFResult(
        score=float(max(0.0, min(100.0, score))),
        divergence=float(diff),
        status=status,
        peak1_index=int(p1.index),
        peak2_index=int(p2.index),
        z1=z1,
        z2=z2,
    )
