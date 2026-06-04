"""Backtest broker simulator and pending order model."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from core.order_validation import spread_price_to_points
from backtest.collision_logger import classify_collision_type, log_collision_event


def _to_iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if isinstance(dt, datetime):
        return dt.isoformat()
    try:
        return str(dt)
    except Exception:
        return None


COLLISION_POLICY_SL_FIRST = "SL_FIRST"
COLLISION_POLICY_TP_FIRST = "TP_FIRST"
COLLISION_POLICY_OPEN_DISTANCE = "OPEN_DISTANCE"
COLLISION_POLICIES = {
    COLLISION_POLICY_SL_FIRST,
    COLLISION_POLICY_TP_FIRST,
    COLLISION_POLICY_OPEN_DISTANCE,
}
def _normalize_collision_policy(value: Any) -> str:
    raw = str(value or "").strip().upper()
    if raw in COLLISION_POLICIES:
        return raw
    return COLLISION_POLICY_SL_FIRST


@dataclass
class PendingOrder:
    symbol: str
    side: str
    signal_time: datetime
    execute_time: datetime
    signal_entry: float
    signal_sl: float
    signal_tp: float
    rr_ratio: float
    confidence: float
    source_bar_index: int
    signal_key: str
    setup_family_key: str
    setup_type: str
    setup_level_bucket: int
    risk_percent: float = 0.0


def _normalize_setup_type(value: Any) -> str:
    raw = str(value or "GENERIC").strip().upper()
    return raw or "GENERIC"


def _normalize_setup_level_bucket(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _make_setup_family_key(
    *,
    symbol: str,
    side: str,
    setup_type: Any,
    entry_price: Any,
    atr_value: Any,
    bucket_atr_mult: Any,
) -> str:
    sym = str(symbol or "").strip().upper()
    direction = str(side or "").strip().upper()
    setup = _normalize_setup_type(setup_type)
    try:
        entry = float(entry_price)
    except (TypeError, ValueError):
        entry = 0.0
    try:
        atr = abs(float(atr_value))
    except (TypeError, ValueError):
        atr = 0.0
    try:
        bucket_mult = abs(float(bucket_atr_mult))
    except (TypeError, ValueError):
        bucket_mult = 0.25
    if bucket_mult <= 0:
        bucket_mult = 0.25
    bucket_size = atr * bucket_mult
    if bucket_size <= 0:
        bucket_size = max(abs(entry) * 1e-4, 1e-6)
    bucket = int(math.floor(float(entry) / float(bucket_size)))
    return f"{sym}|{direction}|{setup}|{bucket}"


def _resolve_signal_setup_family_key(
    signal: Any,
    *,
    symbol: str,
    side: str,
    setup_type: Any,
    entry_price: Any,
    atr_value: Any,
    bucket_atr_mult: Any,
) -> str:
    explicit = str(getattr(signal, "setup_family_key", "") or "").strip()
    if explicit:
        return explicit
    return _make_setup_family_key(
        symbol=symbol,
        side=side,
        setup_type=setup_type,
        entry_price=entry_price,
        atr_value=atr_value,
        bucket_atr_mult=bucket_atr_mult,
    )


def _position_matches_setup_family(
    position: Dict[str, Any],
    *,
    setup_family_key: str = "",
    signal_key: str = "",
    setup_type: Any = None,
    setup_level_bucket: Any = 0,
) -> bool:
    pos_family = str(position.get("setup_family_key", "") or "").strip()
    cand_family = str(setup_family_key or "").strip()
    if pos_family and cand_family:
        return pos_family == cand_family
    pos_key = str(position.get("signal_key", "") or "").strip()
    cand_key = str(signal_key or "").strip()
    if pos_key and cand_key:
        return pos_key == cand_key
    pos_type = _normalize_setup_type(position.get("setup_type"))
    cand_type = _normalize_setup_type(setup_type)
    pos_bucket = _normalize_setup_level_bucket(position.get("setup_level_bucket"))
    cand_bucket = _normalize_setup_level_bucket(setup_level_bucket)
    return pos_type == cand_type and pos_bucket == cand_bucket


def _pending_order_matches_setup_family(
    order: PendingOrder,
    *,
    setup_family_key: str = "",
    signal_key: str = "",
    setup_type: Any = None,
    setup_level_bucket: Any = 0,
) -> bool:
    return _position_matches_setup_family(
        {
            "setup_family_key": getattr(order, "setup_family_key", ""),
            "signal_key": getattr(order, "signal_key", ""),
            "setup_type": getattr(order, "setup_type", ""),
            "setup_level_bucket": getattr(order, "setup_level_bucket", 0),
        },
        setup_family_key=setup_family_key,
        signal_key=signal_key,
        setup_type=setup_type,
        setup_level_bucket=setup_level_bucket,
    )


def _coerce_positive_float(value: Any, default: float = 0.0) -> float:
    try:
        v = float(value)
        if not math.isfinite(v):
            return float(default)
        return float(v)
    except Exception:
        return float(default)


def _coerce_non_negative_float(value: Any) -> Optional[float]:
    try:
        v = float(value)
        if not math.isfinite(v) or v < 0:
            return None
        return float(v)
    except Exception:
        return None


def _normalize_symbol_cost_map(raw: Any) -> Dict[str, float]:
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, float] = {}
    for k, v in raw.items():
        try:
            sym = str(k or "").strip().upper()
            if not sym:
                continue
            fv = float(v)
            if not math.isfinite(fv):
                continue
            out[sym] = float(fv)
        except Exception:
            continue
    return out


def _resolve_backtest_spread_inputs(
    *,
    symbol: str,
    symbol_meta: Optional[Dict[str, Any]],
    spread_points_default: float = 0.0,
    spread_points_by_symbol: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    info = symbol_meta if isinstance(symbol_meta, dict) else {}
    sym_u = str(symbol or "").strip().upper()
    point = _coerce_non_negative_float(info.get("point"))
    tick_size = _coerce_non_negative_float(info.get("tick_size"))
    unit = point if point is not None and point > 0 else tick_size
    cfg_map = spread_points_by_symbol if isinstance(spread_points_by_symbol, dict) else {}

    if sym_u and sym_u in cfg_map:
        points = _coerce_non_negative_float(cfg_map.get(sym_u))
        if points is not None:
            spread_price = float(points * unit) if unit is not None and unit > 0 else None
            return {
                "spread_price": spread_price,
                "spread_points": float(points),
                "spread_source": "backtest_symbol_override",
            }

    default_points = _coerce_non_negative_float(spread_points_default)
    if default_points is not None and default_points > 0:
        spread_price = float(default_points * unit) if unit is not None and unit > 0 else None
        return {
            "spread_price": spread_price,
            "spread_points": float(default_points),
            "spread_source": "backtest_default",
        }

    spread_source = str(info.get("spread_source") or "").strip().lower()
    if spread_source == "live_snapshot":
        return {
            "spread_price": None,
            "spread_points": None,
            "spread_source": "ignored_live_snapshot",
        }

    spread_price = _coerce_non_negative_float(info.get("spread_price"))
    spread_points = _coerce_non_negative_float(info.get("spread_points"))
    if spread_points is None and spread_price is not None:
        spread_points = _coerce_non_negative_float(
            spread_price_to_points(
                spread_price,
                point=point,
                tick_size=tick_size,
            )
        )
    if spread_price is None and spread_points is not None and unit is not None and unit > 0:
        spread_price = float(spread_points * unit)
    return {
        "spread_price": spread_price,
        "spread_points": spread_points,
        "spread_source": spread_source or "symbol_info",
    }


def _build_guardian_position_from_open_position(pos: Dict[str, Any]) -> Dict[str, Any]:
    """Map broker open-position payload to trade_guardian input payload."""
    return {
        "symbol": pos.get("symbol"),
        "type": str(pos.get("type", "")).lower(),
        "entry": pos.get("entry_price"),
        "entry_price": pos.get("entry_price"),
        "sl": pos.get("sl"),
        "tp": pos.get("tp"),
        "initial_sl": pos.get("initial_sl"),
        "position_ticket": pos.get("ticket"),
        "volume": pos.get("volume_open"),
        "partial_taken": pos.get("partial_taken", False),
        "entry_time": pos.get("entry_time"),
        "signal_time": pos.get("signal_time"),
        "entry_bar_index": pos.get("entry_bar_index"),
        "_tm_initial_risk": pos.get("_tm_initial_risk"),
        "_tm_last_sl_update_bar": pos.get("_tm_last_sl_update_bar"),
        "_tm_last_trailing_step": pos.get("_tm_last_trailing_step"),
        "_tm_last_sl_update_reason": pos.get("_tm_last_sl_update_reason"),
    }


class BacktestBroker:
    """In-memory broker simulator for backtest execution and accounting."""

    def __init__(
        self,
        symbol_info: Dict[str, Dict[str, Any]],
        initial_balance: float,
        cost_cfg: Optional[Dict[str, Any]] = None,
        collision_policy: str = COLLISION_POLICY_SL_FIRST,
        simulate_bid_ask_fills: bool = True,
        spread_aware_stop_triggers: bool = True,
        gap_exit_at_open: bool = True,
        spread_points_default: float = 0.0,
        spread_points_by_symbol: Optional[Dict[str, float]] = None,
    ):
        self.symbol_info = symbol_info
        self.initial_balance = float(initial_balance)
        self.balance = float(initial_balance)
        self._ticket_seq = 1
        self.open_positions: Dict[str, Dict[str, Any]] = {}
        self.closed_trades: List[Dict[str, Any]] = []
        self.management_events: List[Dict[str, Any]] = []
        self._context_time: Optional[datetime] = None
        self._context_symbol: Optional[str] = None
        self._context_price: Optional[float] = None
        self._context_bar_index: Optional[int] = None
        self._context_high: Optional[float] = None
        self._context_low: Optional[float] = None
        self.max_open_positions_observed = 0
        self._collision_policy = _normalize_collision_policy(collision_policy)
        self._collision_resolved_counts = {"SL": 0, "TP": 0}
        self._simulate_bid_ask_fills = bool(simulate_bid_ask_fills)
        self._spread_aware_stop_triggers = bool(spread_aware_stop_triggers)
        self._gap_exit_at_open = bool(gap_exit_at_open)
        self._gap_exit_counts = {"SL": 0, "TP": 0}
        self._spread_points_default = _coerce_positive_float(spread_points_default, 0.0)
        self._spread_points_by_symbol = _normalize_symbol_cost_map(spread_points_by_symbol)
        ccfg = dict(cost_cfg or {})
        self._commission_per_lot_per_side = _coerce_positive_float(
            ccfg.get("commission_per_lot_per_side"), 0.0
        )
        self._commission_per_lot_per_side_by_symbol = _normalize_symbol_cost_map(
            ccfg.get("commission_per_lot_per_side_by_symbol")
        )
        self._slippage_points = _coerce_positive_float(ccfg.get("slippage_points"), 0.0)
        self._slippage_points_by_symbol = _normalize_symbol_cost_map(
            ccfg.get("slippage_points_by_symbol")
        )
        self._swap_per_lot_per_day_buy = _coerce_positive_float(
            ccfg.get("swap_per_lot_per_day_buy"), 0.0
        )
        self._swap_per_lot_per_day_sell = _coerce_positive_float(
            ccfg.get("swap_per_lot_per_day_sell"), 0.0
        )
        self._swap_per_lot_per_day_buy_by_symbol = _normalize_symbol_cost_map(
            ccfg.get("swap_per_lot_per_day_buy_by_symbol")
        )
        self._swap_per_lot_per_day_sell_by_symbol = _normalize_symbol_cost_map(
            ccfg.get("swap_per_lot_per_day_sell_by_symbol")
        )

    @property
    def collision_policy(self) -> str:
        return str(self._collision_policy)

    @property
    def collision_resolved_to_sl(self) -> int:
        return int(self._collision_resolved_counts.get("SL", 0))

    @property
    def collision_resolved_to_tp(self) -> int:
        return int(self._collision_resolved_counts.get("TP", 0))

    @property
    def gap_exit_stop_loss_count(self) -> int:
        return int(self._gap_exit_counts.get("SL", 0))

    @property
    def gap_exit_take_profit_count(self) -> int:
        return int(self._gap_exit_counts.get("TP", 0))

    def get_backtest_spread_inputs(self, symbol: str) -> Dict[str, Any]:
        return _resolve_backtest_spread_inputs(
            symbol=symbol,
            symbol_meta=self.symbol_info.get(symbol, {}) or {},
            spread_points_default=self._spread_points_default,
            spread_points_by_symbol=self._spread_points_by_symbol,
        )

    def _spread_price(self, symbol: str) -> float:
        spread_meta = self.get_backtest_spread_inputs(symbol)
        spread_price = spread_meta.get("spread_price")
        return float(spread_price) if spread_price is not None else 0.0

    def _half_spread(self, symbol: str) -> float:
        return float(self._spread_price(symbol)) * 0.5

    def _entry_fill_price_from_mid(self, *, symbol: str, side: str, mid_open: float) -> float:
        if not self._simulate_bid_ask_fills:
            return float(mid_open)
        hs = self._half_spread(symbol)
        s = str(side or "").strip().upper()
        if s == "BUY":
            return float(mid_open) + hs
        if s == "SELL":
            return float(mid_open) - hs
        return float(mid_open)

    def _mark_exit_price_from_mid(self, *, symbol: str, side: str, mid_price: float) -> float:
        if not self._simulate_bid_ask_fills:
            return float(mid_price)
        hs = self._half_spread(symbol)
        s = str(side or "").strip().upper()
        if s == "BUY":
            return float(mid_price) - hs
        if s == "SELL":
            return float(mid_price) + hs
        return float(mid_price)

    def _trigger_levels_for_mid(
        self,
        *,
        symbol: str,
        side: str,
        sl: Optional[float],
        tp: Optional[float],
    ) -> Tuple[Optional[float], Optional[float]]:
        if (not self._spread_aware_stop_triggers) or ((sl is None) and (tp is None)):
            return (float(sl) if sl is not None else None, float(tp) if tp is not None else None)
        hs = self._half_spread(symbol)
        s = str(side or "").strip().upper()
        sl_mid = float(sl) if sl is not None else None
        tp_mid = float(tp) if tp is not None else None
        if s == "BUY":
            if sl_mid is not None:
                sl_mid = sl_mid + hs
            if tp_mid is not None:
                tp_mid = tp_mid + hs
        elif s == "SELL":
            if sl_mid is not None:
                sl_mid = sl_mid - hs
            if tp_mid is not None:
                tp_mid = tp_mid - hs
        return sl_mid, tp_mid

    def _gap_exit_decision(
        self,
        *,
        symbol: str,
        side: str,
        bar_open_mid: float,
        sl: Optional[float],
        tp: Optional[float],
    ) -> Tuple[bool, Optional[float], Optional[str], Optional[str]]:
        if not self._gap_exit_at_open:
            return False, None, None, None
        if sl is None and tp is None:
            return False, None, None, None
        s = str(side or "").strip().upper()
        open_exec = self._mark_exit_price_from_mid(
            symbol=str(symbol or ""),
            side=s,
            mid_price=float(bar_open_mid),
        )
        sl_val = float(sl) if sl is not None else None
        tp_val = float(tp) if tp is not None else None
        if s == "BUY":
            if sl_val is not None and open_exec <= sl_val:
                return True, float(open_exec), "stop_loss_gap_open", "SL"
            if tp_val is not None and open_exec >= tp_val:
                return True, float(open_exec), "take_profit_gap_open", "TP"
        elif s == "SELL":
            if sl_val is not None and open_exec >= sl_val:
                return True, float(open_exec), "stop_loss_gap_open", "SL"
            if tp_val is not None and open_exec <= tp_val:
                return True, float(open_exec), "take_profit_gap_open", "TP"
        return False, None, None, None

    def _resolve_collision_exit(
        self,
        *,
        side: str,
        sl: Optional[float],
        tp: Optional[float],
        close: float,
        bar_open: Optional[float],
    ) -> Tuple[float, str]:
        sl_val = float(sl) if sl is not None else None
        tp_val = float(tp) if tp is not None else None
        if sl_val is None and tp_val is None:
            return float(close), "sl_and_tp_hit_no_levels"

        policy = self._collision_policy
        chosen: Optional[str] = None
        reason = "sl_and_tp_hit_sl_first"

        if policy == COLLISION_POLICY_TP_FIRST and tp_val is not None:
            chosen = "TP"
            reason = "sl_and_tp_hit_tp_first"
        elif policy == COLLISION_POLICY_OPEN_DISTANCE and sl_val is not None and tp_val is not None:
            if bar_open is None:
                chosen = "SL"
                reason = "sl_and_tp_hit_open_distance_ambiguous_sl_first"
            else:
                d_sl = abs(float(bar_open) - float(sl_val))
                d_tp = abs(float(tp_val) - float(bar_open))
                if abs(d_sl - d_tp) <= 1e-12:
                    chosen = "SL"
                    reason = "sl_and_tp_hit_open_distance_ambiguous_sl_first"
                elif d_tp < d_sl:
                    chosen = "TP"
                    reason = "sl_and_tp_hit_open_distance_tp"
                else:
                    chosen = "SL"
                    reason = "sl_and_tp_hit_open_distance_sl"

        if chosen is None:
            if sl_val is not None:
                chosen = "SL"
                reason = "sl_and_tp_hit_sl_first"
            elif tp_val is not None:
                chosen = "TP"
                reason = "sl_and_tp_hit_tp_fallback"
            else:
                chosen = "SL"
                reason = "sl_and_tp_hit_sl_first"

        self._collision_resolved_counts[chosen] = int(self._collision_resolved_counts.get(chosen, 0)) + 1
        if chosen == "TP":
            return float(tp_val if tp_val is not None else close), reason
        return float(sl_val if sl_val is not None else close), reason

    def _symbol_cost(self, symbol: str, default_value: float, overrides: Dict[str, float]) -> float:
        sym = str(symbol or "").strip().upper()
        if sym in overrides:
            return float(overrides[sym])
        return float(default_value)

    def _value_per_point_per_lot(self, symbol: str) -> float:
        info = self.symbol_info.get(symbol, {})
        tick_value = info.get("tick_value")
        tick_size = info.get("tick_size") or info.get("point")
        point = info.get("point")
        try:
            tv = float(tick_value)
            ts = float(tick_size)
            pt = float(point)
            if ts > 0 and pt > 0 and math.isfinite(tv):
                return float(tv * (pt / ts))
        except Exception:
            pass
        return 0.0

    def _slippage_cost(self, symbol: str, volume: float) -> float:
        points = self._symbol_cost(symbol, self._slippage_points, self._slippage_points_by_symbol)
        if points <= 0:
            return 0.0
        vpp = self._value_per_point_per_lot(symbol)
        if vpp <= 0:
            return 0.0
        return float(points * vpp * max(0.0, float(volume)))

    def _commission_cost(self, symbol: str, volume: float) -> float:
        per_lot = self._symbol_cost(
            symbol,
            self._commission_per_lot_per_side,
            self._commission_per_lot_per_side_by_symbol,
        )
        if per_lot <= 0:
            return 0.0
        return float(per_lot * max(0.0, float(volume)))

    def _swap_per_lot_per_day(self, symbol: str, side: str) -> float:
        s = str(side or "").strip().upper()
        if s == "BUY":
            return self._symbol_cost(
                symbol,
                self._swap_per_lot_per_day_buy,
                self._swap_per_lot_per_day_buy_by_symbol,
            )
        return self._symbol_cost(
            symbol,
            self._swap_per_lot_per_day_sell,
            self._swap_per_lot_per_day_sell_by_symbol,
        )

    def get_account_balance(self) -> float:
        return float(self.balance)

    def get_symbol_info(self, symbol: str) -> Dict[str, Any]:
        return dict(self.symbol_info.get(symbol, {}))

    def get_symbol_point(self, symbol: str) -> Optional[float]:
        info = self.symbol_info.get(symbol, {})
        point = info.get("point")
        return float(point) if point is not None else None

    def get_symbol_tick_value(self, symbol: str) -> Optional[float]:
        info = self.symbol_info.get(symbol, {})
        tick_val = info.get("tick_value")
        return float(tick_val) if tick_val is not None else None

    def normalize_volume(self, symbol: str, raw_volume: float) -> Optional[float]:
        info = self.symbol_info.get(symbol, {})
        if raw_volume is None:
            return None
        vmin = info.get("volume_min")
        vstep = info.get("volume_step")
        vmax = info.get("volume_max")
        try:
            raw = float(raw_volume)
        except Exception:
            return None
        if raw <= 0:
            return None
        if vmin is not None and raw < float(vmin):
            return None
        if vstep is not None and float(vstep) > 0:
            steps = math.floor(raw / float(vstep))
            vol = steps * float(vstep)
        else:
            vol = round(raw, 2)
        if vmin is not None and vol < float(vmin):
            vol = float(vmin)
        if vmax is not None and vol > float(vmax):
            vol = float(vmax)
        if vol <= 0:
            return None
        return float(round(vol, 8))

    def check_open_positions(self, symbol: str) -> bool:
        return any(p["symbol"] == symbol for p in self.open_positions.values())

    def check_open_position_side(self, symbol: str, action: str) -> bool:
        target = str(action).upper()
        return any(
            p["symbol"] == symbol and str(p["type"]).upper() == target
            for p in self.open_positions.values()
        )

    def get_open_positions(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        vals = list(self.open_positions.values())
        if symbol is None:
            return [dict(v) for v in vals]
        return [dict(v) for v in vals if v.get("symbol") == symbol]

    def compute_entry_fill_price(self, symbol: str, side: str, mid_open: float) -> float:
        return self._entry_fill_price_from_mid(symbol=symbol, side=side, mid_open=mid_open)

    def compute_mark_exit_price(self, symbol: str, side: str, mid_price: float) -> float:
        return self._mark_exit_price_from_mid(symbol=symbol, side=side, mid_price=mid_price)

    def modify_position(self, position_ticket: int, sl=None, tp=None, deviation: int = 20, reason: Optional[str] = None) -> Dict[str, Any]:
        _ = deviation
        key = str(position_ticket)
        pos = self.open_positions.get(key)
        if pos is None:
            return {"success": False, "error": "ticket_not_found"}
        old_sl = pos.get("sl")
        old_tp = pos.get("tp")
        new_sl = float(sl) if sl is not None else None
        new_tp = float(tp) if tp is not None else None

        pos["sl"] = new_sl
        pos["tp"] = new_tp
        pos["sltp_modifications"] = int(pos.get("sltp_modifications", 0)) + 1

        side = str(pos.get("type", "")).upper()
        entry = float(pos.get("entry_price"))
        reason_norm = str(reason).strip().upper() if reason is not None else ""
        if old_sl is not None and new_sl is not None:
            if reason_norm == "BE":
                pos["breakeven_applied"] = True
                pos["be_updates_count"] = int(pos.get("be_updates_count", 0)) + 1
            elif reason_norm == "TRAILING":
                pos["trail_updates_count"] = int(pos.get("trail_updates_count", 0)) + 1
            else:
                if side == "BUY":
                    if old_sl < entry <= new_sl:
                        pos["breakeven_applied"] = True
                        pos["be_updates_count"] = int(pos.get("be_updates_count", 0)) + 1
                    elif new_sl > old_sl:
                        pos["trail_updates_count"] = int(pos.get("trail_updates_count", 0)) + 1
                elif side == "SELL":
                    if old_sl > entry >= new_sl:
                        pos["breakeven_applied"] = True
                        pos["be_updates_count"] = int(pos.get("be_updates_count", 0)) + 1
                    elif new_sl < old_sl:
                        pos["trail_updates_count"] = int(pos.get("trail_updates_count", 0)) + 1
        if reason_norm in ("BE", "TRAILING"):
            pos["last_sl_update_reason"] = reason_norm

        self.management_events.append(
            {
                "time": _to_iso(self._context_time),
                "ticket": key,
                "symbol": pos.get("symbol"),
                "event": "modify_position",
                "event_type": (
                    "BREAKEVEN_UPDATE"
                    if reason_norm == "BE"
                    else (
                        "TRAILING_UPDATE"
                        if reason_norm == "TRAILING"
                        else (
                            "TIME_MGMT_PROTECT_UPDATE"
                            if reason_norm == "TIME_MGMT_PROTECT"
                            else "MODIFY_POSITION"
                        )
                    )
                ),
                "reason": reason_norm if reason_norm else None,
                "old_sl": old_sl,
                "new_sl": new_sl,
                "old_tp": old_tp,
                "new_tp": new_tp,
            }
        )
        return {"success": True, "ticket": key}

    def set_bar_context(
        self,
        symbol: str,
        bar_time: datetime,
        close_price: float,
        bar_index: int,
        bar_high: Optional[float] = None,
        bar_low: Optional[float] = None,
    ) -> None:
        self._context_symbol = symbol
        self._context_time = bar_time
        self._context_price = float(close_price)
        self._context_bar_index = int(bar_index)
        self._context_high = float(bar_high) if bar_high is not None else None
        self._context_low = float(bar_low) if bar_low is not None else None

    def open_trade(
        self,
        symbol: str,
        side: str,
        entry_price: float,
        volume: float,
        sl: Optional[float],
        tp: Optional[float],
        signal_time: datetime,
        entry_time: datetime,
        risk_percent: float,
        confidence: float,
        source_bar_index: int,
        entry_bar_index: Optional[int] = None,
        signal_key: str = "",
        setup_family_key: str = "",
        setup_type: str = "GENERIC",
        setup_level_bucket: int = 0,
    ) -> Dict[str, Any]:
        ticket = str(self._ticket_seq)
        self._ticket_seq += 1
        balance_before = float(self.balance)
        risk_amount = balance_before * (float(risk_percent) / 100.0)
        commission_entry = self._commission_cost(symbol, float(volume))
        slippage_entry_cost = self._slippage_cost(symbol, float(volume))
        entry_cost_total = float(commission_entry + slippage_entry_cost)
        if entry_cost_total > 0:
            self.balance = float(self.balance) - float(entry_cost_total)
        pos = {
            "ticket": ticket,
            "symbol": symbol,
            "type": str(side).upper(),
            "entry_price": float(entry_price),
            "volume_initial": float(volume),
            "volume_open": float(volume),
            "sl": float(sl) if sl is not None else None,
            "tp": float(tp) if tp is not None else None,
            "initial_sl": float(sl) if sl is not None else None,
            "initial_tp": float(tp) if tp is not None else None,
            "signal_time": signal_time,
            "entry_time": entry_time,
            "signal_bar_index": int(source_bar_index),
            "entry_bar_index": int(entry_bar_index if entry_bar_index is not None else source_bar_index),
            "confidence_score": float(confidence),
            "signal_key": str(signal_key or ""),
            "setup_family_key": str(setup_family_key or signal_key or ""),
            "setup_type": _normalize_setup_type(setup_type),
            "setup_level_bucket": _normalize_setup_level_bucket(setup_level_bucket),
            "risk_percent": float(risk_percent),
            "risk_amount_at_entry": float(risk_amount),
            "balance_before_entry": balance_before,
            "commission_entry_total": float(commission_entry),
            "slippage_entry_total": float(slippage_entry_cost),
            "entry_cost_total": float(entry_cost_total),
            "sltp_modifications": 0,
            "trail_updates_count": 0,
            "be_updates_count": 0,
            "breakeven_applied": False,
            "partial_taken": False,
            "partial_events": [],
            "close_events": [],
            "mfe_price": 0.0,
            "mae_price": 0.0,
            "last_sl_update_reason": None,
        }
        self.open_positions[ticket] = pos
        self.max_open_positions_observed = max(self.max_open_positions_observed, len(self.open_positions))
        return {"success": True, "ticket": ticket, "position": dict(pos)}

    def _pnl_for_move(self, symbol: str, side: str, entry_price: float, exit_price: float, volume: float) -> float:
        info = self.symbol_info.get(symbol, {})
        tick_value = info.get("tick_value")
        tick_size = info.get("tick_size") or info.get("point")
        if tick_value is None or tick_size is None or float(tick_size) <= 0:
            raw = (float(exit_price) - float(entry_price)) * float(volume)
            return raw if str(side).upper() == "BUY" else -raw
        if str(side).upper() == "BUY":
            move = float(exit_price) - float(entry_price)
        else:
            move = float(entry_price) - float(exit_price)
        ticks = move / float(tick_size)
        return float(ticks) * float(tick_value) * float(volume)

    def close_position(
        self,
        position_ticket: int,
        symbol: str,
        volume: Optional[float] = None,
        position_type: Optional[str] = None,
        deviation: int = 20,
        price: Optional[float] = None,
        close_time: Optional[datetime] = None,
        reason: Optional[str] = None,
        close_bar_index: Optional[int] = None,
    ) -> Dict[str, Any]:
        _ = (deviation, symbol, position_type)
        key = str(position_ticket)
        pos = self.open_positions.get(key)
        if pos is None:
            return {"success": False, "error": "ticket_not_found"}

        close_price = float(price) if price is not None else float(self._context_price if self._context_price is not None else pos["entry_price"])
        when = close_time if close_time is not None else (self._context_time or datetime.now(timezone.utc))
        bar_index = int(close_bar_index) if close_bar_index is not None else int(self._context_bar_index if self._context_bar_index is not None else pos.get("entry_bar_index", 0))

        vol_open = float(pos.get("volume_open", 0.0))
        close_vol = vol_open if volume is None else min(vol_open, max(0.0, float(volume)))
        if close_vol <= 0:
            return {"success": False, "error": "invalid_close_volume"}

        pnl = self._pnl_for_move(
            symbol=pos["symbol"],
            side=pos["type"],
            entry_price=float(pos["entry_price"]),
            exit_price=close_price,
            volume=close_vol,
        )
        gross_pnl = float(pnl)
        close_commission = self._commission_cost(str(pos.get("symbol") or ""), close_vol)
        close_slippage_cost = self._slippage_cost(str(pos.get("symbol") or ""), close_vol)
        entry_time = pos.get("entry_time")
        days_held = 0
        if isinstance(entry_time, datetime) and isinstance(when, datetime):
            try:
                days_held = max(0, (when.date() - entry_time.date()).days)
            except Exception:
                days_held = 0
        swap_per_lot = self._swap_per_lot_per_day(str(pos.get("symbol") or ""), str(pos.get("type") or ""))
        swap_cost = float(swap_per_lot * float(close_vol) * float(days_held))
        net_close_pnl = float(gross_pnl - close_commission - close_slippage_cost - swap_cost)
        self.balance = float(self.balance) + float(net_close_pnl)

        close_reason = reason
        if close_reason is None:
            close_reason = "partial_close" if close_vol < vol_open else "manual_close"
        evt = {
            "time": when,
            "price": close_price,
            "volume": close_vol,
            "gross_pnl": gross_pnl,
            "commission": float(close_commission),
            "slippage_cost": float(close_slippage_cost),
            "swap_cost": float(swap_cost),
            "pnl": float(net_close_pnl),
            "reason": close_reason,
            "bar_index": bar_index,
        }
        pos["close_events"].append(evt)
        pos["volume_open"] = vol_open - close_vol

        if pos["volume_open"] > 1e-12:
            pos["partial_taken"] = True
            pos["partial_events"].append(dict(evt))
            return {
                "success": True,
                "partial": True,
                "ticket": key,
                "closed_volume": close_vol,
                "gross_pnl": gross_pnl,
                "pnl": float(net_close_pnl),
            }

        all_events = list(pos.get("close_events", []))
        volume_closed_total = sum(float(e.get("volume", 0.0)) for e in all_events)
        gross_pnl_total = sum(float(e.get("gross_pnl", e.get("pnl", 0.0)) or 0.0) for e in all_events)
        close_commission_total = sum(float(e.get("commission", 0.0) or 0.0) for e in all_events)
        close_slippage_total = sum(float(e.get("slippage_cost", 0.0) or 0.0) for e in all_events)
        swap_total = sum(float(e.get("swap_cost", 0.0) or 0.0) for e in all_events)
        commission_total = float(pos.get("commission_entry_total", 0.0) or 0.0) + close_commission_total
        slippage_total = float(pos.get("slippage_entry_total", 0.0) or 0.0) + close_slippage_total
        total_costs = float(commission_total + slippage_total + swap_total)
        pnl_total = float(gross_pnl_total - total_costs)
        exit_event = all_events[-1] if all_events else evt
        entry_time = pos.get("entry_time")
        exit_time = exit_event.get("time")
        if isinstance(entry_time, datetime) and isinstance(exit_time, datetime):
            duration_hours = (exit_time - entry_time).total_seconds() / 3600.0
        else:
            duration_hours = 0.0
        duration_bars = int(exit_event.get("bar_index", 0)) - int(pos.get("entry_bar_index", 0))

        risk_amount = float(pos.get("risk_amount_at_entry", 0.0) or 0.0)
        rr_realized = (pnl_total / risk_amount) if risk_amount > 0 else None

        final = {
            "ticket": key,
            "symbol": pos["symbol"],
            "side": pos["type"],
            "signal_time": pos.get("signal_time"),
            "entry_time": pos.get("entry_time"),
            "exit_time": exit_time,
            "entry_price": float(pos.get("entry_price")),
            "exit_price": float(exit_event.get("price")),
            "initial_sl": pos.get("initial_sl"),
            "initial_tp": pos.get("initial_tp"),
            "final_sl": pos.get("sl"),
            "final_tp": pos.get("tp"),
            "risk_percent": float(pos.get("risk_percent", 0.0) or 0.0),
            "risk_amount_at_entry": risk_amount,
            "balance_before_entry": float(pos.get("balance_before_entry", 0.0) or 0.0),
            "balance_after_close": float(self.balance),
            "volume_initial": float(pos.get("volume_initial", 0.0) or 0.0),
            "volume_closed_total": float(volume_closed_total),
            "commission_total": float(commission_total),
            "slippage_total": float(slippage_total),
            "swap_total": float(swap_total),
            "total_costs": float(total_costs),
            "partial_events_count": int(len(pos.get("partial_events", []))),
            "partial_events": pos.get("partial_events", []),
            "close_events": all_events,
            "trail_updates_count": int(pos.get("trail_updates_count", 0) or 0),
            "be_updates_count": int(pos.get("be_updates_count", 0) or 0),
            "sltp_modifications": int(pos.get("sltp_modifications", 0) or 0),
            "breakeven_applied": bool(pos.get("breakeven_applied", False)),
            "last_sl_update_reason": pos.get("last_sl_update_reason"),
            "confidence_score": float(pos.get("confidence_score", 0.0) or 0.0),
            "gross_pnl": float(gross_pnl_total),
            "net_pnl": float(pnl_total),
            "exit_reason": str(exit_event.get("reason")),
            "duration_hours": float(duration_hours),
            "duration_bars": int(duration_bars),
            "entry_bar_index": int(pos.get("entry_bar_index", 0)),
            "exit_bar_index": int(exit_event.get("bar_index", 0)),
            "mfe_price": float(pos.get("mfe_price", 0.0) or 0.0),
            "mae_price": float(pos.get("mae_price", 0.0) or 0.0),
            "rr_realized": float(rr_realized) if rr_realized is not None else None,
        }
        reason_norm = str(exit_event.get("reason") or "").strip().lower()
        collision_detected = reason_norm.startswith("sl_and_tp_hit_")
        context_matches_trade = bool(self._context_symbol == pos.get("symbol") and self._context_time == exit_time)
        candle_high = self._context_high if context_matches_trade else None
        candle_low = self._context_low if context_matches_trade else None
        collision_type = classify_collision_type(
            direction=str(pos.get("type", "")),
            sl=pos.get("sl"),
            tp=pos.get("tp"),
            candle_high=candle_high,
            candle_low=candle_low,
            collision_detected=collision_detected,
        )
        log_collision_event(
            trade_id=key,
            symbol=str(pos.get("symbol", "")),
            candle_timestamp=_to_iso(exit_time),
            entry_price=pos.get("entry_price"),
            sl_price=pos.get("sl"),
            tp_price=pos.get("tp"),
            candle_high=candle_high,
            candle_low=candle_low,
            collision_detected=collision_detected,
            collision_type=collision_type,
        )
        self.closed_trades.append(final)
        self.open_positions.pop(key, None)
        return {
            "success": True,
            "partial": False,
            "ticket": key,
            "closed_volume": close_vol,
            "gross_pnl": float(gross_pnl_total),
            "pnl": float(pnl_total),
        }

    def process_bar(self, symbol: str, bar: pd.Series, bar_time: datetime, bar_index: int) -> None:
        open_price = float(bar["open"])
        high = float(bar["high"])
        low = float(bar["low"])
        close = float(bar["close"])
        self.set_bar_context(
            symbol=symbol,
            bar_time=bar_time,
            close_price=close,
            bar_index=bar_index,
            bar_high=high,
            bar_low=low,
        )

        tickets = [k for k, p in self.open_positions.items() if p.get("symbol") == symbol]
        for ticket in tickets:
            pos = self.open_positions.get(ticket)
            if pos is None:
                continue
            side = str(pos.get("type", "")).upper()
            entry = float(pos.get("entry_price"))
            sl = pos.get("sl")
            tp = pos.get("tp")
            gap_hit, gap_exit_price, gap_reason, gap_kind = self._gap_exit_decision(
                symbol=symbol,
                side=side,
                bar_open_mid=open_price,
                sl=sl,
                tp=tp,
            )
            if gap_hit and gap_exit_price is not None and gap_reason is not None:
                if gap_kind in ("SL", "TP"):
                    self._gap_exit_counts[str(gap_kind)] = int(self._gap_exit_counts.get(str(gap_kind), 0)) + 1
                self.close_position(
                    position_ticket=int(ticket),
                    symbol=symbol,
                    volume=None,
                    price=float(gap_exit_price),
                    close_time=bar_time,
                    reason=str(gap_reason),
                    close_bar_index=bar_index,
                )
                continue
            if side == "BUY":
                high_exec = self._mark_exit_price_from_mid(symbol=symbol, side=side, mid_price=high)
                low_exec = self._mark_exit_price_from_mid(symbol=symbol, side=side, mid_price=low)
                favorable = max(0.0, high_exec - entry)
                adverse = max(0.0, entry - low_exec)
            else:
                low_exec = self._mark_exit_price_from_mid(symbol=symbol, side=side, mid_price=low)
                high_exec = self._mark_exit_price_from_mid(symbol=symbol, side=side, mid_price=high)
                favorable = max(0.0, entry - low_exec)
                adverse = max(0.0, high_exec - entry)
            pos["mfe_price"] = max(float(pos.get("mfe_price", 0.0) or 0.0), favorable)
            pos["mae_price"] = max(float(pos.get("mae_price", 0.0) or 0.0), adverse)

            trig_sl, trig_tp = self._trigger_levels_for_mid(symbol=symbol, side=side, sl=sl, tp=tp)
            sl_hit = False
            tp_hit = False
            if side == "BUY":
                if trig_sl is not None and low <= float(trig_sl):
                    sl_hit = True
                if trig_tp is not None and high >= float(trig_tp):
                    tp_hit = True
            else:
                if trig_sl is not None and high >= float(trig_sl):
                    sl_hit = True
                if trig_tp is not None and low <= float(trig_tp):
                    tp_hit = True

            if not sl_hit and not tp_hit:
                continue
            if sl_hit and tp_hit:
                exit_price, reason = self._resolve_collision_exit(
                    side=side,
                    sl=sl,
                    tp=tp,
                    close=close,
                    bar_open=open_price,
                )
            elif sl_hit:
                exit_price = float(sl) if sl is not None else close
                reason = "stop_loss"
            else:
                exit_price = float(tp) if tp is not None else close
                reason = "take_profit"
            self.close_position(
                position_ticket=int(ticket),
                symbol=symbol,
                volume=None,
                price=exit_price,
                close_time=bar_time,
                reason=reason,
                close_bar_index=bar_index,
            )

    def mark_to_market_equity(self, last_prices: Dict[str, float]) -> float:
        equity = float(self.balance)
        for pos in self.open_positions.values():
            sym = pos.get("symbol")
            if sym not in last_prices:
                continue
            mark = self._mark_exit_price_from_mid(
                symbol=str(sym or ""),
                side=str(pos.get("type", "")),
                mid_price=float(last_prices[sym]),
            )
            pnl = self._pnl_for_move(
                symbol=sym,
                side=str(pos.get("type", "")),
                entry_price=float(pos.get("entry_price")),
                exit_price=mark,
                volume=float(pos.get("volume_open", 0.0) or 0.0),
            )
            equity += float(pnl)
        return float(equity)
