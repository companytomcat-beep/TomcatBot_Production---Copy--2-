"""Live execution drift monitor (analysis/control layer, opt-in)."""

from __future__ import annotations

from collections import deque
from typing import Any, Deque, Dict, Optional


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return float(default)


def _safe_points(diff_price: float, *, point: Optional[float], tick_size: Optional[float]) -> float:
    step = None
    try:
        if tick_size is not None and float(tick_size) > 0:
            step = float(tick_size)
    except Exception:
        step = None
    if step is None:
        try:
            if point is not None and float(point) > 0:
                step = float(point)
        except Exception:
            step = None
    if step is None or step <= 0:
        return abs(float(diff_price))
    return abs(float(diff_price)) / step


def _is_wrong_side(direction: str, fill_price: Optional[float], sl: Optional[float], tp: Optional[float]) -> bool:
    try:
        d = str(direction or "").strip().upper()
        fp = float(fill_price)
        sv = float(sl)
        tv = float(tp)
    except Exception:
        return False
    if d == "BUY":
        return not (sv < fp < tv)
    if d == "SELL":
        return not (tv < fp < sv)
    return False


def update_execution_drift(
    cfg: Dict[str, Any],
    *,
    state: Dict[str, Any],
    symbol: str,
    direction: str,
    signal_entry: Optional[float],
    fill_price: Optional[float],
    sl: Optional[float],
    tp: Optional[float],
    point: Optional[float],
    tick_size: Optional[float],
) -> Dict[str, Any]:
    execution_cfg = cfg.get("execution", {}) if isinstance(cfg, dict) else {}
    enabled = bool(execution_cfg.get("execution_drift_monitor_enabled", False))
    if not enabled:
        return {
            "enabled": False,
            "breach": False,
            "reason": "DISABLED",
            "force_shadow": False,
        }

    window_trades = max(5, int(execution_cfg.get("execution_drift_window_trades", 50) or 50))
    max_slippage_points = max(
        0.0,
        _to_float(execution_cfg.get("execution_drift_max_fill_slippage_points", 30.0), 30.0),
    )
    max_wrong_side_rate = max(
        0.0,
        min(1.0, _to_float(execution_cfg.get("execution_drift_max_wrong_side_rate", 0.0), 0.0)),
    )
    force_shadow_on_breach = bool(execution_cfg.get("execution_drift_force_shadow_on_breach", False))

    history: Deque[Dict[str, Any]]
    if isinstance(state.get("history"), deque):
        history = state["history"]
        history.maxlen = window_trades
    else:
        history = deque(maxlen=window_trades)
        state["history"] = history

    sig = _to_float(signal_entry, 0.0)
    fill = _to_float(fill_price, sig)
    slip_points = _safe_points(fill - sig, point=point, tick_size=tick_size)
    wrong_side = _is_wrong_side(direction, fill, sl, tp)
    reanchored = abs(fill - sig) > max(1e-9, abs(sig) * 1e-7)

    sample = {
        "symbol": str(symbol or "").upper(),
        "direction": str(direction or "").upper(),
        "slippage_points": float(slip_points),
        "wrong_side": bool(wrong_side),
        "reanchored": bool(reanchored),
    }
    history.append(sample)

    n = len(history)
    if n <= 0:
        return {
            "enabled": True,
            "breach": False,
            "reason": "NO_SAMPLES",
            "force_shadow": False,
        }

    slippage_mean = sum(float(x.get("slippage_points", 0.0) or 0.0) for x in history) / float(n)
    wrong_side_rate = sum(1 for x in history if bool(x.get("wrong_side", False))) / float(n)
    reanchor_rate = sum(1 for x in history if bool(x.get("reanchored", False))) / float(n)

    breach = False
    reasons = []
    if max_slippage_points > 0 and slippage_mean > max_slippage_points:
        breach = True
        reasons.append("AVG_SLIPPAGE_POINTS_HIGH")
    if max_wrong_side_rate >= 0 and wrong_side_rate > max_wrong_side_rate:
        breach = True
        reasons.append("WRONG_SIDE_RATE_HIGH")

    reason = "|".join(reasons) if reasons else "OK"

    state["last_summary"] = {
        "window_trades": int(window_trades),
        "samples": int(n),
        "slippage_mean_points": float(slippage_mean),
        "wrong_side_rate": float(wrong_side_rate),
        "reanchor_rate": float(reanchor_rate),
        "breach": bool(breach),
        "reason": str(reason),
    }

    return {
        "enabled": True,
        "breach": bool(breach),
        "reason": str(reason),
        "force_shadow": bool(breach and force_shadow_on_breach),
        "window_trades": int(window_trades),
        "samples": int(n),
        "slippage_mean_points": float(slippage_mean),
        "wrong_side_rate": float(wrong_side_rate),
        "reanchor_rate": float(reanchor_rate),
    }
