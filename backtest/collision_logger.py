"""Collision audit logger for backtest SL/TP same-candle events.

Audit-only utility: no execution behavior changes.
"""

from __future__ import annotations

import csv
import os
from typing import Any, Dict, List, Optional, Tuple


_COLLISION_ROWS: List[Dict[str, Any]] = []


def reset_collision_events() -> None:
    _COLLISION_ROWS.clear()


def _safe_float(value: Any) -> Optional[float]:
    try:
        return float(value)
    except Exception:
        return None


def _first_touch_for_path(
    *,
    direction: str,
    sl: Optional[float],
    tp: Optional[float],
    high: Optional[float],
    low: Optional[float],
    path_mode: str,
) -> Optional[str]:
    d = str(direction or "").strip().upper()
    s = _safe_float(sl)
    t = _safe_float(tp)
    h = _safe_float(high)
    l = _safe_float(low)
    if d not in ("BUY", "SELL") or s is None or t is None or h is None or l is None:
        return None

    if path_mode == "HIGH_THEN_LOW":
        if d == "BUY":
            if h >= t:
                return "TP"
            if l <= s:
                return "SL"
            return None
        if h >= s:
            return "SL"
        if l <= t:
            return "TP"
        return None

    if d == "BUY":
        if l <= s:
            return "SL"
        if h >= t:
            return "TP"
        return None
    if l <= t:
        return "TP"
    if h >= s:
        return "SL"
    return None


def classify_collision_type(
    *,
    direction: str,
    sl: Optional[float],
    tp: Optional[float],
    candle_high: Optional[float],
    candle_low: Optional[float],
    collision_detected: bool,
) -> str:
    if not bool(collision_detected):
        return "none"
    first_a = _first_touch_for_path(
        direction=direction,
        sl=sl,
        tp=tp,
        high=candle_high,
        low=candle_low,
        path_mode="HIGH_THEN_LOW",
    )
    first_b = _first_touch_for_path(
        direction=direction,
        sl=sl,
        tp=tp,
        high=candle_high,
        low=candle_low,
        path_mode="LOW_THEN_HIGH",
    )
    sl_possible = first_a == "SL" or first_b == "SL"
    tp_possible = first_a == "TP" or first_b == "TP"

    if sl_possible and tp_possible:
        return "both_possible"
    if tp_possible:
        return "tp_first_possible"
    return "sl_first_assumed"


def log_collision_event(
    *,
    trade_id: Any,
    symbol: str,
    candle_timestamp: Any,
    entry_price: Optional[float],
    sl_price: Optional[float],
    tp_price: Optional[float],
    candle_high: Optional[float],
    candle_low: Optional[float],
    collision_detected: bool,
    collision_type: str,
) -> None:
    _COLLISION_ROWS.append(
        {
            "trade_id": str(trade_id) if trade_id is not None else "",
            "symbol": str(symbol or ""),
            "candle_timestamp": str(candle_timestamp) if candle_timestamp is not None else "",
            "entry_price": _safe_float(entry_price),
            "sl_price": _safe_float(sl_price),
            "tp_price": _safe_float(tp_price),
            "candle_high": _safe_float(candle_high),
            "candle_low": _safe_float(candle_low),
            "collision_detected": bool(collision_detected),
            "collision_type": str(collision_type or "none"),
        }
    )


def get_collision_rows() -> List[Dict[str, Any]]:
    return list(_COLLISION_ROWS)


def summarize_collision_events(*, total_trades: Optional[int] = None) -> Dict[str, float]:
    rows = get_collision_rows()
    total = int(total_trades) if total_trades is not None else int(len(rows))
    collisions = sum(1 for r in rows if bool(r.get("collision_detected", False)))

    win_possible_count = sum(
        1
        for r in rows
        if str(r.get("collision_type", "")).strip().lower() in ("tp_first_possible", "both_possible")
    )
    loss_possible_count = sum(
        1
        for r in rows
        if str(r.get("collision_type", "")).strip().lower() in ("sl_first_assumed", "both_possible")
    )

    collision_rate = (float(collisions) / float(total) * 100.0) if total > 0 else 0.0
    collision_win_possible_rate = (float(win_possible_count) / float(collisions) * 100.0) if collisions > 0 else 0.0
    collision_loss_possible_rate = (float(loss_possible_count) / float(collisions) * 100.0) if collisions > 0 else 0.0

    return {
        "total_trades": total,
        "collision_trades": collisions,
        "collision_rate": collision_rate,
        "collision_win_possible_rate": collision_win_possible_rate,
        "collision_loss_possible_rate": collision_loss_possible_rate,
    }


def save_collision_report(path: str) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fieldnames = [
        "trade_id",
        "symbol",
        "candle_timestamp",
        "entry_price",
        "sl_price",
        "tp_price",
        "candle_high",
        "candle_low",
        "collision_detected",
        "collision_type",
    ]
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in _COLLISION_ROWS:
            writer.writerow(row)
    return path

