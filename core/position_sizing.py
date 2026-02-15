"""Centralized position sizing helpers with explicit reason codes."""

from __future__ import annotations

import math
from typing import Optional, Tuple


SIZE_OK = "OK"
TICK_VALUE_ZERO = "TICK_VALUE_ZERO"
SL_DISTANCE_ZERO = "SL_DISTANCE_ZERO"
VOLUME_BELOW_MIN = "VOLUME_BELOW_MIN"
VOLUME_STEP_ROUNDING_TO_ZERO = "VOLUME_STEP_ROUNDING_TO_ZERO"
MARGIN_INSUFFICIENT = "MARGIN_INSUFFICIENT"
ROUNDED_TO_MIN_VOLUME = "ROUNDED_TO_MIN_VOLUME"
MIN_VOLUME_EXCEEDS_RISK_CAP = "MIN_VOLUME_EXCEEDS_RISK_CAP"
UNKNOWN = "UNKNOWN"


def _to_float(x: object) -> Optional[float]:
    try:
        v = float(x)
        if not math.isfinite(v):
            return None
        return v
    except Exception:
        return None


def _step_floor(value: float, step: Optional[float]) -> Optional[float]:
    st = _to_float(step)
    if st is None or st <= 0:
        return float(value)
    steps = math.floor(float(value) / st)
    out = steps * st
    if out <= 0:
        return None
    digits = 8
    try:
        if st < 1:
            digits = min(8, max(2, int(round(abs(math.log10(st))) + 2)))
    except Exception:
        digits = 8
    return float(round(out, digits))


def _step_ceil(value: float, step: Optional[float]) -> Optional[float]:
    st = _to_float(step)
    if st is None or st <= 0:
        return float(value)
    steps = math.ceil(float(value) / st)
    out = steps * st
    if out <= 0:
        return None
    digits = 8
    try:
        if st < 1:
            digits = min(8, max(2, int(round(abs(math.log10(st))) + 2)))
    except Exception:
        digits = 8
    return float(round(out, digits))


def compute_volume(
    symbol: str,
    risk_pct: float,
    sl_distance: float,
    tick_value: float,
    min_volume: Optional[float],
    max_volume: Optional[float],
    volume_step: Optional[float],
    free_margin: Optional[float] = None,
    account_balance: Optional[float] = None,
    margin_required_per_lot: Optional[float] = None,
    min_volume_policy: str = "REJECT",
    max_risk_multiplier_when_rounding: float = 1.2,
) -> Tuple[bool, str, Optional[float]]:
    """Compute volume from risk settings and return reason code on failure.

    `sl_distance` is expected in ticks (or tick-value units), so:
      loss_per_lot = sl_distance * tick_value
    """
    _ = symbol  # reserved for symbol-specific adjustments

    tv = _to_float(tick_value)
    if tv is None or tv <= 0:
        return False, TICK_VALUE_ZERO, None

    dist = _to_float(sl_distance)
    if dist is None or dist <= 0:
        return False, SL_DISTANCE_ZERO, None

    rp = _to_float(risk_pct)
    bal = _to_float(account_balance)
    if rp is None or rp <= 0:
        return False, UNKNOWN, None
    if bal is None or bal <= 0:
        return False, UNKNOWN, None

    risk_amount = float(bal) * (float(rp) / 100.0)
    if risk_amount <= 0:
        return False, UNKNOWN, None

    loss_per_lot = float(dist) * float(tv)
    if loss_per_lot <= 0:
        return False, UNKNOWN, None
    raw_volume = risk_amount / loss_per_lot
    if not math.isfinite(raw_volume) or raw_volume <= 0:
        return False, UNKNOWN, None

    mx = _to_float(max_volume)
    if mx is not None and mx > 0 and raw_volume > mx:
        raw_volume = mx

    mn = _to_float(min_volume)
    if mn is not None and mn > 0 and raw_volume < mn:
        policy = str(min_volume_policy or "REJECT").strip().upper()
        if policy != "ROUND_UP_WITH_CAP":
            return False, VOLUME_BELOW_MIN, None
        try:
            risk_mult_cap = float(max_risk_multiplier_when_rounding)
        except Exception:
            risk_mult_cap = 1.2
        if risk_mult_cap <= 0:
            risk_mult_cap = 1.2

        rounded = _step_ceil(mn, volume_step)
        if rounded is None or rounded <= 0:
            return False, VOLUME_STEP_ROUNDING_TO_ZERO, None
        if mx is not None and mx > 0 and rounded > mx:
            return False, MIN_VOLUME_EXCEEDS_RISK_CAP, None

        actual_risk = float(loss_per_lot) * float(rounded)
        max_allowed_risk = float(risk_amount) * float(risk_mult_cap)
        if actual_risk > max_allowed_risk:
            return False, MIN_VOLUME_EXCEEDS_RISK_CAP, None

        fm = _to_float(free_margin)
        if fm is not None and fm >= 0:
            mpl = _to_float(margin_required_per_lot)
            if mpl is not None and mpl > 0:
                if rounded * mpl > fm:
                    return False, MARGIN_INSUFFICIENT, None
            elif actual_risk > fm:
                return False, MARGIN_INSUFFICIENT, None
        return True, ROUNDED_TO_MIN_VOLUME, float(rounded)

    stepped = _step_floor(raw_volume, volume_step)
    if stepped is None or stepped <= 0:
        return False, VOLUME_STEP_ROUNDING_TO_ZERO, None

    if mn is not None and mn > 0 and stepped < mn:
        if raw_volume < mn:
            return False, VOLUME_BELOW_MIN, None
        stepped = float(mn)
        stepped = _step_floor(stepped, volume_step)
        if stepped is None or stepped <= 0:
            return False, VOLUME_STEP_ROUNDING_TO_ZERO, None

    if mx is not None and mx > 0 and stepped > mx:
        stepped = float(mx)
        stepped = _step_floor(stepped, volume_step)
        if stepped is None or stepped <= 0:
            return False, VOLUME_STEP_ROUNDING_TO_ZERO, None

    fm = _to_float(free_margin)
    if fm is not None and fm >= 0:
        mpl = _to_float(margin_required_per_lot)
        if mpl is not None and mpl > 0:
            if stepped * mpl > fm:
                return False, MARGIN_INSUFFICIENT, None
        elif risk_amount > fm:
            return False, MARGIN_INSUFFICIENT, None

    return True, SIZE_OK, float(stepped)


__all__ = [
    "compute_volume",
    "SIZE_OK",
    "TICK_VALUE_ZERO",
    "SL_DISTANCE_ZERO",
    "VOLUME_BELOW_MIN",
    "VOLUME_STEP_ROUNDING_TO_ZERO",
    "MARGIN_INSUFFICIENT",
    "ROUNDED_TO_MIN_VOLUME",
    "MIN_VOLUME_EXCEEDS_RISK_CAP",
    "UNKNOWN",
]
