"""Centralized order level validation helpers with reason codes."""

from __future__ import annotations

import math
from typing import Any, Dict, Optional, Tuple


LEVEL_OK = "OK"
SL_WRONG_SIDE = "SL_WRONG_SIDE"
TP_WRONG_SIDE = "TP_WRONG_SIDE"
SL_TOO_CLOSE = "SL_TOO_CLOSE"
TP_TOO_CLOSE = "TP_TOO_CLOSE"
NOT_ALIGNED_TO_TICK = "NOT_ALIGNED_TO_TICK"
BROKER_FREEZE_LEVEL = "BROKER_FREEZE_LEVEL"
NAN_OR_ZERO = "NAN_OR_ZERO"
SPREAD_TOO_HIGH = "SPREAD_TOO_HIGH"
SL_TOO_CLOSE_FOR_SPREAD = "SL_TOO_CLOSE_FOR_SPREAD"
SPREAD_FLOOR_ADJUSTED = "SPREAD_FLOOR_ADJUSTED"
RR_BELOW_MIN_FLOOR = "RR_BELOW_MIN_FLOOR"
SL_WRONG_SIDE_AFTER_FILL = "SL_WRONG_SIDE_AFTER_FILL"
TP_WRONG_SIDE_AFTER_FILL = "TP_WRONG_SIDE_AFTER_FILL"
MODIFY_REJECTED_AFTER_FILL = "MODIFY_REJECTED_AFTER_FILL"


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


def _to_symbol_map(raw: Any) -> Dict[str, float]:
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, float] = {}
    for k, v in raw.items():
        try:
            key = str(k or "").strip().upper()
            val = float(v)
            if key and math.isfinite(val) and val > 0:
                out[key] = float(val)
        except Exception:
            continue
    return out


def is_fx_symbol(symbol: str) -> bool:
    s = str(symbol or "").strip().upper()
    if len(s) < 6:
        return False
    base = s[:3]
    quote = s[3:6]
    return base.isalpha() and quote.isalpha()


def pip_size_for_symbol(symbol: str) -> Optional[float]:
    s = str(symbol or "").strip().upper()
    if not is_fx_symbol(s):
        return None
    quote = s[3:6]
    return 0.01 if quote == "JPY" else 0.0001


def spread_price_to_points(
    spread_price: Optional[float],
    *,
    point: Optional[float] = None,
    tick_size: Optional[float] = None,
) -> Optional[float]:
    sp = _to_float(spread_price)
    if sp is None:
        return None
    unit = _to_float(point)
    if unit is None or unit <= 0:
        unit = _to_float(tick_size)
    if unit is None or unit <= 0:
        return None
    return float(sp / unit)


def pips_to_points(
    symbol: str,
    pips: Optional[float],
    *,
    point: Optional[float] = None,
    tick_size: Optional[float] = None,
) -> Optional[float]:
    pp = _to_float(pips)
    if pp is None or pp <= 0:
        return None
    pip_size = pip_size_for_symbol(symbol)
    unit = _to_float(point)
    if unit is None or unit <= 0:
        unit = _to_float(tick_size)
    if pip_size is None or unit is None or unit <= 0:
        return None
    return float(pp * (pip_size / unit))


def resolve_max_spread_points(
    symbol: str,
    risk_cfg: Optional[Dict[str, Any]],
    *,
    point: Optional[float] = None,
    tick_size: Optional[float] = None,
) -> Optional[float]:
    """Resolve effective per-symbol max spread threshold in points.

    Priority:
      1) risk.max_spread_points_by_symbol[symbol]
      2) risk.max_spread_pips_by_symbol[symbol] (FX only)
      3) risk.max_spread_points
      4) risk.max_spread_pips (FX only)
      5) None (caller may fallback to legacy price-unit max_spread)
    """
    cfg = risk_cfg if isinstance(risk_cfg, dict) else {}
    sym = str(symbol or "").strip().upper()

    pts_by_symbol = _to_symbol_map(cfg.get("max_spread_points_by_symbol"))
    if sym in pts_by_symbol:
        return float(pts_by_symbol[sym])

    pips_by_symbol = _to_symbol_map(cfg.get("max_spread_pips_by_symbol"))
    if sym in pips_by_symbol:
        out = pips_to_points(sym, pips_by_symbol[sym], point=point, tick_size=tick_size)
        if out is not None and out > 0:
            return float(out)

    global_points = _to_float(cfg.get("max_spread_points"))
    if global_points is not None and global_points > 0:
        return float(global_points)

    global_pips = _to_float(cfg.get("max_spread_pips"))
    if global_pips is not None and global_pips > 0:
        out = pips_to_points(sym, global_pips, point=point, tick_size=tick_size)
        if out is not None and out > 0:
            return float(out)

    return None


def validate_levels(
    symbol: str,
    direction: str,
    entry_price: float,
    sl: float,
    tp: float,
    spread: Optional[float] = None,
    spread_points: Optional[float] = None,
    tick_size: Optional[float] = None,
    min_stop_distance: Optional[float] = None,
    freeze_level: Optional[float] = None,
    max_spread: Optional[float] = None,
    max_spread_points: Optional[float] = None,
    min_sl_spread_ratio: Optional[float] = None,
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

    sp_pts = _to_float(spread_points)
    mx_pts = _to_float(max_spread_points)
    if sp_pts is not None and mx_pts is not None and mx_pts > 0 and sp_pts > mx_pts:
        return False, SPREAD_TOO_HIGH, ns, nt

    sp = _to_float(spread)
    mx_sp = _to_float(max_spread)
    if (mx_pts is None or mx_pts <= 0) and sp is not None and mx_sp is not None and mx_sp > 0 and sp > mx_sp:
        return False, SPREAD_TOO_HIGH, ns, nt

    # Derive spread in price units if caller only provided normalized points.
    if sp is None and sp_pts is not None and sp_pts > 0:
        unit = _to_float(ts)
        if unit is not None and unit > 0:
            sp = float(sp_pts * unit)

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

    # Spread-aware floor: reject trades where SL is too tight relative to spread.
    sl_spread_ratio = _to_float(min_sl_spread_ratio)
    if sl_spread_ratio is not None and sl_spread_ratio > 0 and sp is not None and sp > 0:
        required_sl_dist = float(sp * sl_spread_ratio)
        eps = max(abs(required_sl_dist) * 1e-9, 1e-12)
        if (sl_dist + eps) < required_sl_dist:
            return False, SL_TOO_CLOSE_FOR_SPREAD, ns, nt

    frz = _to_float(freeze_level)
    if frz is not None and frz > 0:
        if sl_dist <= frz or tp_dist <= frz:
            return False, BROKER_FREEZE_LEVEL, ns, nt

    return True, LEVEL_OK, ns, nt


def validate_levels_relative_to_fill(
    direction: str,
    fill_price: float,
    sl: Optional[float],
    tp: Optional[float],
) -> Tuple[bool, str]:
    """Validate SL/TP side relative to broker fill price.

    BUY: sl < fill_price < tp
    SELL: tp < fill_price < sl
    """
    d = str(direction or "").strip().upper()
    f = _to_float(fill_price)
    s = _to_float(sl)
    t = _to_float(tp)
    if d not in ("BUY", "SELL"):
        return False, NAN_OR_ZERO
    if f is None or s is None or t is None:
        return False, NAN_OR_ZERO
    if f <= 0 or s <= 0 or t <= 0:
        return False, NAN_OR_ZERO

    if d == "BUY":
        if not (s < f):
            return False, SL_WRONG_SIDE_AFTER_FILL
        if not (t > f):
            return False, TP_WRONG_SIDE_AFTER_FILL
    else:
        if not (s > f):
            return False, SL_WRONG_SIDE_AFTER_FILL
        if not (t < f):
            return False, TP_WRONG_SIDE_AFTER_FILL

    return True, LEVEL_OK


def widen_levels_for_spread_floor(
    *,
    direction: str,
    entry_price: float,
    sl: float,
    tp: float,
    spread: Optional[float],
    min_sl_spread_ratio: Optional[float],
    tick_size: Optional[float] = None,
) -> Tuple[Optional[float], Optional[float], str]:
    """Widen SL/TP so SL distance satisfies spread floor, preserving original RR.

    Returns: (adjusted_sl, adjusted_tp, reason_code)
    """
    d = str(direction or "").strip().upper()
    e = _to_float(entry_price)
    s = _to_float(sl)
    t = _to_float(tp)
    sp = _to_float(spread)
    ratio = _to_float(min_sl_spread_ratio)
    if d not in ("BUY", "SELL"):
        return None, None, NAN_OR_ZERO
    if e is None or s is None or t is None:
        return None, None, NAN_OR_ZERO
    if sp is None or sp <= 0:
        return None, None, NAN_OR_ZERO
    if ratio is None or ratio <= 0:
        return None, None, NAN_OR_ZERO

    if d == "BUY":
        sl_dist = float(e - s)
        tp_dist = float(t - e)
    else:
        sl_dist = float(s - e)
        tp_dist = float(e - t)
    if sl_dist <= 0 or tp_dist <= 0:
        return None, None, NAN_OR_ZERO

    required_sl_dist = float(sp * ratio)
    if sl_dist >= required_sl_dist:
        return float(s), float(t), LEVEL_OK

    rr = float(tp_dist / sl_dist) if sl_dist > 0 else 0.0
    if rr <= 0 or not math.isfinite(rr):
        return None, None, NAN_OR_ZERO

    new_sl_dist = float(required_sl_dist)
    new_tp_dist = float(new_sl_dist * rr)
    if d == "BUY":
        new_sl = float(e - new_sl_dist)
        new_tp = float(e + new_tp_dist)
    else:
        new_sl = float(e + new_sl_dist)
        new_tp = float(e - new_tp_dist)

    new_sl = _normalize_price(new_sl, tick_size)
    new_tp = _normalize_price(new_tp, tick_size)
    return new_sl, new_tp, SPREAD_FLOOR_ADJUSTED


def reanchor_levels_to_fill(
    direction: str,
    signal_entry: Optional[float],
    signal_sl: Optional[float],
    signal_tp: Optional[float],
    fill_price: Optional[float],
) -> Tuple[Optional[float], Optional[float]]:
    """Re-anchor SL/TP distances from signal entry to actual fill."""
    d = str(direction or "").strip().upper()
    se = _to_float(signal_entry)
    ss = _to_float(signal_sl)
    stp = _to_float(signal_tp)
    fp = _to_float(fill_price)
    if d not in ("BUY", "SELL"):
        return None, None
    if se is None or ss is None or stp is None or fp is None:
        return None, None
    if se <= 0 or ss <= 0 or stp <= 0 or fp <= 0:
        return None, None

    risk_dist = abs(se - ss)
    reward_dist = abs(stp - se)
    if risk_dist <= 0 or reward_dist <= 0:
        return None, None

    if d == "BUY":
        return float(fp - risk_dist), float(fp + reward_dist)
    return float(fp + risk_dist), float(fp - reward_dist)


def compute_rr_ratio(
    direction: str,
    entry_price: float,
    sl: float,
    tp: float,
) -> Optional[float]:
    """Return reward/risk ratio for validated directional levels."""
    d = str(direction or "").strip().upper()
    e = _to_float(entry_price)
    s = _to_float(sl)
    t = _to_float(tp)
    if d not in ("BUY", "SELL"):
        return None
    if e is None or s is None or t is None:
        return None
    if d == "BUY":
        risk = float(e - s)
        reward = float(t - e)
    else:
        risk = float(s - e)
        reward = float(e - t)
    if risk <= 0 or reward <= 0:
        return None
    rr = float(reward / risk)
    if not math.isfinite(rr):
        return None
    return rr


def validate_rr_floor(
    *,
    direction: str,
    entry_price: float,
    sl: float,
    tp: float,
    min_rr_floor: Optional[float],
) -> Tuple[bool, str, Optional[float]]:
    """Validate RR floor; returns (ok, reason, rr_ratio)."""
    rr = compute_rr_ratio(direction, entry_price, sl, tp)
    if rr is None:
        return False, NAN_OR_ZERO, None
    floor = _to_float(min_rr_floor)
    if floor is None or floor <= 0:
        return True, LEVEL_OK, rr
    if rr < float(floor):
        return False, RR_BELOW_MIN_FLOOR, rr
    return True, LEVEL_OK, rr


__all__ = [
    "validate_levels",
    "is_fx_symbol",
    "pip_size_for_symbol",
    "spread_price_to_points",
    "pips_to_points",
    "resolve_max_spread_points",
    "LEVEL_OK",
    "SL_WRONG_SIDE",
    "TP_WRONG_SIDE",
    "SL_TOO_CLOSE",
    "TP_TOO_CLOSE",
    "NOT_ALIGNED_TO_TICK",
    "BROKER_FREEZE_LEVEL",
    "NAN_OR_ZERO",
    "SPREAD_TOO_HIGH",
    "SL_TOO_CLOSE_FOR_SPREAD",
    "RR_BELOW_MIN_FLOOR",
    "SPREAD_FLOOR_ADJUSTED",
    "widen_levels_for_spread_floor",
    "compute_rr_ratio",
    "validate_rr_floor",
    "validate_levels_relative_to_fill",
    "reanchor_levels_to_fill",
    "SL_WRONG_SIDE_AFTER_FILL",
    "TP_WRONG_SIDE_AFTER_FILL",
    "MODIFY_REJECTED_AFTER_FILL",
]
