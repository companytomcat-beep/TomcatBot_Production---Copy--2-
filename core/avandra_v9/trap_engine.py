"""Sweep/displacement/delta-flip engine for AVANDRA v9.1."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence

import pandas as pd

from .models import Candle


@dataclass(slots=True)
class SweepResult:
    valid: bool
    side: str  # BUY | SELL | NONE
    sweep_index: Optional[int]
    liquidity_swept: Optional[float]
    sweep_high: Optional[float]
    sweep_low: Optional[float]
    reference_high: Optional[float]
    reference_low: Optional[float]
    epsilon: float
    eqh_bonus_applied: bool
    component_points: float
    reason: str = "NONE"


@dataclass(slots=True)
class DisplacementResult:
    valid: bool
    trigger_index: Optional[int]
    body_ratio: float
    body_size: float
    vol_mult: float
    reason: str = "NONE"


def _detect_equal_levels(candles: Sequence[Candle], *, atr14: float, kind: str) -> bool:
    if len(candles) < 4 or atr14 <= 0:
        return False
    tol = 0.05 * float(atr14)
    prices = [float(c.high) for c in candles] if kind == "HIGH" else [float(c.low) for c in candles]
    lookback = prices[-30:] if len(prices) > 30 else prices
    for i in range(len(lookback)):
        for j in range(i + 1, len(lookback)):
            if abs(float(lookback[i]) - float(lookback[j])) <= tol:
                return True
    return False


def detect_sweep(
    candles: Sequence[Candle],
    *,
    ref_high: float,
    ref_low: float,
    atr14: float,
) -> SweepResult:
    candidates = detect_sweep_candidates(candles, ref_high=ref_high, ref_low=ref_low, atr14=atr14)
    if candidates:
        return candidates[0]
    eps = max(0.0, 0.1 * float(atr14))
    return SweepResult(
        valid=False,
        side="NONE",
        sweep_index=None,
        liquidity_swept=None,
        sweep_high=None,
        sweep_low=None,
        reference_high=float(ref_high),
        reference_low=float(ref_low),
        epsilon=float(eps),
        eqh_bonus_applied=False,
        component_points=0.0,
        reason="NO_SWEEP",
    )


def detect_sweep_candidates(
    candles: Sequence[Candle],
    *,
    ref_high: float,
    ref_low: float,
    atr14: float,
) -> List[SweepResult]:
    eps = max(0.0, 0.1 * float(atr14))
    if not candles or atr14 <= 0:
        return []

    eqh = _detect_equal_levels(candles, atr14=atr14, kind="HIGH")
    eql = _detect_equal_levels(candles, atr14=atr14, kind="LOW")
    out: List[SweepResult] = []

    for i in range(len(candles) - 1, -1, -1):
        c = candles[i]
        c_high = float(c.high)
        c_low = float(c.low)
        c_close = float(c.close)
        if (c_high > float(ref_high) + eps) and (c_close < float(ref_high)):
            bonus = bool(eqh)
            points = 20.0 * (1.2 if bonus else 1.0)
            out.append(
                SweepResult(
                    valid=True,
                    side="SELL",
                    sweep_index=i,
                    liquidity_swept=float(c_high),
                    sweep_high=float(c_high),
                    sweep_low=float(c_low),
                    reference_high=float(ref_high),
                    reference_low=float(ref_low),
                    epsilon=float(eps),
                    eqh_bonus_applied=bonus,
                    component_points=float(points),
                    reason="SWEEP_ABOVE_RECLAIM_FAIL",
                )
            )
        if (c_low < float(ref_low) - eps) and (c_close > float(ref_low)):
            bonus = bool(eql)
            points = 20.0 * (1.2 if bonus else 1.0)
            out.append(
                SweepResult(
                    valid=True,
                    side="BUY",
                    sweep_index=i,
                    liquidity_swept=float(c_low),
                    sweep_high=float(c_high),
                    sweep_low=float(c_low),
                    reference_high=float(ref_high),
                    reference_low=float(ref_low),
                    epsilon=float(eps),
                    eqh_bonus_applied=bonus,
                    component_points=float(points),
                    reason="SWEEP_BELOW_RECLAIM_WIN",
                )
            )
    return out


def detect_displacement(
    frame: pd.DataFrame,
    *,
    start_index: int,
    atr14: float,
    expected_side: str = "NONE",
    min_body_ratio: float = 0.60,
    min_body_atr_mult: float = 1.2,
    min_vol_mult: float = 1.4,
) -> DisplacementResult:
    if frame is None or frame.empty:
        return DisplacementResult(False, None, 0.0, 0.0, 0.0, reason="EMPTY_FRAME")
    if atr14 <= 0:
        return DisplacementResult(False, None, 0.0, 0.0, 0.0, reason="ATR_ZERO")
    start = max(0, int(start_index or 0))
    side = str(expected_side or "NONE").upper()
    for i in range(start, len(frame)):
        row = frame.iloc[i]
        high = float(row.get("high", 0.0))
        low = float(row.get("low", 0.0))
        open_ = float(row.get("open", 0.0))
        close = float(row.get("close", 0.0))
        vol_mult = float(row.get("vol_mult", 0.0) or 0.0)
        full_range = max(1e-12, high - low)
        body_size = abs(close - open_)
        body_ratio = body_size / full_range
        ratio_ok = body_ratio >= float(min_body_ratio)
        body_ok = body_size >= (float(min_body_atr_mult) * float(atr14))
        vol_ok = vol_mult > float(min_vol_mult)
        bullish = close > open_
        bearish = close < open_
        direction_ok = True
        if side == "BUY":
            direction_ok = bullish
        elif side == "SELL":
            direction_ok = bearish
        if ratio_ok and body_ok and vol_ok and direction_ok:
            return DisplacementResult(
                valid=True,
                trigger_index=i,
                body_ratio=float(body_ratio),
                body_size=float(body_size),
                vol_mult=float(vol_mult),
                reason="TRIGGER_CONFIRMED",
            )
    return DisplacementResult(False, None, 0.0, 0.0, 0.0, reason="NO_TRIGGER")


def detect_delta_flip(frame: pd.DataFrame, *, index: Optional[int]) -> str:
    if frame is None or frame.empty or index is None:
        return "NO"
    i = int(index)
    if i <= 0 or i >= len(frame):
        return "NO"
    cur = frame.iloc[i]
    prev = frame.iloc[i - 1]
    d_cur = cur.get("delta")
    d_prev = prev.get("delta")
    if pd.isna(d_cur) or pd.isna(d_prev):
        return "MISSING"
    d_cur_f = float(d_cur)
    d_prev_f = float(d_prev)
    std20 = cur.get("std_delta20")
    if pd.isna(std20):
        return "MISSING"
    std20_f = float(std20)
    if std20_f <= 0:
        return "NO"
    sign_flip = (d_cur_f * d_prev_f) < 0
    mag_ok = abs(d_cur_f) > (1.5 * std20_f)
    return "CONFIRMED" if (sign_flip and mag_ok) else "NO"
