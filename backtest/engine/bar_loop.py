"""Bar-by-bar backtest simulation loop."""
from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from backtest.engine.backtest_helpers import (
    compute_actual_risk_amount,
    position_unrealized_r_at_price,
    resolve_pip_size,
    to_iso,
)
from backtest.engine.broker import (
    PendingOrder,
    _build_guardian_position_from_open_position,
    _make_setup_family_key,
    _pending_order_matches_setup_family,
    _position_matches_setup_family,
    _resolve_signal_setup_family_key,
)
from backtest.engine.metrics import _bundle_runtime_atr, _bundle_runtime_regime
from backtest.engine.blueprint_stats import accumulate_blueprint_stage_profile
from backtest.engine.runtime_config import build_runtime_cfg_for_symbol
from backtest.engine.sim_env import BacktestSimEnv
from backtest.engine.timeline import bars_at_time
from core.colored_logger import emit_signal_event
from core.exception_hygiene import record_exception
from core.order_validation import (
    MODIFY_REJECTED_AFTER_FILL,
    SPREAD_FLOOR_ADJUSTED,
    reanchor_levels_to_fill,
    resolve_max_spread_points,
    spread_price_to_points,
    validate_levels,
    validate_levels_relative_to_fill,
    validate_rr_floor,
    widen_levels_for_spread_floor,
)
from core.portfolio_risk import (
    PORTFOLIO_RISK_OK,
    bump_portfolio_risk_reject_stats,
    evaluate_portfolio_risk,
)
from core.position_sizing import (
    MIN_VOLUME_EXCEEDS_RISK_CAP,
    ROUNDED_TO_MIN_VOLUME,
    VOLUME_BELOW_MIN,
    compute_volume,
)
from core.regime_gate import bump_regime_gate_reject_stats, evaluate_regime_gate
from core.signal_dedup import (
    apply_signal_dedup,
    atr_from_frame,
    get_setup_invalidation_reason,
    make_signal_key,
    serialize_signal_key,
)
from core.strategy_blueprint.runtime_bridge import (
    generate_runtime_signals,
    signal_effective_risk_percent,
    slice_frames_to_time,
    snapshot_blueprint_diagnostics,
)
from core.strategy_blueprint.telemetry import build_candle_audit_row, build_stage_trace_rows
from core.volatility_analyzer import analyze_volatility
from execution_layer.trade_guardian import manage_open_positions


def run_bar_simulation(env: BacktestSimEnv) -> None:
    def _runtime_cfg_for_symbol(symbol: str) -> Dict[str, Any]:
        return build_runtime_cfg_for_symbol(env, symbol)

    for bar_time in env.timeline:
        bars = bars_at_time(env.time_index, bar_time)
        for symbol, idx in bars:
            bundle = env.symbol_frames[symbol]
            df = bundle["df_entry"]
            bar = df.iloc[idx]
            sym_runtime_cfg = build_runtime_cfg_for_symbol(env, symbol)
            cfg_symbol = sym_runtime_cfg["cfg_symbol"]
            strategy_cfg_symbol = sym_runtime_cfg["strategy_cfg_symbol"]
            risk_cfg_symbol = sym_runtime_cfg["risk_cfg_symbol"]
            dedup_enabled_symbol = bool(sym_runtime_cfg["dedup_enabled_symbol"])
            dedup_cooldown_bars_symbol = int(sym_runtime_cfg["dedup_cooldown_bars_symbol"])
            max_same_symbol_side_positions = int(sym_runtime_cfg["max_same_symbol_side_positions"])
            max_pending_same_symbol_side_orders = int(sym_runtime_cfg["max_pending_same_symbol_side_orders"])
            scale_in_min_confidence = float(sym_runtime_cfg["scale_in_min_confidence"])
            scale_in_min_bars_since_last_entry = int(sym_runtime_cfg["scale_in_min_bars_since_last_entry"])
            scale_in_require_existing_profit = bool(sym_runtime_cfg["scale_in_require_existing_profit"])
            scale_in_min_unrealized_r = float(sym_runtime_cfg["scale_in_min_unrealized_r"])
            dedup_bucket_atr_mult_symbol = float(sym_runtime_cfg["dedup_bucket_atr_mult_symbol"])
            setup_invalidation_enabled_symbol = bool(sym_runtime_cfg["setup_invalidation_enabled_symbol"])
            setup_invalidation_move_atr_mult_symbol = float(
                sym_runtime_cfg["setup_invalidation_move_atr_mult_symbol"]
            )
            setup_invalidation_apply_market_symbol = bool(
                sym_runtime_cfg["setup_invalidation_apply_market_symbol"]
            )
            rr_quality_guard_enabled_symbol = bool(sym_runtime_cfg["rr_quality_guard_enabled_symbol"])
            min_rr_quality_floor_symbol = float(sym_runtime_cfg["min_rr_quality_floor_symbol"])
            max_lot_cap_cfg_symbol = float(sym_runtime_cfg["max_lot_cap_cfg_symbol"])
            min_volume_policy_cfg_symbol = str(sym_runtime_cfg["min_volume_policy_cfg_symbol"])
            max_risk_mult_rounding_cfg_symbol = float(sym_runtime_cfg["max_risk_mult_rounding_cfg_symbol"])
            max_spread_cfg_symbol = float(sym_runtime_cfg["max_spread_cfg_symbol"])
            min_sl_spread_ratio_cfg_symbol = float(sym_runtime_cfg["min_sl_spread_ratio_cfg_symbol"])
            auto_adjust_sl_for_spread_cfg_symbol = bool(sym_runtime_cfg["auto_adjust_sl_for_spread_cfg_symbol"])
            atr_window_symbol = int(sym_runtime_cfg["atr_window_symbol"])
            risk_percent_symbol = float(sym_runtime_cfg["risk_percent_symbol"])
            bar_open_mid = float(bar["open"])
            atr_for_setup_invalidation = _bundle_runtime_atr(bundle, idx, period=atr_window_symbol)
            trend_state_now = str(bar.get("trend_state", "NEUTRAL")).strip().upper()
            due = [o for o in env.pending_orders if o.symbol == symbol and o.execute_time == bar_time]
            if not due:
                continue
            for order in due:
                side = order.side.upper()
                open_price = env.broker.compute_entry_fill_price(symbol=symbol, side=side, mid_open=bar_open_mid)
                reason_codes: List[str] = []
                post_fill_reanchor_applied = False
                inv_reason = get_setup_invalidation_reason(
                    direction=side,
                    setup_entry=float(order.signal_entry),
                current_price=float(open_price),
                atr_value=float(atr_for_setup_invalidation),
                max_move_atr_mult=float(setup_invalidation_move_atr_mult_symbol),
                trend_state=trend_state_now,
                enabled=bool(setup_invalidation_enabled_symbol and setup_invalidation_apply_market_symbol),
            )
                if inv_reason:
                    env.runtime_stats["setups_invalidated_count"] += 1
                    inv_hist = env.runtime_stats.get("invalidation_reasons", {})
                    inv_hist[str(inv_reason)] = int(inv_hist.get(str(inv_reason), 0)) + 1
                    env.runtime_stats["invalidation_reasons"] = inv_hist
                    env.broker.management_events.append(
                        {
                            "time": to_iso(bar_time),
                            "symbol": symbol,
                            "event": "SETUP_INVALIDATED",
                            "event_type": "SETUP_INVALIDATED",
                            "reason": str(inv_reason),
                            "key": str(order.signal_key),
                            "cooldown_remaining": 0,
                            "direction": side,
                            "signal_time": to_iso(order.signal_time),
                            "execute_time": to_iso(order.execute_time),
                        }
                    )
                    continue
                if len(env.broker.open_positions) >= env.max_open_trades:
                    env.runtime_stats["orders_skipped_max_open"] += 1
                    continue
                open_same_side_positions = [
                    _p
                    for _p in list(env.broker.open_positions.values())
                    if str(_p.get("symbol", "")) == str(symbol) and str(_p.get("type", "")).upper() == str(side).upper()
                ]
                same_family_positions = [
                    _p
                    for _p in open_same_side_positions
                    if _position_matches_setup_family(
                        _p,
                        setup_family_key=str(getattr(order, "setup_family_key", "") or ""),
                        signal_key=str(order.signal_key),
                        setup_type=order.setup_type,
                        setup_level_bucket=order.setup_level_bucket,
                    )
                ]
                open_same_side_count = len(same_family_positions)
                if open_same_side_count >= int(max_same_symbol_side_positions):
                    env.runtime_stats["orders_skipped_duplicate_open"] += 1
                    dup_hist = env.runtime_stats.get("orders_skipped_duplicate_open_reasons", {})
                    dup_hist["OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT"] = int(
                        dup_hist.get("OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT", 0)
                    ) + 1
                    env.runtime_stats["orders_skipped_duplicate_open_reasons"] = dup_hist
                    dup_sym = env.runtime_stats.get("orders_skipped_duplicate_open_by_symbol", {})
                    dup_sym[str(symbol)] = int(dup_sym.get(str(symbol), 0) or 0) + 1
                    env.runtime_stats["orders_skipped_duplicate_open_by_symbol"] = dup_sym
                    env.broker.management_events.append(
                        {
                            "time": to_iso(bar_time),
                            "symbol": symbol,
                            "event": "ORDER_BLOCK",
                            "event_type": "ORDER_BLOCK",
                            "reason": "OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT",
                            "direction": side,
                            "detail": json.dumps(
                                {
                                    "open_same_family_count": int(open_same_side_count),
                                    "limit": int(max_same_symbol_side_positions),
                                    "signal_key": str(order.signal_key),
                                    "setup_type": str(order.setup_type),
                                    "setup_level_bucket": int(order.setup_level_bucket),
                                },
                                ensure_ascii=False,
                            ),
                        }
                    )
                    continue
                if open_same_side_count > 0 and int(max_same_symbol_side_positions) > 1:
                    if bool(scale_in_require_existing_profit):
                        best_unrealized_r: Optional[float] = None
                        for _p in same_family_positions:
                            r_now = position_unrealized_r_at_price(_p, float(open_price))
                            if r_now is None:
                                continue
                            best_unrealized_r = r_now if best_unrealized_r is None else max(best_unrealized_r, r_now)
                        if best_unrealized_r is None or float(best_unrealized_r) < float(scale_in_min_unrealized_r):
                            env.runtime_stats["orders_skipped_duplicate_open"] += 1
                            dup_hist = env.runtime_stats.get("orders_skipped_duplicate_open_reasons", {})
                            dup_hist["OPEN_POSITION_SCALEIN_NOT_IN_PROFIT"] = int(
                                dup_hist.get("OPEN_POSITION_SCALEIN_NOT_IN_PROFIT", 0)
                            ) + 1
                            env.runtime_stats["orders_skipped_duplicate_open_reasons"] = dup_hist
                            dup_sym = env.runtime_stats.get("orders_skipped_duplicate_open_by_symbol", {})
                            dup_sym[str(symbol)] = int(dup_sym.get(str(symbol), 0) or 0) + 1
                            env.runtime_stats["orders_skipped_duplicate_open_by_symbol"] = dup_sym
                            continue
                    order_conf = float(getattr(order, "confidence", 0.0) or 0.0)
                    if order_conf < float(scale_in_min_confidence):
                        env.runtime_stats["orders_skipped_duplicate_open"] += 1
                        dup_hist = env.runtime_stats.get("orders_skipped_duplicate_open_reasons", {})
                        dup_hist["OPEN_POSITION_SCALEIN_LOW_CONFIDENCE"] = int(
                            dup_hist.get("OPEN_POSITION_SCALEIN_LOW_CONFIDENCE", 0)
                        ) + 1
                        env.runtime_stats["orders_skipped_duplicate_open_reasons"] = dup_hist
                        dup_sym = env.runtime_stats.get("orders_skipped_duplicate_open_by_symbol", {})
                        dup_sym[str(symbol)] = int(dup_sym.get(str(symbol), 0) or 0) + 1
                        env.runtime_stats["orders_skipped_duplicate_open_by_symbol"] = dup_sym
                        continue
                    latest_entry_bar_index: Optional[int] = None
                    for _p in same_family_positions:
                        try:
                            eb = int(_p.get("entry_bar_index"))
                        except (TypeError, ValueError):
                            continue
                        latest_entry_bar_index = eb if latest_entry_bar_index is None else max(latest_entry_bar_index, eb)
                    source_idx = None
                    try:
                        source_idx = int(getattr(order, "source_bar_index", None))
                    except (TypeError, ValueError):
                        source_idx = None
                    if (
                        latest_entry_bar_index is not None
                        and source_idx is not None
                        and int(scale_in_min_bars_since_last_entry) > 0
                        and (int(source_idx) - int(latest_entry_bar_index)) < int(scale_in_min_bars_since_last_entry)
                    ):
                        env.runtime_stats["orders_skipped_duplicate_open"] += 1
                        dup_hist = env.runtime_stats.get("orders_skipped_duplicate_open_reasons", {})
                        dup_hist["OPEN_POSITION_SCALEIN_COOLDOWN"] = int(
                            dup_hist.get("OPEN_POSITION_SCALEIN_COOLDOWN", 0)
                        ) + 1
                        env.runtime_stats["orders_skipped_duplicate_open_reasons"] = dup_hist
                        dup_sym = env.runtime_stats.get("orders_skipped_duplicate_open_by_symbol", {})
                        dup_sym[str(symbol)] = int(dup_sym.get(str(symbol), 0) or 0) + 1
                        env.runtime_stats["orders_skipped_duplicate_open_by_symbol"] = dup_sym
                        continue
                pending_for_risk = [o for o in env.pending_orders if o is not order]
                pr_ok, pr_reason, pr_ctx = evaluate_portfolio_risk(
                    candidate_symbol=symbol,
                    candidate_direction=side,
                    candidate_risk_percent=float(
                        getattr(order, "risk_percent", env.risk_percent) or env.risk_percent
                    ),
                    open_positions=list(env.broker.open_positions.values()),
                    pending_orders=pending_for_risk,
                    risk_cfg=risk_cfg_symbol,
                )
                if not pr_ok:
                    env.runtime_stats["orders_skipped_portfolio_risk"] = int(
                        env.runtime_stats.get("orders_skipped_portfolio_risk", 0)
                    ) + 1
                    bump_portfolio_risk_reject_stats(env.runtime_stats, pr_reason, symbol)
                    env.broker.management_events.append(
                        {
                            "time": to_iso(bar_time),
                            "symbol": symbol,
                            "event": "PORTFOLIO_RISK_BLOCK",
                            "event_type": "PORTFOLIO_RISK_BLOCK",
                            "reason": str(pr_reason),
                            "direction": side,
                            "signal_time": to_iso(order.signal_time),
                            "execute_time": to_iso(order.execute_time),
                            "detail": json.dumps(pr_ctx, ensure_ascii=False),
                        }
                    )
                    continue

                sl = float(order.signal_sl)
                rr = float(order.rr_ratio) if order.rr_ratio and order.rr_ratio > 0 else 2.0
                sym_meta = env.broker.get_symbol_info(symbol) or {}
                tick_size = sym_meta.get("tick_size") or sym_meta.get("point")
                point = sym_meta.get("point")
                try:
                    min_stop_points_cfg = int(risk_cfg_symbol.get("min_stop_points", 10))
                except Exception:
                    min_stop_points_cfg = 10
                try:
                    cfg_min_stop_price = (float(point) * float(min_stop_points_cfg)) if point is not None else None
                except Exception:
                    cfg_min_stop_price = None
                broker_stop_price = sym_meta.get("stops_level_price")
                freeze_level_price = sym_meta.get("freeze_level_price")
                spread_meta = env.broker.get_backtest_spread_inputs(symbol)
                spread_price = spread_meta.get("spread_price")
                spread_points = spread_meta.get("spread_points")
                max_spread_points_cfg = resolve_max_spread_points(
                    symbol,
                    risk_cfg_symbol,
                    point=point,
                    tick_size=tick_size,
                )
                min_stop_distance = None
                if cfg_min_stop_price is not None and broker_stop_price is not None:
                    min_stop_distance = max(float(cfg_min_stop_price), float(broker_stop_price))
                elif cfg_min_stop_price is not None:
                    min_stop_distance = float(cfg_min_stop_price)
                elif broker_stop_price is not None:
                    min_stop_distance = float(broker_stop_price)
                if abs(float(open_price) - float(order.signal_entry)) > max(1e-8, abs(float(order.signal_entry)) * 1e-7):
                    env.runtime_stats["post_fill_reanchor_count"] = int(env.runtime_stats.get("post_fill_reanchor_count", 0)) + 1
                re_sl, re_tp = reanchor_levels_to_fill(
                    side,
                    signal_entry=float(order.signal_entry),
                    signal_sl=float(order.signal_sl),
                    signal_tp=float(order.signal_tp),
                    fill_price=float(open_price),
                )
                if re_sl is not None and re_tp is not None:
                    tol = max(1e-8, abs(float(order.signal_entry)) * 1e-7)
                    if abs(float(re_sl) - float(order.signal_sl)) > tol or abs(float(re_tp) - float(order.signal_tp)) > tol:
                        post_fill_reanchor_applied = True
                        reason_codes.append("POST_FILL_REANCHORED")
                        env.broker.management_events.append(
                            {
                                "time": to_iso(bar_time),
                                "symbol": symbol,
                                "event": "POST_FILL_LEVELS_MODIFIED",
                                "event_type": "POST_FILL_LEVELS_MODIFIED",
                                "reason_code": "POST_FILL_REANCHORED",
                                "direction": side,
                                "signal_entry": float(order.signal_entry),
                                "fill_price_open": float(open_price),
                                "sl": float(re_sl),
                                "tp": float(re_tp),
                            }
                        )
                    sl = float(re_sl)
                    tp = float(re_tp)
                elif side == "BUY":
                    risk_dist = abs(open_price - sl)
                    tp = open_price + (risk_dist * rr)
                else:
                    risk_dist = abs(sl - open_price)
                    tp = open_price - (risk_dist * rr)

                is_levels_ok, levels_reason, norm_sl, norm_tp = validate_levels(
                    symbol=symbol,
                    direction=side,
                    entry_price=open_price,
                    sl=sl,
                    tp=tp,
                    spread=spread_price,
                    spread_points=spread_points,
                    tick_size=tick_size,
                    min_stop_distance=min_stop_distance,
                    freeze_level=freeze_level_price,
                    max_spread=max_spread_cfg_symbol if (max_spread_cfg_symbol > 0 and (max_spread_points_cfg is None or max_spread_points_cfg <= 0)) else None,
                    max_spread_points=max_spread_points_cfg,
                    min_sl_spread_ratio=min_sl_spread_ratio_cfg_symbol if min_sl_spread_ratio_cfg_symbol > 0 else None,
                )
                if not is_levels_ok:
                    if (
                        auto_adjust_sl_for_spread_cfg_symbol
                        and str(levels_reason) == "SL_TOO_CLOSE_FOR_SPREAD"
                        and min_sl_spread_ratio_cfg_symbol > 0
                    ):
                        adj_sl, adj_tp, _ = widen_levels_for_spread_floor(
                            direction=side,
                            entry_price=float(open_price),
                            sl=float(sl),
                            tp=float(tp),
                            spread=spread_price,
                            min_sl_spread_ratio=min_sl_spread_ratio_cfg_symbol,
                            tick_size=tick_size,
                        )
                        if adj_sl is not None and adj_tp is not None:
                            adj_ok, adj_reason, adj_norm_sl, adj_norm_tp = validate_levels(
                                symbol=symbol,
                                direction=side,
                                entry_price=open_price,
                                sl=float(adj_sl),
                                tp=float(adj_tp),
                                spread=spread_price,
                                spread_points=spread_points,
                                tick_size=tick_size,
                                min_stop_distance=min_stop_distance,
                                freeze_level=freeze_level_price,
                                max_spread=max_spread_cfg_symbol if (max_spread_cfg_symbol > 0 and (max_spread_points_cfg is None or max_spread_points_cfg <= 0)) else None,
                                max_spread_points=max_spread_points_cfg,
                                min_sl_spread_ratio=min_sl_spread_ratio_cfg_symbol if min_sl_spread_ratio_cfg_symbol > 0 else None,
                            )
                            if adj_ok:
                                is_levels_ok = True
                                levels_reason = SPREAD_FLOOR_ADJUSTED
                                norm_sl = adj_norm_sl if adj_norm_sl is not None else float(adj_sl)
                                norm_tp = adj_norm_tp if adj_norm_tp is not None else float(adj_tp)
                                env.runtime_stats["orders_auto_adjusted_spread_floor"] = int(
                                    env.runtime_stats.get("orders_auto_adjusted_spread_floor", 0) or 0
                                ) + 1
                                reason_codes.append(SPREAD_FLOOR_ADJUSTED)
                                env.broker.management_events.append(
                                    {
                                        "time": to_iso(bar_time),
                                        "symbol": symbol,
                                        "event": "LEVELS_SPREAD_FLOOR_ADJUSTED",
                                        "event_type": "LEVELS_SPREAD_FLOOR_ADJUSTED",
                                        "reason_code": SPREAD_FLOOR_ADJUSTED,
                                        "direction": side,
                                        "signal_entry": float(order.signal_entry),
                                        "fill_price_open": float(open_price),
                                        "sl": float(norm_sl),
                                        "tp": float(norm_tp),
                                    }
                                )
                            else:
                                levels_reason = str(adj_reason)
                    if not is_levels_ok:
                        env.runtime_stats["orders_skipped_invalid_levels"] += 1
                        hist = env.runtime_stats.get("invalid_levels_reasons", {})
                        hist[str(levels_reason)] = int(hist.get(str(levels_reason), 0)) + 1
                        env.runtime_stats["invalid_levels_reasons"] = hist
                        if env.signal_log_enabled:
                            emit_signal_event(
                                logging.getLogger(__name__),
                                level=env.signal_log_level,
                                event="SIGNAL_REJECTED",
                                symbol=symbol,
                                direction=side,
                                message=(
                                    f"event=SIGNAL_REJECTED | symbol={symbol} | direction={side} | "
                                    f"tf={env.primary_timeframe} | reason=INVALID_LEVELS_{levels_reason}"
                                ),
                                extra={"signal_reason": f"INVALID_LEVELS_{levels_reason}", "signal_tf": str(env.primary_timeframe)},
                            )
                        if str(levels_reason) == "SPREAD_TOO_HIGH":
                            env.runtime_stats["spread_rejects_count"] = int(env.runtime_stats.get("spread_rejects_count", 0)) + 1
                            sp_hist = env.runtime_stats.get("spread_rejects_by_symbol", {})
                            sp_hist[str(symbol)] = int(sp_hist.get(str(symbol), 0)) + 1
                            env.runtime_stats["spread_rejects_by_symbol"] = sp_hist
                        continue
                sl = float(norm_sl) if norm_sl is not None else sl
                tp = float(norm_tp) if norm_tp is not None else tp
                side_ok, side_reason = validate_levels_relative_to_fill(side, open_price, sl, tp)
                if not side_ok:
                    env.runtime_stats["post_fill_invalid_levels_count"] = int(env.runtime_stats.get("post_fill_invalid_levels_count", 0)) + 1
                    env.broker.management_events.append(
                        {
                            "time": to_iso(bar_time),
                            "symbol": symbol,
                            "event": "POST_FILL_LEVELS_INVALID",
                            "event_type": "POST_FILL_LEVELS_INVALID",
                            "reason_code": str(side_reason),
                            "direction": side,
                            "signal_entry": float(order.signal_entry),
                            "fill_price_open": float(open_price),
                            "sl": float(sl),
                            "tp": float(tp),
                        }
                    )

                    env.runtime_stats["post_fill_modify_attempts"] = int(env.runtime_stats.get("post_fill_modify_attempts", 0)) + 1
                    corr_sl, corr_tp = reanchor_levels_to_fill(
                        side,
                        signal_entry=float(order.signal_entry),
                        signal_sl=float(order.signal_sl),
                        signal_tp=float(order.signal_tp),
                        fill_price=float(open_price),
                    )
                    corrected = False
                    if corr_sl is not None and corr_tp is not None:
                        corr_ok, corr_reason, corr_norm_sl, corr_norm_tp = validate_levels(
                            symbol=symbol,
                            direction=side,
                            entry_price=open_price,
                            sl=float(corr_sl),
                            tp=float(corr_tp),
                            spread=spread_price,
                            spread_points=spread_points,
                            tick_size=tick_size,
                            min_stop_distance=min_stop_distance,
                            freeze_level=freeze_level_price,
                            max_spread=max_spread_cfg_symbol if (max_spread_cfg_symbol > 0 and (max_spread_points_cfg is None or max_spread_points_cfg <= 0)) else None,
                            max_spread_points=max_spread_points_cfg,
                            min_sl_spread_ratio=min_sl_spread_ratio_cfg_symbol if min_sl_spread_ratio_cfg_symbol > 0 else None,
                        )
                        if corr_ok:
                            sl = float(corr_norm_sl) if corr_norm_sl is not None else float(corr_sl)
                            tp = float(corr_norm_tp) if corr_norm_tp is not None else float(corr_tp)
                            corrected = True
                            reason_codes.append("POST_FILL_INVALID_CORRECTED")
                            env.broker.management_events.append(
                                {
                                    "time": to_iso(bar_time),
                                    "symbol": symbol,
                                    "event": "POST_FILL_LEVELS_MODIFIED",
                                    "event_type": "POST_FILL_LEVELS_MODIFIED",
                                    "reason_code": "POST_FILL_REANCHORED",
                                    "direction": side,
                                    "signal_entry": float(order.signal_entry),
                                    "fill_price_open": float(open_price),
                                    "sl": float(sl),
                                    "tp": float(tp),
                                }
                            )
                        else:
                            side_reason = str(corr_reason)
                    if not corrected:
                        env.runtime_stats["post_fill_modify_failures"] = int(env.runtime_stats.get("post_fill_modify_failures", 0)) + 1
                        env.runtime_stats["post_fill_force_close_count"] = int(env.runtime_stats.get("post_fill_force_close_count", 0)) + 1
                        env.runtime_stats["orders_skipped_invalid_levels"] += 1
                        hist = env.runtime_stats.get("invalid_levels_reasons", {})
                        reject_reason = str(side_reason or MODIFY_REJECTED_AFTER_FILL)
                        hist[reject_reason] = int(hist.get(reject_reason, 0)) + 1
                        env.runtime_stats["invalid_levels_reasons"] = hist
                        env.broker.management_events.append(
                            {
                                "time": to_iso(bar_time),
                                "symbol": symbol,
                                "event": "POST_FILL_FORCE_CLOSE",
                                "event_type": "POST_FILL_FORCE_CLOSE",
                                "reason_code": reject_reason,
                                "direction": side,
                                "signal_entry": float(order.signal_entry),
                                "fill_price_open": float(open_price),
                                "sl": float(sl),
                                "tp": float(tp),
                            }
                        )
                        continue
                if rr_quality_guard_enabled_symbol and min_rr_quality_floor_symbol > 0:
                    rr_ok_exec, rr_reason_exec, rr_now_exec = validate_rr_floor(
                        direction=side,
                        entry_price=float(open_price),
                        sl=float(sl),
                        tp=float(tp),
                        min_rr_floor=float(min_rr_quality_floor_symbol),
                    )
                    if not rr_ok_exec:
                        env.runtime_stats["orders_skipped_rr_quality"] = int(
                            env.runtime_stats.get("orders_skipped_rr_quality", 0)
                        ) + 1
                        rr_hist = env.runtime_stats.get("rr_quality_reasons", {})
                        rr_key = f"EXEC_{str(rr_reason_exec)}"
                        rr_hist[rr_key] = int(rr_hist.get(rr_key, 0)) + 1
                        env.runtime_stats["rr_quality_reasons"] = rr_hist
                        env.broker.management_events.append(
                            {
                                "time": to_iso(bar_time),
                                "symbol": symbol,
                                "event": "RR_QUALITY_BLOCK",
                                "event_type": "RR_QUALITY_BLOCK",
                                "reason_code": str(rr_reason_exec),
                                "direction": side,
                                "rr_ratio": float(rr_now_exec or 0.0),
                                "rr_floor": float(min_rr_quality_floor_symbol),
                            }
                        )
                        if env.signal_log_enabled:
                            emit_signal_event(
                                logging.getLogger(__name__),
                                level=env.signal_log_level,
                                event="SIGNAL_REJECTED",
                                symbol=symbol,
                                direction=side,
                                message=(
                                    f"event=SIGNAL_REJECTED | symbol={symbol} | direction={side} | "
                                    f"tf={env.primary_timeframe} | reason=RR_QUALITY_{rr_reason_exec}"
                                ),
                                extra={
                                    "signal_reason": f"RR_QUALITY_{rr_reason_exec}",
                                    "signal_tf": str(env.primary_timeframe),
                                    "rr_ratio": float(rr_now_exec or 0.0),
                                    "rr_floor": float(min_rr_quality_floor_symbol),
                                },
                            )
                        continue
                risk_dist = abs(open_price - sl) if side == "BUY" else abs(sl - open_price)

                try:
                    tv = sym_meta.get("tick_value")
                    ts = float(tick_size) if tick_size is not None else None
                    sl_distance = (float(risk_dist) / ts) if ts is not None and ts > 0 else float(risk_dist)
                except Exception:
                    sl_distance = float(risk_dist)
                min_vol = sym_meta.get("volume_min")
                max_vol_broker = sym_meta.get("volume_max")
                max_vol_effective = max_lot_cap_cfg_symbol
                try:
                    if max_vol_broker is not None and float(max_vol_broker) > 0:
                        max_vol_effective = min(float(max_vol_broker), float(max_lot_cap_cfg_symbol))
                except Exception:
                    max_vol_effective = max_lot_cap_cfg_symbol
                order_risk_percent = float(
                    getattr(order, "risk_percent", env.risk_percent) or env.risk_percent
                )
                is_vol_ok, vol_reason, vol = compute_volume(
                    symbol=symbol,
                    risk_pct=order_risk_percent,
                    sl_distance=sl_distance,
                    tick_value=sym_meta.get("tick_value"),
                    min_volume=min_vol,
                    max_volume=max_vol_effective,
                    volume_step=sym_meta.get("volume_step"),
                    free_margin=env.broker.get_account_balance(),
                    account_balance=env.broker.get_account_balance(),
                    min_volume_policy=min_volume_policy_cfg_symbol,
                    max_risk_multiplier_when_rounding=max_risk_mult_rounding_cfg_symbol,
                )
                if str(vol_reason) in (
                    ROUNDED_TO_MIN_VOLUME,
                    MIN_VOLUME_EXCEEDS_RISK_CAP,
                    VOLUME_BELOW_MIN,
                ):
                    roundup_hist = env.runtime_stats.get("sizing_roundup_reasons", {})
                    roundup_hist[str(vol_reason)] = int(roundup_hist.get(str(vol_reason), 0)) + 1
                    env.runtime_stats["sizing_roundup_reasons"] = roundup_hist
                if is_vol_ok and str(vol_reason) == ROUNDED_TO_MIN_VOLUME:
                    env.runtime_stats["sizing_roundups_count"] += 1
                if is_vol_ok and str(vol_reason) == ROUNDED_TO_MIN_VOLUME:
                    reason_codes.append(ROUNDED_TO_MIN_VOLUME)
                if (not is_vol_ok) or vol is None or float(vol) <= 0:
                    env.runtime_stats["orders_skipped_risk_calc"] += 1
                    hist = env.runtime_stats.get("risk_calc_reasons", {})
                    hist[str(vol_reason)] = int(hist.get(str(vol_reason), 0)) + 1
                    env.runtime_stats["risk_calc_reasons"] = hist
                    if env.signal_log_enabled:
                        emit_signal_event(
                            logging.getLogger(__name__),
                            level=env.signal_log_level,
                            event="SIGNAL_REJECTED",
                            symbol=symbol,
                            direction=side,
                            message=(
                                f"event=SIGNAL_REJECTED | symbol={symbol} | direction={side} | "
                                f"tf={env.primary_timeframe} | reason=RISK_CALC_{vol_reason}"
                            ),
                            extra={"signal_reason": f"RISK_CALC_{vol_reason}", "signal_tf": str(env.primary_timeframe)},
                        )
                    continue
                expected_risk_amount = float(env.broker.get_account_balance()) * (float(order_risk_percent) / 100.0)
                res = env.broker.open_trade(
                    symbol=symbol,
                    side=side,
                    entry_price=open_price,
                    volume=float(vol),
                    sl=sl,
                    tp=float(tp),
                    signal_time=order.signal_time,
                    entry_time=bar_time,
                    risk_percent=order_risk_percent,
                    confidence=order.confidence,
                    source_bar_index=order.source_bar_index,
                    entry_bar_index=idx,
                    signal_key=order.signal_key,
                    setup_family_key=str(getattr(order, "setup_family_key", "") or ""),
                    setup_type=order.setup_type,
                    setup_level_bucket=order.setup_level_bucket,
                )
                if res.get("success"):
                    env.runtime_stats["orders_executed"] += 1
                    exec_hist = env.runtime_stats.get("orders_executed_by_side", {})
                    exec_hist[str(side)] = int(exec_hist.get(str(side), 0)) + 1
                    env.runtime_stats["orders_executed_by_side"] = exec_hist
                    exec_by_symbol = env.runtime_stats.get("orders_executed_by_symbol", {})
                    exec_by_symbol[str(symbol)] = int(exec_by_symbol.get(str(symbol), 0) or 0) + 1
                    env.runtime_stats["orders_executed_by_symbol"] = exec_by_symbol
                    sl_distance_price = abs(float(open_price) - float(sl))
                    tp_distance_price = abs(float(tp) - float(open_price))
                    pip_size = resolve_pip_size(symbol, sym_meta)
                    sl_distance_pips = (sl_distance_price / pip_size) if pip_size is not None and pip_size > 0 else None
                    tp_distance_pips = (tp_distance_price / pip_size) if pip_size is not None and pip_size > 0 else None
                    spread_price_entry = spread_price
                    if spread_price_entry is None:
                        try:
                            if spread_points is not None and point is not None:
                                spread_price_entry = float(spread_points) * float(point)
                        except Exception:
                            spread_price_entry = None
                    risk_amount_actual = compute_actual_risk_amount(
                        entry_price=float(open_price),
                        sl_price=float(sl),
                        volume=float(vol),
                        tick_size=tick_size,
                        tick_value=sym_meta.get("tick_value"),
                    )
                    if not reason_codes:
                        reason_codes = [str(vol_reason)] if str(vol_reason).strip() else []
                    env.trade_execution_audit_rows.append(
                        {
                            "timestamp": to_iso(bar_time),
                            "symbol": symbol,
                            "direction": side,
                            "signal_entry": float(order.signal_entry),
                            "fill_price_open": float(open_price),
                            "sl": float(sl),
                            "tp": float(tp),
                            "sl_distance_price": float(sl_distance_price),
                            "tp_distance_price": float(tp_distance_price),
                            "sl_distance_pips": float(sl_distance_pips) if sl_distance_pips is not None else None,
                            "tp_distance_pips": float(tp_distance_pips) if tp_distance_pips is not None else None,
                            "spread_at_entry": float(spread_price_entry) if spread_price_entry is not None else None,
                            "digits": sym_meta.get("digits"),
                            "point_value": float(point) if point is not None else None,
                            "lot_size": float(vol),
                            "risk_amount_expected": float(expected_risk_amount),
                            "risk_amount_actual": float(risk_amount_actual),
                            "rr_ratio": float(order.rr_ratio),
                            "post_fill_reanchor_applied": bool(post_fill_reanchor_applied),
                            "retcode": str(res.get("retcode") or "BACKTEST_OPEN_SUCCESS"),
                            "reason_codes": "|".join(sorted(set(str(x) for x in reason_codes if str(x).strip()))),
                        }
                    )
            env.pending_orders = [o for o in env.pending_orders if not (o.symbol == symbol and o.execute_time == bar_time)]

        for symbol, idx in bars:
            bundle = env.symbol_frames[symbol]
            df = bundle["df_entry"]
            bar = df.iloc[idx]
            sym_runtime_cfg = build_runtime_cfg_for_symbol(env, symbol)
            cfg_symbol = sym_runtime_cfg["cfg_symbol"]
            strategy_cfg_symbol = sym_runtime_cfg["strategy_cfg_symbol"]
            risk_cfg_symbol = sym_runtime_cfg["risk_cfg_symbol"]
            dedup_enabled_symbol = bool(sym_runtime_cfg["dedup_enabled_symbol"])
            dedup_cooldown_bars_symbol = int(sym_runtime_cfg["dedup_cooldown_bars_symbol"])
            max_same_symbol_side_positions = int(sym_runtime_cfg["max_same_symbol_side_positions"])
            max_pending_same_symbol_side_orders = int(sym_runtime_cfg["max_pending_same_symbol_side_orders"])
            scale_in_min_confidence = float(sym_runtime_cfg["scale_in_min_confidence"])
            scale_in_min_bars_since_last_entry = int(sym_runtime_cfg["scale_in_min_bars_since_last_entry"])
            scale_in_require_existing_profit = bool(sym_runtime_cfg["scale_in_require_existing_profit"])
            scale_in_min_unrealized_r = float(sym_runtime_cfg["scale_in_min_unrealized_r"])
            dedup_bucket_atr_mult_symbol = float(sym_runtime_cfg["dedup_bucket_atr_mult_symbol"])
            rr_quality_guard_enabled_symbol = bool(sym_runtime_cfg["rr_quality_guard_enabled_symbol"])
            min_rr_quality_floor_symbol = float(sym_runtime_cfg["min_rr_quality_floor_symbol"])
            risk_percent_symbol = float(sym_runtime_cfg["risk_percent_symbol"])
            trail_atr_multiplier_symbol = float(sym_runtime_cfg["trail_atr_multiplier_symbol"])
            atr_window_symbol = int(sym_runtime_cfg["atr_window_symbol"])
            partial_tp_pct_symbol = float(sym_runtime_cfg["partial_tp_pct_symbol"])
            partial_rr_symbol = float(sym_runtime_cfg["partial_rr_symbol"])
            be_enabled_symbol = bool(sym_runtime_cfg["be_enabled_symbol"])
            be_trigger_rr_symbol = float(sym_runtime_cfg["be_trigger_rr_symbol"])
            be_offset_ticks_symbol = int(sym_runtime_cfg["be_offset_ticks_symbol"])
            trailing_enabled_symbol = bool(sym_runtime_cfg["trailing_enabled_symbol"])
            trailing_start_rr_symbol = float(sym_runtime_cfg["trailing_start_rr_symbol"])
            trailing_step_rr_symbol = float(sym_runtime_cfg["trailing_step_rr_symbol"])
            time_mgmt_cfg_symbol = dict(sym_runtime_cfg["time_mgmt_cfg_symbol"])
            verbose_management_logs_symbol = bool(sym_runtime_cfg["verbose_management_logs_symbol"])
            env.runtime_stats["bars_processed"] += 1
            env.processed_symbol_bars += 1
            if env.processed_symbol_bars % 120 == 0 or env.processed_symbol_bars == env.total_symbol_bars:
                sim_pct = 20.0 + (70.0 * (float(env.processed_symbol_bars) / float(env.total_symbol_bars)))
                env.report_progress(
                    sim_pct,
                    "simulate",
                    "Running simulation",
                    extra={
                        "env.processed_symbol_bars": int(env.processed_symbol_bars),
                        "env.total_symbol_bars": int(env.total_symbol_bars),
                        "bars_processed": int(env.runtime_stats.get("bars_processed", 0)),
                    },
                )
            bar_close = float(bar["close"])
            env.last_close_by_symbol[symbol] = bar_close
            env.last_bar_index_by_symbol[symbol] = int(idx)

            env.broker.process_bar(symbol=symbol, bar=bar, bar_time=bar_time, bar_index=idx)
            hist = None
            env.broker.set_bar_context(
                symbol=symbol,
                bar_time=bar_time,
                close_price=bar_close,
                bar_index=idx,
                bar_high=float(bar.get("high")) if "high" in bar else None,
                bar_low=float(bar.get("low")) if "low" in bar else None,
            )
            sym_positions_before = {
                p["ticket"]: {"sl": p.get("sl"), "tp": p.get("tp")}
                for p in env.broker.get_open_positions(symbol=symbol)
            }
            if sym_positions_before:
                hist = df.iloc[: idx + 1]
                guardian_positions: List[Dict[str, Any]] = []
                for p in env.broker.get_open_positions(symbol=symbol):
                    guardian_positions.append(_build_guardian_position_from_open_position(p))
                sym_meta_for_guardian = env.broker.get_symbol_info(symbol) or {}
                tick_size_for_guardian = sym_meta_for_guardian.get("tick_size") or sym_meta_for_guardian.get("point")
                management_tf_for_symbol = str(bundle.get("entry_tf") or env.primary_timeframe).upper()
                updated = manage_open_positions(
                    guardian_positions,
                    hist,
                    trail_atr_multiplier=trail_atr_multiplier_symbol,
                    atr_window=atr_window_symbol,
                    engine=env.broker,
                    partial_tp_pct=partial_tp_pct_symbol,
                    partial_rr=partial_rr_symbol,
                    be_enabled=be_enabled_symbol,
                    be_trigger_rr=be_trigger_rr_symbol,
                    be_offset_ticks=be_offset_ticks_symbol,
                    trailing_enabled=trailing_enabled_symbol,
                    trailing_start_rr=trailing_start_rr_symbol,
                    trailing_step_rr=trailing_step_rr_symbol,
                    tick_size=tick_size_for_guardian,
                    time_mgmt_cfg=time_mgmt_cfg_symbol,
                    management_timeframe=management_tf_for_symbol,
                    entry_timeframe=management_tf_for_symbol,
                    verbose_management_logs=verbose_management_logs_symbol,
                )
                for up in updated:
                    ticket = str(up.get("position_ticket"))
                    if ticket not in env.broker.open_positions:
                        continue
                    old = sym_positions_before.get(ticket, {})
                    new_sl = up.get("sl")
                    new_tp = up.get("tp")
                    if old.get("sl") != new_sl or old.get("tp") != new_tp:
                        env.broker.modify_position(
                            int(ticket),
                            sl=new_sl,
                            tp=new_tp,
                            reason=up.get("_tm_last_sl_update_reason"),
                        )
                    env.broker.open_positions[ticket]["partial_taken"] = bool(
                        up.get("partial_taken", env.broker.open_positions[ticket].get("partial_taken", False))
                    )
                    env.broker.open_positions[ticket]["_tm_initial_risk"] = up.get(
                        "_tm_initial_risk", env.broker.open_positions[ticket].get("_tm_initial_risk")
                    )
                    env.broker.open_positions[ticket]["_tm_last_sl_update_bar"] = up.get(
                        "_tm_last_sl_update_bar", env.broker.open_positions[ticket].get("_tm_last_sl_update_bar")
                    )
                    env.broker.open_positions[ticket]["_tm_last_trailing_step"] = up.get(
                        "_tm_last_trailing_step", env.broker.open_positions[ticket].get("_tm_last_trailing_step")
                    )
                    env.broker.open_positions[ticket]["_tm_last_sl_update_reason"] = up.get(
                        "_tm_last_sl_update_reason", env.broker.open_positions[ticket].get("_tm_last_sl_update_reason")
                    )

            if idx < 50:
                continue
            entry_ts_key = str(bar.get("time", bar_time))
            last_entry_ts_map = env.runtime_stats.setdefault("last_signal_entry_ts_by_symbol", {})
            if last_entry_ts_map.get(symbol) == entry_ts_key:
                continue
            last_entry_ts_map[symbol] = entry_ts_key

            if bool(strategy_cfg_symbol.get("news_filter_enabled", False)) and not bool(
                strategy_cfg_symbol.get("backtest_disable_news_filter", True)
            ):
                from core.news_filter import evaluate_news_filter

                news_status = evaluate_news_filter(
                    symbol,
                    window_minutes=int(strategy_cfg_symbol.get("news_filter_window_minutes", 30)),
                    enabled=True,
                    fail_mode=str(strategy_cfg_symbol.get("news_filter_fail_mode", "ALLOW")),
                    at_time=bar_time if isinstance(bar_time, datetime) else None,
                )
                if bool(news_status.get("blocked")):
                    env.runtime_stats["news_filter_blocks_count"] = int(
                        env.runtime_stats.get("news_filter_blocks_count", 0) or 0
                    ) + 1
                    continue

            symbol_frames_for_bar = {
                tf_name: env.shared_tf_data.get(tf_name, {}).get(symbol)
                for tf_name in ("D1", "H4", "H1", "M15")
            }
            sliced_frames = slice_frames_to_time(
                symbol_frames_for_bar,
                bar_time,
                requirements=env.unified_tf_requirements,
            )
            signals, _ = generate_runtime_signals(
                symbol=symbol,
                frames_by_tf=sliced_frames,
                cfg=cfg_symbol if isinstance(cfg_symbol, dict) else {},
                symbol_info=env.sym_info.get(symbol)
                if isinstance(env.sym_info.get(symbol), dict)
                else None,
                logger=logging.getLogger(__name__),
                bar_time=bar_time,
            )
            try:
                bp_diag = snapshot_blueprint_diagnostics() or {}
                if bool(env.candle_audit_enabled):
                    candle_audit_row = build_candle_audit_row(
                        bp_diag,
                        bar_time=to_iso(bar_time),
                        symbol=str(symbol),
                    )
                    if candle_audit_row:
                        env.blueprint_candle_audit_rows.append(candle_audit_row)
                if bool(env.runtime_profile_enabled):
                    accumulate_blueprint_stage_profile(env.runtime_stats, bp_diag)
                if "itee_cache_hit" in bp_diag:
                    if bool(bp_diag.get("itee_cache_hit", False)):
                        env.runtime_stats["itee_cache_hits"] = int(env.runtime_stats.get("itee_cache_hits", 0) or 0) + 1
                    else:
                        env.runtime_stats["itee_cache_misses"] = int(env.runtime_stats.get("itee_cache_misses", 0) or 0) + 1
                if bool(env.stage_trace_enabled):
                    env.strategy_stage_trace_rows.extend(
                        build_stage_trace_rows(
                            bp_diag,
                            bar_time=to_iso(bar_time),
                            symbol=str(symbol),
                        )
                    )
                det = int(bp_diag.get("detected_count", 0) or 0)
                acc = int(bp_diag.get("accepted_count", 0) or 0)
                env.runtime_stats["blueprint_detected_count"] = int(env.runtime_stats.get("blueprint_detected_count", 0)) + det
                env.runtime_stats["blueprint_accepted_count"] = int(env.runtime_stats.get("blueprint_accepted_count", 0)) + acc
                if det > acc:
                    env.runtime_stats["blueprint_reject_count"] = int(env.runtime_stats.get("blueprint_reject_count", 0)) + (det - acc)
                by_symbol = env.runtime_stats.get("blueprint_funnel_by_symbol", {}) or {}
                sym_node = by_symbol.get(str(symbol), {}) if isinstance(by_symbol, dict) else {}
                sym_node["detected"] = int(sym_node.get("detected", 0) or 0) + det
                sym_node["accepted"] = int(sym_node.get("accepted", 0) or 0) + acc
                sym_node["rejected"] = int(sym_node.get("rejected", 0) or 0) + max(0, det - acc)
                reason = str(bp_diag.get("reason") or "").strip().upper()
                if reason:
                    rs_hist = env.runtime_stats.get("blueprint_reason_histogram", {})
                    rs_hist[reason] = int(rs_hist.get(reason, 0)) + 1
                    env.runtime_stats["blueprint_reason_histogram"] = rs_hist
                    rs_sym_hist = sym_node.get("reason_histogram", {}) if isinstance(sym_node, dict) else {}
                    rs_sym_hist[reason] = int(rs_sym_hist.get(reason, 0) or 0) + 1
                    sym_node["reason_histogram"] = rs_sym_hist
                state = str(bp_diag.get("state") or "").strip().upper()
                if state:
                    st_hist = env.runtime_stats.get("blueprint_state_histogram", {})
                    st_hist[state] = int(st_hist.get(state, 0)) + 1
                    env.runtime_stats["blueprint_state_histogram"] = st_hist
                    st_sym_hist = sym_node.get("state_histogram", {}) if isinstance(sym_node, dict) else {}
                    st_sym_hist[state] = int(st_sym_hist.get(state, 0) or 0) + 1
                    sym_node["state_histogram"] = st_sym_hist
                if isinstance(by_symbol, dict):
                    by_symbol[str(symbol)] = sym_node
                    env.runtime_stats["blueprint_funnel_by_symbol"] = by_symbol
            except Exception:
                record_exception(
                    "backtest.run_backtest.blueprint_diag_aggregation",
                    operation="aggregate_blueprint_runtime_stats",
                    logger=logging.getLogger(__name__),
                    symbol=str(symbol),
                    timeframe=str(env.primary_timeframe),
                    recoverable=True,
                )
            # Legacy signal-generator diagnostics removed; blueprint-only path uses separate counters.
            entry_tf_for_symbol = str(bundle.get("entry_tf") or env.primary_timeframe).upper()
            atr_for_dedup = _bundle_runtime_atr(bundle, idx, period=atr_window_symbol)
            dedup_state = env.signal_dedup_state_by_symbol.setdefault(symbol, {})
            signals, dedup_blocked = apply_signal_dedup(
                signals,
                symbol=symbol,
                entry_tf=entry_tf_for_symbol,
                current_bar_index=idx,
                atr_value=atr_for_dedup,
                state=dedup_state,
                enabled=bool(dedup_enabled_symbol),
                cooldown_bars=dedup_cooldown_bars_symbol,
                bucket_atr_mult=dedup_bucket_atr_mult_symbol,
            )
            if dedup_blocked:
                env.runtime_stats["duplicate_signal_blocks_dedup"] += int(len(dedup_blocked))
                for ev in dedup_blocked:
                    env.broker.management_events.append(
                        {
                            "time": to_iso(bar_time),
                            "symbol": symbol,
                            "event": "SIGNAL_DEDUP_BLOCK",
                            "event_type": "SIGNAL_DEDUP_BLOCK",
                            "reason": str(ev.get("reason")),
                            "key": str(ev.get("key_str")),
                            "cooldown_remaining": int(ev.get("cooldown_remaining", 0) or 0),
                            "direction": str(getattr(ev.get("signal"), "direction", "")).upper(),
                        }
                    )
            if not signals:
                continue
            env.runtime_stats["signals_generated"] += len(signals)
            sig_gen_by_symbol = env.runtime_stats.get("signals_generated_by_symbol", {})
            sig_gen_by_symbol[str(symbol)] = int(sig_gen_by_symbol.get(str(symbol), 0) or 0) + int(len(signals))
            env.runtime_stats["signals_generated_by_symbol"] = sig_gen_by_symbol
            sig_gen_hist = env.runtime_stats.get("signals_generated_by_side", {})
            for _sig in signals:
                _side = "BUY" if str(getattr(_sig, "direction", "")).lower().startswith("b") else "SELL"
                sig_gen_hist[str(_side)] = int(sig_gen_hist.get(str(_side), 0)) + 1
            env.runtime_stats["signals_generated_by_side"] = sig_gen_hist
            try:
                regime_now = _bundle_runtime_regime(bundle, idx, atr_window=14)
            except Exception:
                regime_now = "NORMAL"

            for sig in signals:
                side = "BUY" if str(getattr(sig, "direction", "")).lower().startswith("b") else "SELL"
                sig_key_tuple = make_signal_key(
                    sig,
                    symbol=symbol,
                    entry_tf=entry_tf_for_symbol,
                    atr_value=atr_for_dedup,
                    bucket_atr_mult=dedup_bucket_atr_mult_symbol,
                )
                sig_key = serialize_signal_key(sig_key_tuple)
                setup_type = _normalize_setup_type(getattr(sig, "setup_type", "GENERIC"))
                sig_entry = float(getattr(sig, "entry_price", 0.0) or 0.0)
                sig_sl = float(getattr(sig, "sl", 0.0) or 0.0)
                sig_tp = float(getattr(sig, "tp", 0.0) or 0.0)
                setup_family_key = _resolve_signal_setup_family_key(
                    sig,
                    symbol=symbol,
                    side=side,
                    setup_type=setup_type,
                    entry_price=sig_entry,
                    atr_value=atr_for_dedup,
                    bucket_atr_mult=dedup_bucket_atr_mult_symbol,
                )
                setup_level_bucket = int(sig_key_tuple[-1])
                rg_ok, rg_reason, rg_ctx = evaluate_regime_gate(
                    regime=regime_now,
                    direction=side,
                    strategy_cfg=strategy_cfg_symbol,
                )
                if not rg_ok:
                    bump_regime_gate_reject_stats(env.runtime_stats, rg_reason, regime_now, symbol)
                    env.broker.management_events.append(
                        {
                            "time": to_iso(bar_time),
                            "symbol": symbol,
                            "event": "REGIME_GATE_BLOCK",
                            "event_type": "REGIME_GATE_BLOCK",
                            "reason": str(rg_reason),
                            "direction": side,
                            "regime": regime_now,
                            "detail": json.dumps(rg_ctx, ensure_ascii=False),
                        }
                    )
                    continue
                open_same_side_positions = [
                    _p
                    for _p in list(env.broker.open_positions.values())
                    if str(_p.get("symbol", "")) == str(symbol) and str(_p.get("type", "")).upper() == str(side).upper()
                ]
                same_family_positions = [
                    _p
                    for _p in open_same_side_positions
                    if _position_matches_setup_family(
                        _p,
                        setup_family_key=setup_family_key,
                        signal_key=sig_key,
                        setup_type=setup_type,
                        setup_level_bucket=setup_level_bucket,
                    )
                ]
                open_same_side_count = len(same_family_positions)
                if open_same_side_count >= int(max_same_symbol_side_positions):
                    env.runtime_stats["duplicate_signal_blocks"] += 1
                    reason_hist = env.runtime_stats.get("duplicate_signal_block_reasons", {})
                    reason_hist["OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT"] = int(
                        reason_hist.get("OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT", 0)
                    ) + 1
                    env.runtime_stats["duplicate_signal_block_reasons"] = reason_hist
                    by_symbol = env.runtime_stats.get("duplicate_signal_blocks_by_symbol", {})
                    by_symbol[str(symbol)] = int(by_symbol.get(str(symbol), 0) or 0) + 1
                    env.runtime_stats["duplicate_signal_blocks_by_symbol"] = by_symbol
                    env.broker.management_events.append(
                        {
                            "time": to_iso(bar_time),
                            "symbol": symbol,
                            "event": "SIGNAL_BLOCK",
                            "event_type": "SIGNAL_BLOCK",
                            "reason": "OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT",
                            "direction": side,
                            "detail": json.dumps(
                                {
                                    "open_same_family_count": int(open_same_side_count),
                                    "limit": int(max_same_symbol_side_positions),
                                    "signal_key": str(sig_key),
                                    "setup_type": str(setup_type),
                                    "setup_level_bucket": int(setup_level_bucket),
                                },
                                ensure_ascii=False,
                            ),
                        }
                    )
                    continue
                if open_same_side_count > 0 and int(max_same_symbol_side_positions) > 1:
                    if bool(scale_in_require_existing_profit):
                        best_unrealized_r: Optional[float] = None
                        for _p in same_family_positions:
                            r_now = position_unrealized_r_at_price(_p, float(bar_open_mid))
                            if r_now is None:
                                continue
                            best_unrealized_r = r_now if best_unrealized_r is None else max(best_unrealized_r, r_now)
                        if best_unrealized_r is None or float(best_unrealized_r) < float(scale_in_min_unrealized_r):
                            env.runtime_stats["duplicate_signal_blocks"] += 1
                            reason_hist = env.runtime_stats.get("duplicate_signal_block_reasons", {})
                            reason_hist["OPEN_POSITION_SCALEIN_NOT_IN_PROFIT"] = int(
                                reason_hist.get("OPEN_POSITION_SCALEIN_NOT_IN_PROFIT", 0)
                            ) + 1
                        env.runtime_stats["duplicate_signal_block_reasons"] = reason_hist
                        by_symbol = env.runtime_stats.get("duplicate_signal_blocks_by_symbol", {})
                        by_symbol[str(symbol)] = int(by_symbol.get(str(symbol), 0) or 0) + 1
                        env.runtime_stats["duplicate_signal_blocks_by_symbol"] = by_symbol
                        env.broker.management_events.append(
                            {
                                "time": to_iso(bar_time),
                                "symbol": symbol,
                                "event": "SIGNAL_BLOCK",
                                "event_type": "SIGNAL_BLOCK",
                                "reason": "OPEN_POSITION_SCALEIN_NOT_IN_PROFIT",
                                "direction": side,
                                "detail": json.dumps(
                                    {
                                        "best_unrealized_r": float(best_unrealized_r)
                                        if best_unrealized_r is not None
                                        else None,
                                        "required_unrealized_r": float(scale_in_min_unrealized_r),
                                    },
                                    ensure_ascii=False,
                                ),
                            }
                        )
                        continue
                    sig_confidence = float(getattr(sig, "confidence_score", 0.0) or 0.0)
                    if sig_confidence < float(scale_in_min_confidence):
                        env.runtime_stats["duplicate_signal_blocks"] += 1
                        reason_hist = env.runtime_stats.get("duplicate_signal_block_reasons", {})
                        reason_hist["OPEN_POSITION_SCALEIN_LOW_CONFIDENCE"] = int(
                            reason_hist.get("OPEN_POSITION_SCALEIN_LOW_CONFIDENCE", 0)
                        ) + 1
                        env.runtime_stats["duplicate_signal_block_reasons"] = reason_hist
                        by_symbol = env.runtime_stats.get("duplicate_signal_blocks_by_symbol", {})
                        by_symbol[str(symbol)] = int(by_symbol.get(str(symbol), 0) or 0) + 1
                        env.runtime_stats["duplicate_signal_blocks_by_symbol"] = by_symbol
                        env.broker.management_events.append(
                            {
                                "time": to_iso(bar_time),
                                "symbol": symbol,
                                "event": "SIGNAL_BLOCK",
                                "event_type": "SIGNAL_BLOCK",
                                "reason": "OPEN_POSITION_SCALEIN_LOW_CONFIDENCE",
                                "direction": side,
                                "detail": json.dumps(
                                    {
                                        "signal_confidence": float(sig_confidence),
                                        "min_confidence": float(scale_in_min_confidence),
                                    },
                                    ensure_ascii=False,
                                ),
                            }
                        )
                        continue
                    latest_entry_bar_index: Optional[int] = None
                    for _p in same_family_positions:
                        try:
                            eb = int(_p.get("entry_bar_index"))
                        except (TypeError, ValueError):
                            continue
                        latest_entry_bar_index = eb if latest_entry_bar_index is None else max(latest_entry_bar_index, eb)
                    if (
                        latest_entry_bar_index is not None
                        and int(scale_in_min_bars_since_last_entry) > 0
                        and (int(idx) - int(latest_entry_bar_index)) < int(scale_in_min_bars_since_last_entry)
                    ):
                        env.runtime_stats["duplicate_signal_blocks"] += 1
                        reason_hist = env.runtime_stats.get("duplicate_signal_block_reasons", {})
                        reason_hist["OPEN_POSITION_SCALEIN_COOLDOWN"] = int(
                            reason_hist.get("OPEN_POSITION_SCALEIN_COOLDOWN", 0)
                        ) + 1
                        env.runtime_stats["duplicate_signal_block_reasons"] = reason_hist
                        by_symbol = env.runtime_stats.get("duplicate_signal_blocks_by_symbol", {})
                        by_symbol[str(symbol)] = int(by_symbol.get(str(symbol), 0) or 0) + 1
                        env.runtime_stats["duplicate_signal_blocks_by_symbol"] = by_symbol
                        env.broker.management_events.append(
                            {
                                "time": to_iso(bar_time),
                                "symbol": symbol,
                                "event": "SIGNAL_BLOCK",
                                "event_type": "SIGNAL_BLOCK",
                                "reason": "OPEN_POSITION_SCALEIN_COOLDOWN",
                                "direction": side,
                                "detail": json.dumps(
                                    {
                                        "latest_entry_bar_index": int(latest_entry_bar_index),
                                        "current_bar_index": int(idx),
                                        "min_bars_since_last_entry": int(scale_in_min_bars_since_last_entry),
                                    },
                                    ensure_ascii=False,
                                ),
                            }
                        )
                        continue
                pending_same_side_count = sum(
                    1
                    for o in list(env.pending_orders)
                    if str(o.symbol) == str(symbol)
                    and str(o.side).upper() == str(side).upper()
                    and _pending_order_matches_setup_family(
                        o,
                        setup_family_key=setup_family_key,
                        signal_key=sig_key,
                        setup_type=setup_type,
                        setup_level_bucket=setup_level_bucket,
                    )
                )
                if pending_same_side_count >= int(max_pending_same_symbol_side_orders):
                    env.runtime_stats["duplicate_signal_blocks"] += 1
                    reason_hist = env.runtime_stats.get("duplicate_signal_block_reasons", {})
                    reason_hist["PENDING_ORDER_SAME_SETUP_FAMILY_LIMIT"] = int(
                        reason_hist.get("PENDING_ORDER_SAME_SETUP_FAMILY_LIMIT", 0)
                    ) + 1
                    env.runtime_stats["duplicate_signal_block_reasons"] = reason_hist
                    by_symbol = env.runtime_stats.get("duplicate_signal_blocks_by_symbol", {})
                    by_symbol[str(symbol)] = int(by_symbol.get(str(symbol), 0) or 0) + 1
                    env.runtime_stats["duplicate_signal_blocks_by_symbol"] = by_symbol
                    env.broker.management_events.append(
                        {
                            "time": to_iso(bar_time),
                            "symbol": symbol,
                            "event": "SIGNAL_BLOCK",
                            "event_type": "SIGNAL_BLOCK",
                            "reason": "PENDING_ORDER_SAME_SETUP_FAMILY_LIMIT",
                            "direction": side,
                            "detail": json.dumps(
                                {
                                    "pending_same_family_count": int(pending_same_side_count),
                                    "limit": int(max_pending_same_symbol_side_orders),
                                    "signal_key": str(sig_key),
                                    "setup_type": str(setup_type),
                                    "setup_level_bucket": int(setup_level_bucket),
                                },
                                ensure_ascii=False,
                            ),
                        }
                    )
                    continue
                signal_risk_percent = signal_effective_risk_percent(sig, risk_percent_symbol)
                pr_ok, pr_reason, pr_ctx = evaluate_portfolio_risk(
                    candidate_symbol=symbol,
                    candidate_direction=side,
                    candidate_risk_percent=float(signal_risk_percent),
                    open_positions=list(env.broker.open_positions.values()),
                    pending_orders=list(env.pending_orders),
                    risk_cfg=risk_cfg_symbol,
                )
                if not pr_ok:
                    env.runtime_stats["max_open_blocks"] += 1
                    env.runtime_stats["orders_skipped_portfolio_risk"] = int(
                        env.runtime_stats.get("orders_skipped_portfolio_risk", 0)
                    ) + 1
                    bump_portfolio_risk_reject_stats(env.runtime_stats, pr_reason, symbol)
                    env.broker.management_events.append(
                        {
                            "time": to_iso(bar_time),
                            "symbol": symbol,
                            "event": "PORTFOLIO_RISK_BLOCK",
                            "event_type": "PORTFOLIO_RISK_BLOCK",
                            "reason": str(pr_reason),
                            "direction": side,
                            "detail": json.dumps(pr_ctx, ensure_ascii=False),
                        }
                    )
                    continue
                if (len(env.broker.open_positions) + len(env.pending_orders)) >= env.max_open_trades:
                    env.runtime_stats["max_open_blocks"] += 1
                    continue
                next_idx = idx + 1
                if next_idx >= len(df):
                    env.runtime_stats["orders_skipped_no_next_bar"] += 1
                    continue
                execute_time = df["time"].iat[next_idx]
                if hasattr(execute_time, "to_pydatetime"):
                    execute_time = execute_time.to_pydatetime()
                if execute_time.tzinfo is None:
                    execute_time = execute_time.replace(tzinfo=timezone.utc)

                if side == "BUY":
                    denom = sig_entry - sig_sl
                    numer = sig_tp - sig_entry
                else:
                    denom = sig_sl - sig_entry
                    numer = sig_entry - sig_tp
                rr_ratio = (numer / denom) if denom > 0 else 2.0
                if rr_ratio <= 0 or not math.isfinite(rr_ratio):
                    rr_ratio = 2.0
                if rr_quality_guard_enabled_symbol and min_rr_quality_floor_symbol > 0:
                    rr_ok_sched, rr_reason_sched, rr_now_sched = validate_rr_floor(
                        direction=side,
                        entry_price=float(sig_entry),
                        sl=float(sig_sl),
                        tp=float(sig_tp),
                        min_rr_floor=float(min_rr_quality_floor_symbol),
                    )
                    if not rr_ok_sched:
                        env.runtime_stats["orders_skipped_rr_quality"] = int(
                            env.runtime_stats.get("orders_skipped_rr_quality", 0)
                        ) + 1
                        rr_hist = env.runtime_stats.get("rr_quality_reasons", {})
                        rr_key = f"SCHEDULE_{str(rr_reason_sched)}"
                        rr_hist[rr_key] = int(rr_hist.get(rr_key, 0)) + 1
                        env.runtime_stats["rr_quality_reasons"] = rr_hist
                        env.broker.management_events.append(
                            {
                                "time": to_iso(bar_time),
                                "symbol": symbol,
                                "event": "RR_QUALITY_BLOCK",
                                "event_type": "RR_QUALITY_BLOCK",
                                "reason": rr_key,
                                "direction": side,
                                "detail": json.dumps(
                                    {
                                        "rr_ratio": float(rr_now_sched or 0.0),
                                        "rr_floor": float(min_rr_quality_floor_symbol),
                                        "signal_entry": float(sig_entry),
                                        "signal_sl": float(sig_sl),
                                        "signal_tp": float(sig_tp),
                                    },
                                    ensure_ascii=False,
                                ),
                            }
                        )
                        if env.signal_log_enabled:
                            emit_signal_event(
                                logging.getLogger(__name__),
                                level=env.signal_log_level,
                                event="SIGNAL_REJECTED",
                                symbol=symbol,
                                direction=side,
                                message=(
                                    f"event=SIGNAL_REJECTED | symbol={symbol} | direction={side} | "
                                    f"tf={env.primary_timeframe} | reason=RR_QUALITY_{rr_reason_sched}"
                                ),
                                extra={
                                    "signal_reason": f"RR_QUALITY_{rr_reason_sched}",
                                    "signal_tf": str(env.primary_timeframe),
                                    "rr_ratio": float(rr_now_sched or 0.0),
                                    "rr_floor": float(min_rr_quality_floor_symbol),
                                },
                            )
                        continue
                signal_risk_percent = signal_effective_risk_percent(sig, risk_percent_symbol)
                env.pending_orders.append(
                    PendingOrder(
                        symbol=symbol,
                        side=side,
                        signal_time=bar_time,
                        execute_time=execute_time,
                        signal_entry=sig_entry,
                        signal_sl=sig_sl,
                        signal_tp=sig_tp,
                        rr_ratio=float(rr_ratio),
                        confidence=float(getattr(sig, "confidence_score", 0.0) or 0.0),
                        source_bar_index=idx,
                        signal_key=sig_key,
                        setup_family_key=setup_family_key,
                        setup_type=setup_type,
                        setup_level_bucket=setup_level_bucket,
                        risk_percent=float(signal_risk_percent),
                    )
                )
                env.runtime_stats["signals_scheduled"] += 1
                sig_sched_hist = env.runtime_stats.get("signals_scheduled_by_side", {})
                sig_sched_hist[str(side)] = int(sig_sched_hist.get(str(side), 0)) + 1
                env.runtime_stats["signals_scheduled_by_side"] = sig_sched_hist
                sig_sched_by_symbol = env.runtime_stats.get("signals_scheduled_by_symbol", {})
                sig_sched_by_symbol[str(symbol)] = int(sig_sched_by_symbol.get(str(symbol), 0) or 0) + 1
                env.runtime_stats["signals_scheduled_by_symbol"] = sig_sched_by_symbol

        eq = env.broker.mark_to_market_equity(env.last_close_by_symbol)
        env.equity_rows.append(
            {
                "time": bar_time,
                "balance": float(env.broker.balance),
                "equity": float(eq),
                "open_positions": int(len(env.broker.open_positions)),
            }
        )

    if env.timeline:
        final_time = env.timeline[-1]
        for pos in list(env.broker.open_positions.values()):
            sym = pos.get("symbol")
            mid_mark = env.last_close_by_symbol.get(sym, float(pos.get("entry_price", 0.0)))
            mark = env.broker.compute_mark_exit_price(
                symbol=str(sym or ""),
                side=str(pos.get("type", "")),
                mid_price=float(mid_mark),
            )
            env.broker.close_position(
                position_ticket=int(pos["ticket"]),
                symbol=sym,
                volume=None,
                price=float(mark),
                close_time=final_time,
                reason="end_of_backtest",
                close_bar_index=int(env.last_bar_index_by_symbol.get(str(sym), pos.get("entry_bar_index", 0))),
            )
