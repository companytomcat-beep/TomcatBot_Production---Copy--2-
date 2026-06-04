"""Shared helpers for backtest runner and bar simulation loop."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from core.order_validation import pip_size_for_symbol


def to_iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if isinstance(dt, datetime):
        return dt.isoformat()
    try:
        return str(dt)
    except Exception:
        return None


def resolve_risk_percent(cfg: dict) -> float:
    try:
        risk_cfg = cfg.get("risk", {}) if isinstance(cfg, dict) else {}
        raw = float(risk_cfg.get("risk_percent", 1.0))
        mode = str(risk_cfg.get("risk_percent_mode", "percent")).strip().lower()
        if mode == "fraction":
            raw = raw * 100.0
        return raw if raw > 0 else 1.0
    except Exception:
        return 1.0


def resolve_pip_size(symbol: str, sym_meta: Dict[str, Any]) -> Optional[float]:
    pip_size = pip_size_for_symbol(symbol)
    if pip_size is not None and pip_size > 0:
        return float(pip_size)
    try:
        point = sym_meta.get("point")
        if point is not None and float(point) > 0:
            return float(point)
    except Exception:
        return None
    return None


def compute_actual_risk_amount(
    *,
    entry_price: float,
    sl_price: float,
    volume: float,
    tick_size: Optional[float],
    tick_value: Optional[float],
) -> float:
    try:
        dist = abs(float(entry_price) - float(sl_price))
        vol = float(volume)
    except Exception:
        return 0.0
    if dist <= 0 or vol <= 0:
        return 0.0
    try:
        ts = float(tick_size) if tick_size is not None else None
        tv = float(tick_value) if tick_value is not None else None
    except Exception:
        ts = None
        tv = None
    if ts is not None and ts > 0 and tv is not None and tv > 0:
        return float((dist / ts) * tv * vol)
    return float(dist * vol)


def position_unrealized_r_at_price(pos: Dict[str, Any], current_price: float) -> Optional[float]:
    try:
        entry = float(pos.get("entry_price"))
        side = str(pos.get("type", "")).upper()
        initial_sl = pos.get("initial_sl")
        if initial_sl is None:
            initial_sl = pos.get("sl")
        if initial_sl is None:
            return None
        risk_dist = abs(float(entry) - float(initial_sl))
        if risk_dist <= 0:
            return None
        if side == "BUY":
            move = float(current_price) - float(entry)
        elif side == "SELL":
            move = float(entry) - float(current_price)
        else:
            return None
        return float(move / risk_dist)
    except (TypeError, ValueError):
        return None


# Legacy alias for bar_loop / tests
_position_unrealized_r_at_price = position_unrealized_r_at_price
