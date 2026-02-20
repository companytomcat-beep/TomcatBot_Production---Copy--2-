"""What-if sensitivity analysis for collision trades (audit-only)."""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple


POLICY_BASELINE = "baseline_current"
POLICY_PESSIMISTIC = "pessimistic_sl_first"
POLICY_OPTIMISTIC = "optimistic_tp_first"
POLICY_DISTANCE_OPEN = "distance_from_open"
POLICY_RANDOM_EV = "random_50_50"

POLICIES = (
    POLICY_BASELINE,
    POLICY_PESSIMISTIC,
    POLICY_OPTIMISTIC,
    POLICY_DISTANCE_OPEN,
    POLICY_RANDOM_EV,
)


def _safe_float(value: Any) -> Optional[float]:
    try:
        return float(value)
    except Exception:
        return None


def _to_iso(value: Any) -> str:
    if isinstance(value, datetime):
        dt = value
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    try:
        return str(value or "")
    except Exception:
        return ""


def _normalize_side(value: Any) -> str:
    side = str(value or "").strip().upper()
    if side.startswith("B"):
        return "BUY"
    if side.startswith("S"):
        return "SELL"
    return side


def _signed_move(side: str, entry: float, exit_price: float) -> float:
    if side == "BUY":
        return float(exit_price) - float(entry)
    return float(entry) - float(exit_price)


def _calc_money_from_move(
    *,
    side: str,
    entry_price: float,
    exit_price: float,
    volume: float,
    tick_size: Optional[float],
    tick_value: Optional[float],
) -> float:
    move = _signed_move(side, entry_price, exit_price)
    ts = _safe_float(tick_size)
    tv = _safe_float(tick_value)
    vol = _safe_float(volume) or 0.0
    if vol <= 0:
        return 0.0
    if ts is not None and ts > 0 and tv is not None and tv > 0:
        ticks = move / ts
        return float(ticks) * float(tv) * vol
    return float(move) * vol


def _calc_points(
    *,
    side: str,
    entry_price: float,
    exit_price: float,
    point_size: Optional[float],
) -> float:
    move = _signed_move(side, entry_price, exit_price)
    pt = _safe_float(point_size)
    if pt is not None and pt > 0:
        return move / pt
    return move


def _extract_trade_key(trade: Dict[str, Any]) -> str:
    ticket = trade.get("ticket")
    if ticket is not None:
        return str(ticket)
    return str(trade.get("trade_id") or "")


def _build_trade_map(closed_trades: Iterable[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for tr in closed_trades:
        key = _extract_trade_key(tr)
        if key:
            out[key] = tr
    return out


def _resolve_levels(trade: Dict[str, Any], collision_row: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    sl = _safe_float(collision_row.get("sl_price"))
    tp = _safe_float(collision_row.get("tp_price"))
    if sl is not None and tp is not None:
        return sl, tp
    cands_sl = (
        trade.get("initial_sl"),
        trade.get("final_sl"),
        trade.get("sl"),
    )
    cands_tp = (
        trade.get("initial_tp"),
        trade.get("final_tp"),
        trade.get("tp"),
    )
    for s in cands_sl:
        sl = _safe_float(s)
        if sl is not None:
            break
    for t in cands_tp:
        tp = _safe_float(t)
        if tp is not None:
            break
    return sl, tp


def _resolve_last_event(trade: Dict[str, Any]) -> Dict[str, Any]:
    events = trade.get("close_events")
    if isinstance(events, list) and events:
        last = events[-1]
        if isinstance(last, dict):
            return last
    return {}


def _resolve_pre_collision_pnl(trade: Dict[str, Any]) -> float:
    events = trade.get("close_events")
    if not isinstance(events, list) or len(events) <= 1:
        return 0.0
    total = 0.0
    for ev in events[:-1]:
        if not isinstance(ev, dict):
            continue
        total += float(_safe_float(ev.get("pnl")) or 0.0)
    return float(total)


def _resolve_collision_volume(trade: Dict[str, Any]) -> float:
    last = _resolve_last_event(trade)
    vol = _safe_float(last.get("volume"))
    if vol is not None and vol > 0:
        return float(vol)
    vol_closed = _safe_float(trade.get("volume_closed_total"))
    if vol_closed is not None and vol_closed > 0:
        return float(vol_closed)
    vol_init = _safe_float(trade.get("volume_initial"))
    if vol_init is not None and vol_init > 0:
        return float(vol_init)
    return 0.0


def _baseline_assumed_exit(trade: Dict[str, Any], sl: float, tp: float) -> Tuple[str, float]:
    last = _resolve_last_event(trade)
    reason = str(last.get("reason") or trade.get("exit_reason") or "").strip().lower()
    price = _safe_float(last.get("price"))
    if reason in (
        "sl_and_tp_hit_sl_first",
        "sl_and_tp_hit_open_distance_sl",
        "sl_and_tp_hit_open_distance_ambiguous_sl_first",
        "sl_and_tp_hit_tp_fallback",
        "stop_loss",
    ):
        return "SL", float(sl)
    if reason in ("sl_and_tp_hit_tp_first", "sl_and_tp_hit_open_distance_tp", "take_profit"):
        return "TP", float(tp)
    if price is None:
        return "UNKNOWN", float(sl)
    if abs(price - float(sl)) <= abs(price - float(tp)):
        return "SL", float(sl)
    return "TP", float(tp)


def _evaluate_distance_from_open(
    *,
    candle_open: Optional[float],
    sl: float,
    tp: float,
) -> Tuple[str, Optional[float]]:
    if candle_open is None:
        return "AMBIGUOUS", None
    d_sl = abs(float(candle_open) - float(sl))
    d_tp = abs(float(candle_open) - float(tp))
    if abs(d_sl - d_tp) <= 1e-12:
        return "AMBIGUOUS", None
    if d_sl < d_tp:
        return "SL", float(sl)
    return "TP", float(tp)


def compute_collision_sensitivity(
    *,
    collision_rows: List[Dict[str, Any]],
    closed_trades: List[Dict[str, Any]],
    symbol_info: Dict[str, Dict[str, Any]],
    candle_open_lookup: Optional[Dict[Tuple[str, str], float]] = None,
    total_trades: Optional[int] = None,
    total_net_pnl: Optional[float] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    trade_map = _build_trade_map(closed_trades)
    candle_open_lookup = candle_open_lookup or {}

    sensitivity_rows: List[Dict[str, Any]] = []
    totals_by_policy: Dict[str, float] = {p: 0.0 for p in POLICIES}
    collision_count = 0

    for row in collision_rows:
        if not bool(row.get("collision_detected", False)):
            continue
        trade_id = str(row.get("trade_id") or "")
        if not trade_id or trade_id not in trade_map:
            continue

        tr = trade_map[trade_id]
        side = _normalize_side(tr.get("side") or tr.get("type"))
        entry = _safe_float(tr.get("entry_price"))
        sl, tp = _resolve_levels(tr, row)
        if side not in ("BUY", "SELL") or entry is None or sl is None or tp is None:
            continue

        symbol = str(row.get("symbol") or tr.get("symbol") or "")
        ts = str(row.get("candle_timestamp") or _to_iso(tr.get("exit_time")))
        sym_meta = symbol_info.get(symbol, {}) if isinstance(symbol_info, dict) else {}
        tick_size = _safe_float(sym_meta.get("tick_size") or sym_meta.get("point"))
        tick_value = _safe_float(sym_meta.get("tick_value"))
        point_size = _safe_float(sym_meta.get("point")) or tick_size

        pre_pnl = _resolve_pre_collision_pnl(tr)
        volume = _resolve_collision_volume(tr)

        baseline_exit, baseline_exit_price = _baseline_assumed_exit(tr, sl, tp)
        baseline_final_pnl = _calc_money_from_move(
            side=side,
            entry_price=float(entry),
            exit_price=float(baseline_exit_price),
            volume=volume,
            tick_size=tick_size,
            tick_value=tick_value,
        )
        baseline_total_pnl = pre_pnl + baseline_final_pnl

        policy_specs: Dict[str, Tuple[str, Optional[float], float]] = {}
        policy_specs[POLICY_BASELINE] = (baseline_exit, float(baseline_exit_price), baseline_total_pnl)

        sl_total_pnl = pre_pnl + _calc_money_from_move(
            side=side,
            entry_price=float(entry),
            exit_price=float(sl),
            volume=volume,
            tick_size=tick_size,
            tick_value=tick_value,
        )
        policy_specs[POLICY_PESSIMISTIC] = ("SL", float(sl), sl_total_pnl)

        tp_total_pnl = pre_pnl + _calc_money_from_move(
            side=side,
            entry_price=float(entry),
            exit_price=float(tp),
            volume=volume,
            tick_size=tick_size,
            tick_value=tick_value,
        )
        policy_specs[POLICY_OPTIMISTIC] = ("TP", float(tp), tp_total_pnl)

        candle_open = _safe_float(candle_open_lookup.get((symbol, ts)))
        dist_exit, dist_price = _evaluate_distance_from_open(candle_open=candle_open, sl=float(sl), tp=float(tp))
        if dist_exit == "AMBIGUOUS" or dist_price is None:
            distance_total_pnl = pre_pnl + ((sl_total_pnl - pre_pnl) + (tp_total_pnl - pre_pnl)) * 0.5
        else:
            distance_total_pnl = pre_pnl + _calc_money_from_move(
                side=side,
                entry_price=float(entry),
                exit_price=float(dist_price),
                volume=volume,
                tick_size=tick_size,
                tick_value=tick_value,
            )
        policy_specs[POLICY_DISTANCE_OPEN] = (dist_exit, dist_price, float(distance_total_pnl))

        ev_price = (float(sl) + float(tp)) * 0.5
        ev_total_pnl = pre_pnl + ((sl_total_pnl - pre_pnl) + (tp_total_pnl - pre_pnl)) * 0.5
        policy_specs[POLICY_RANDOM_EV] = ("EV_50_50", ev_price, float(ev_total_pnl))

        collision_count += 1
        for policy in POLICIES:
            assumed_exit, assumed_exit_price, total_pnl = policy_specs[policy]
            totals_by_policy[policy] = float(totals_by_policy.get(policy, 0.0)) + float(total_pnl)
            pnl_points = None
            if assumed_exit_price is not None:
                pnl_points = _calc_points(
                    side=side,
                    entry_price=float(entry),
                    exit_price=float(assumed_exit_price),
                    point_size=point_size,
                )
            sensitivity_rows.append(
                {
                    "trade_id": trade_id,
                    "symbol": symbol,
                    "candle_timestamp": ts,
                    "policy": policy,
                    "assumed_exit": assumed_exit,
                    "assumed_exit_price": float(assumed_exit_price) if assumed_exit_price is not None else None,
                    "pnl_points": float(pnl_points) if pnl_points is not None else None,
                    "pnl_money": float(total_pnl),
                }
            )

    baseline_total = float(totals_by_policy.get(POLICY_BASELINE, 0.0))
    delta_vs_baseline = {p: float(v - baseline_total) for p, v in totals_by_policy.items()}
    trade_count = int(total_trades) if total_trades is not None else len(closed_trades)
    pct_trades_affected = (float(collision_count) / float(trade_count) * 100.0) if trade_count > 0 else 0.0

    pct_pnl_affected: Optional[float]
    if total_net_pnl is None:
        pct_pnl_affected = None
    else:
        denom = abs(float(total_net_pnl))
        if denom <= 0:
            pct_pnl_affected = 0.0
        else:
            pct_pnl_affected = abs(float(baseline_total)) / denom * 100.0

    summary = {
        "collision_count": int(collision_count),
        "baseline_total_pnl_on_collision_trades": float(baseline_total),
        "total_pnl_by_policy_on_collision_trades": {k: float(v) for k, v in totals_by_policy.items()},
        "delta_vs_baseline_by_policy": {k: float(v) for k, v in delta_vs_baseline.items()},
        "percent_of_total_trades_affected": float(pct_trades_affected),
        "percent_of_total_pnl_affected": pct_pnl_affected,
    }
    return sensitivity_rows, summary


def save_collision_sensitivity_csv(path: str, rows: List[Dict[str, Any]]) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fieldnames = [
        "trade_id",
        "symbol",
        "candle_timestamp",
        "policy",
        "assumed_exit",
        "assumed_exit_price",
        "pnl_points",
        "pnl_money",
    ]
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


def save_collision_sensitivity_summary(path: str, summary: Dict[str, Any]) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    return path
