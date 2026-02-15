"""Centralized order level validation helpers with reason codes."""

from __future__ import annotations

import math
from typing import Optional, Tuple


LEVEL_OK = "OK"
SL_WRONG_SIDE = "SL_WRONG_SIDE"
TP_WRONG_SIDE = "TP_WRONG_SIDE"
SL_TOO_CLOSE = "SL_TOO_CLOSE"
TP_TOO_CLOSE = "TP_TOO_CLOSE"
NOT_ALIGNED_TO_TICK = "NOT_ALIGNED_TO_TICK"
BROKER_FREEZE_LEVEL = "BROKER_FREEZE_LEVEL"
NAN_OR_ZERO = "NAN_OR_ZERO"
SPREAD_TOO_HIGH = "SPREAD_TOO_HIGH"


def _to_float(x: object) -> Optional[float]:
    try:
        v = float(x)
        if not math.isfinite(v):
            return None
        return v
    except Exception:
        return None


def _normalize_price(price: float, tick_size: Optional[float]) -> float:
    ts = _to_float(tick_size)
    if ts is None or ts <= 0:
        return float(price)
    return float(round(float(price) / ts) * ts)


def validate_levels(
    symbol: str,
    direction: str,
    entry_price: float,
    sl: float,
    tp: float,
    spread: Optional[float] = None,
    tick_size: Optional[float] = None,
    min_stop_distance: Optional[float] = None,
    freeze_level: Optional[float] = None,
    max_spread: Optional[float] = None,
    strict_tick_alignment: bool = False,
) -> Tuple[bool, str, Optional[float], Optional[float]]:
    """Validate SL/TP levels and return normalized values.

    Returns: (is_valid, reason_code, normalized_sl, normalized_tp)
    """
    _ = symbol  # retained for future symbol-specific rules
    d = str(direction or "").strip().upper()
    e = _to_float(entry_price)
    s = _to_float(sl)
    t = _to_float(tp)
    if d not in ("BUY", "SELL"):
        return False, NAN_OR_ZERO, None, None
    if e is None or s is None or t is None:
        return False, NAN_OR_ZERO, None, None
    if e <= 0 or s <= 0 or t <= 0:
        return False, NAN_OR_ZERO, None, None

    ns = _normalize_price(s, tick_size)
    nt = _normalize_price(t, tick_size)
    ts = _to_float(tick_size)
    if strict_tick_alignment and ts is not None and ts > 0:
        eps = max(ts * 1e-4, 1e-12)
        if abs(ns - s) > eps or abs(nt - t) > eps:
            return False, NOT_ALIGNED_TO_TICK, ns, nt

    sp = _to_float(spread)
    mx_sp = _to_float(max_spread)
    if sp is not None and mx_sp is not None and mx_sp > 0 and sp > mx_sp:
        return False, SPREAD_TOO_HIGH, ns, nt

    if d == "BUY":
        if not (ns < e):
            return False, SL_WRONG_SIDE, ns, nt
        if not (nt > e):
            return False, TP_WRONG_SIDE, ns, nt
        sl_dist = e - ns
        tp_dist = nt - e
    else:
        if not (ns > e):
            return False, SL_WRONG_SIDE, ns, nt
        if not (nt < e):
            return False, TP_WRONG_SIDE, ns, nt
        sl_dist = ns - e
        tp_dist = e - nt

    msd = _to_float(min_stop_distance)
    if msd is not None and msd > 0:
        if sl_dist < msd:
            return False, SL_TOO_CLOSE, ns, nt
        if tp_dist < msd:
            return False, TP_TOO_CLOSE, ns, nt

    frz = _to_float(freeze_level)
    if frz is not None and frz > 0:
        if sl_dist <= frz or tp_dist <= frz:
            return False, BROKER_FREEZE_LEVEL, ns, nt

    return True, LEVEL_OK, ns, nt


__all__ = [
    "validate_levels",
    "LEVEL_OK",
    "SL_WRONG_SIDE",
    "TP_WRONG_SIDE",
    "SL_TOO_CLOSE",
    "TP_TOO_CLOSE",
    "NOT_ALIGNED_TO_TICK",
    "BROKER_FREEZE_LEVEL",
    "NAN_OR_ZERO",
    "SPREAD_TOO_HIGH",
]
