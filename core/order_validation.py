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
]
