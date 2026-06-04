"""Live scan cycle."""
import logging
from typing import Any, List, Dict, Tuple, Optional
from datetime import datetime, timezone

from core import config_loader
from core.mtf_utils import (
    compute_unified_timeframe_requirements,
    load_symbol_mtf_data,
    prefetch_all_symbols,
    prefetch_symbol_timeframes,
)
from core.symbol_profiles import apply_symbol_profile
from core.order_validation import (
    MODIFY_REJECTED_AFTER_FILL,
    SPREAD_FLOOR_ADJUSTED,
    resolve_max_spread_points,
    reanchor_levels_to_fill,
    spread_price_to_points,
    validate_levels,
    validate_levels_relative_to_fill,
    validate_rr_floor,
    widen_levels_for_spread_floor,
)
from core.position_sizing import compute_volume
from core.signal_dedup import apply_signal_dedup, atr_from_frame
from core.portfolio_risk import evaluate_portfolio_risk
from core.regime_gate import evaluate_regime_gate
from core.risk_brake import evaluate_risk_brake
from core.execution_drift import update_execution_drift
from core.reject_report import update_reject_report
from core.live_promotion_guard import evaluate_live_promotion_guard
from core.colored_logger import emit_signal_event, install_signal_console_coloring, level_from_name
from core.exception_hygiene import record_exception
from core.runtime_control import read_control_state
from core.strategy_blueprint.runtime_bridge import (
    generate_runtime_signals,
    signal_effective_risk_percent,
    snapshot_blueprint_diagnostics,
)
from core.news_filter import evaluate_news_filter
from core.session_gate import evaluate_session_gate
from execution_layer.dry_order_executor import execute_dry_order
from data_layers.market_fetcher import ensure_volume, is_data_fresh
from core.volatility_analyzer import analyze_volatility
from live import state as S
from live.state import (
    BASE_DIR,
    _active_trades_guard,
    _active_trades_snapshot,
    _append_active_trade_if_absent,
    _bump_portfolio_risk_reject,
    _bump_post_fill_stat,
    _bump_regime_gate_reject,
    _bump_rr_quality_reject,
    _close_position_safe,
    _extract_fill_position,
    _has_active_trade_side,
    _remove_active_trades_by_tickets,
    _resolve_max_open_trades,
    _resolve_risk_percent,
    _resolve_scan_timeframe,
    _safe_float,
    _timeframe_minutes,
    _update_active_trade_by_ticket,
)

def run_scan_cycle(engine_obj: Any, symbols: List[str], verbose: bool = False) -> int:
    """Run a single scan cycle: iterate symbols, detect SMC structures, emit signals.
    
    Returns the number of signals generated in this cycle (for keepalive tracking).
    """
    signals_count = 0
    try:
        try:
            control_state = read_control_state()
        except Exception:
            control_state = {"enabled": True, "mode": "live", "source": "fallback_on_error"}
        enabled = bool(control_state.get("enabled", True))
        control_mode = str(control_state.get("mode", "live") or "live").strip().lower()
        if control_mode not in ("live", "shadow"):
            control_mode = "live"
        now_utc = datetime.now(timezone.utc)
        should_log_state = False
        if S._last_control_enabled is None or S._last_control_enabled != enabled or S._last_control_mode != control_mode:
            should_log_state = True
        elif S._last_control_log_at is None:
            should_log_state = True
        elif (now_utc - S._last_control_log_at).total_seconds() >= 60.0:
            should_log_state = True

        if should_log_state:
            if enabled:
                logging.info(
                    "[CONTROL] Robot enabled mode=%s (source=%s updated_by=%s updated_at=%s reason=%s)",
                    str(control_mode).upper(),
                    control_state.get("source"),
                    control_state.get("updated_by"),
                    control_state.get("updated_at"),
                    control_state.get("reason"),
                )
            else:
                logging.warning(
                    "[CONTROL] Robot disabled: scan/execution paused mode=%s (source=%s updated_by=%s updated_at=%s reason=%s)",
                    str(control_mode).upper(),
                    control_state.get("source"),
                    control_state.get("updated_by"),
                    control_state.get("updated_at"),
                    control_state.get("reason"),
                )
            S._last_control_log_at = now_utc
        S._last_control_enabled = enabled
        S._last_control_mode = control_mode

        if not enabled:
            return 0

        logging.info('[HEARTBEAT] Starting scan for %d symbols...', len(symbols))
        if verbose:
            print(f'[SCAN START] {len(symbols)} symbols to analyze')
        
        # execution mode read from config (main module-level config_loader)
        try:
            cfg_local = config_loader.config.load() or {}
            exec_cfg = cfg_local.get('execution', {}) if isinstance(cfg_local, dict) else {}
            dry_mode = bool(exec_cfg.get('dry_run_orders', False))
            enforce_data_freshness = bool(exec_cfg.get('enforce_data_freshness', True))
            signal_use_closed_bars_only = bool(exec_cfg.get('signal_use_closed_bars_only', False))
            incremental_enabled = bool(exec_cfg.get("incremental_data_enabled", False))
            risk_percent_cfg = _resolve_risk_percent(cfg_local)
            max_open_trades = _resolve_max_open_trades(cfg_local)
            scan_tf = _resolve_scan_timeframe(cfg_local)
            strategy_cfg = cfg_local.get('strategy', {}) if isinstance(cfg_local, dict) else {}
            dedup_enabled = bool(strategy_cfg.get('signal_dedup_enabled', False))
            dedup_cooldown_bars = max(1, int(strategy_cfg.get('signal_dedup_cooldown_bars', 12)))
            dedup_bucket_atr_mult = float(strategy_cfg.get('signal_dedup_atr_bucket_mult', 0.25))
            logging_cfg = cfg_local.get('logging', {}) if isinstance(cfg_local, dict) else {}
            signal_log_enabled = bool(logging_cfg.get('signal_detect_log_enabled', False))
            signal_log_level = level_from_name(logging_cfg.get('signal_detect_log_min_level', 'DEBUG'), default=logging.DEBUG)
            if signal_log_enabled:
                install_signal_console_coloring()
            unified_tf_requirements = compute_unified_timeframe_requirements(
                cfg_local if isinstance(cfg_local, dict) else {}
            )
            symbol_cfg_map = {
                str(sym).upper(): apply_symbol_profile(cfg_local if isinstance(cfg_local, dict) else {}, str(sym))
                for sym in symbols
            }
        except Exception:
            record_exception(
                "live.scan_pipeline.run_scan_cycle",
                operation="load_runtime_config",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
            cfg_local = {}
            dry_mode = False
            enforce_data_freshness = True
            signal_use_closed_bars_only = False
            incremental_enabled = False
            risk_percent_cfg = 1.0
            max_open_trades = 5
            scan_tf = "H4"
            dedup_enabled = False
            dedup_cooldown_bars = 12
            dedup_bucket_atr_mult = 0.25
            signal_log_enabled = False
            signal_log_level = logging.DEBUG
            unified_tf_requirements = {"H4": 300, "H1": 300, "M15": 300, "D1": 300}
            symbol_cfg_map = {str(sym).upper(): (cfg_local if isinstance(cfg_local, dict) else {}) for sym in symbols}

        if control_mode == "shadow":
            if not dry_mode:
                logging.info("[CONTROL] Shadow mode active -> forcing dry_run_orders=True for this cycle")
            dry_mode = True

        block_new_orders_due_to_brake = False
        try:
            acct_balance_now = None
            if engine_obj is not None and hasattr(engine_obj, "get_account_balance"):
                try:
                    acct_balance_now = float(engine_obj.get_account_balance())
                except Exception:
                    acct_balance_now = None
            risk_brake_summary = evaluate_risk_brake(
                cfg_local if isinstance(cfg_local, dict) else {},
                account_balance=acct_balance_now,
                state=S._risk_brake_state,
            )
            S._risk_brake_stats["evaluations"] = int(S._risk_brake_stats.get("evaluations", 0) or 0) + 1
            S._risk_brake_stats["last_reason"] = str(risk_brake_summary.get("reason", "UNKNOWN"))
            S._risk_brake_stats["last_daily_drawdown_pct"] = float(
                risk_brake_summary.get("daily_drawdown_pct", 0.0) or 0.0
            )
            S._risk_brake_stats["last_weekly_drawdown_pct"] = float(
                risk_brake_summary.get("weekly_drawdown_pct", 0.0) or 0.0
            )
            if bool(risk_brake_summary.get("active", False)):
                S._risk_brake_stats["active_count"] = int(S._risk_brake_stats.get("active_count", 0) or 0) + 1
                if bool(risk_brake_summary.get("force_shadow", False)):
                    if not dry_mode:
                        logging.warning(
                            "[RISK-BRAKE] active reason=%s mode=SHADOW_ONLY -> forcing dry_run_orders=True",
                            risk_brake_summary.get("reason"),
                        )
                    dry_mode = True
                    S._risk_brake_stats["forced_shadow_count"] = int(
                        S._risk_brake_stats.get("forced_shadow_count", 0) or 0
                    ) + 1
                if not bool(risk_brake_summary.get("allow_new_orders", True)):
                    block_new_orders_due_to_brake = True
                    S._risk_brake_stats["blocked_new_orders_count"] = int(
                        S._risk_brake_stats.get("blocked_new_orders_count", 0) or 0
                    ) + 1
                    logging.warning(
                        "[RISK-BRAKE] active reason=%s mode=BLOCK_NEW -> new orders blocked in this cycle",
                        risk_brake_summary.get("reason"),
                    )
        except Exception:
            record_exception(
                "live.scan_pipeline.run_scan_cycle",
                operation="evaluate_risk_brake",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )

        cycle_detected_signals = 0
        cycle_accepted_signals = 0

        session_ok, session_reason = evaluate_session_gate(cfg_local if isinstance(cfg_local, dict) else {})
        if not session_ok:
            logging.info('[SESSION] Scan cycle skipped: %s', session_reason)
            return 0

        if not dry_mode and engine_obj is not None and hasattr(engine_obj, 'get_open_positions'):
            try:
                broker_positions = engine_obj.get_open_positions()
                open_tickets = {str(p.get('ticket')) for p in broker_positions if p.get('ticket') is not None}
                stale_tickets = [
                    t.get('position_ticket')
                    for t in _active_trades_snapshot()
                    if t.get('position_ticket') is not None and str(t.get('position_ticket')) not in open_tickets
                ]
                removed = _remove_active_trades_by_tickets(stale_tickets, context='run_cycle_pre_scan_prune')
                for t in removed:
                    try:
                        if state_mgr is not None:
                            state_mgr.remove_trade(str(t.get('position_ticket')))
                    except Exception:
                        logging.exception('[EXEC] Failed to remove stale trade %s from state DB', t.get('position_ticket'))
                if removed:
                    logging.info('[EXEC] Pruned %d stale local trade(s) before scanning', len(removed))
            except Exception:
                record_exception(
                    "live.scan_pipeline.run_scan_cycle",
                    operation="pre_scan_broker_sync",
                    logger=logging.getLogger(__name__),
                    symbol="*",
                    timeframe=scan_tf,
                    recoverable=True,
                )

        preloaded_by_symbol = prefetch_all_symbols(
            BASE_DIR,
            symbols,
            engine_obj,
            cfg_local if isinstance(cfg_local, dict) else {},
            symbol_cfg_map=symbol_cfg_map,
            requirements=unified_tf_requirements,
            closed_only=bool(signal_use_closed_bars_only),
            incremental=bool(incremental_enabled),
        )

        for symbol in symbols:
            try:
                if verbose:
                    logging.info('[SCAN] Analyzing %s', symbol)
                cfg_symbol = symbol_cfg_map.get(str(symbol).upper(), cfg_local if isinstance(cfg_local, dict) else {})
                strategy_cfg_symbol = cfg_symbol.get('strategy', {}) if isinstance(cfg_symbol, dict) else {}
                risk_cfg_symbol = cfg_symbol.get('risk', {}) if isinstance(cfg_symbol, dict) else {}
                execution_cfg_symbol = cfg_symbol.get('execution', {}) if isinstance(cfg_symbol, dict) else {}
                dedup_enabled_symbol = bool(strategy_cfg_symbol.get('signal_dedup_enabled', dedup_enabled))
                dedup_cooldown_bars_symbol = max(
                    1,
                    int(strategy_cfg_symbol.get('signal_dedup_cooldown_bars', dedup_cooldown_bars)),
                )
                dedup_bucket_atr_mult_symbol = float(
                    strategy_cfg_symbol.get('signal_dedup_atr_bucket_mult', dedup_bucket_atr_mult)
                )
                risk_percent_cfg_symbol = _resolve_risk_percent(cfg_symbol if isinstance(cfg_symbol, dict) else {})

                sym_key = str(symbol).upper()
                shared_tf_frames = preloaded_by_symbol.get(sym_key)
                if not shared_tf_frames:
                    shared_tf_frames = prefetch_symbol_timeframes(
                    BASE_DIR,
                    symbol,
                    engine_obj,
                    cfg_symbol if isinstance(cfg_symbol, dict) else {},
                    requirements=unified_tf_requirements,
                    closed_only=bool(signal_use_closed_bars_only),
                    incremental=bool(incremental_enabled),
                    )

                bundle = load_symbol_mtf_data(
                    BASE_DIR,
                    symbol,
                    engine_obj,
                    cfg_symbol if isinstance(cfg_symbol, dict) else {},
                    preloaded_by_tf=shared_tf_frames,
                )
                df_entry = bundle.get('df_entry')
                primary_tf = str(bundle.get('primary_tf') or scan_tf).upper()

                if df_entry is not None and len(df_entry) > 0:
                    df = df_entry
                    try:
                        df = ensure_volume(df, symbol=symbol, engine=engine_obj)
                    except Exception:
                        record_exception(
                            "live.scan_pipeline.run_scan_cycle",
                            operation="ensure_volume",
                            logger=logging.getLogger(__name__),
                            symbol=symbol,
                            timeframe=primary_tf,
                            recoverable=True,
                        )

                    if enforce_data_freshness:
                        try:
                            period_minutes = _timeframe_minutes(primary_tf)
                            if not is_data_fresh(df, period_minutes=period_minutes):
                                logging.warning('[SCAN] %s skipped: stale market data', symbol)
                                continue
                        except Exception:
                            record_exception(
                                "live.scan_pipeline.run_scan_cycle",
                                operation="data_freshness_check",
                                logger=logging.getLogger(__name__),
                                symbol=symbol,
                                timeframe=primary_tf,
                                recoverable=True,
                            )

                    entry_tf_for_symbol = str(bundle.get('entry_tf') or primary_tf).upper()
                    if signal_use_closed_bars_only:
                        try:
                            if 'time' in df.columns and len(df) > 0:
                                bar_marker = str(df['time'].iat[-1])
                            else:
                                bar_marker = f'idx:{max(0, len(df) - 1)}'
                        except Exception:
                            bar_marker = f'idx:{max(0, len(df) - 1)}'
                        marker_key = (str(symbol).upper(), str(entry_tf_for_symbol).upper())
                        prev_marker = _last_scanned_bar_marker_by_symbol_tf.get(marker_key)
                        if prev_marker == bar_marker:
                            logging.debug(
                                '[SCAN] %s skipped: no new closed candle on %s (marker=%s)',
                                symbol,
                                entry_tf_for_symbol,
                                bar_marker,
                            )
                            continue
                        _last_scanned_bar_marker_by_symbol_tf[marker_key] = bar_marker

                    news_enabled_symbol = bool(strategy_cfg_symbol.get('news_filter_enabled', True))
                    news_fail_mode_symbol = str(strategy_cfg_symbol.get('news_filter_fail_mode', 'ALLOW')).strip().upper()
                    news_window_symbol = int(strategy_cfg_symbol.get('news_filter_window_minutes', 30))
                    if not news_enabled_symbol:
                        S._news_filter_stats['news_filter_disabled_count'] = int(S._news_filter_stats.get('news_filter_disabled_count', 0) or 0) + 1
                    else:
                        news_status = evaluate_news_filter(symbol, window_minutes=news_window_symbol, enabled=True, fail_mode=news_fail_mode_symbol)
                        if bool(news_status.get('unavailable')):
                            S._news_filter_stats['news_filter_unavailable_count'] = int(S._news_filter_stats.get('news_filter_unavailable_count', 0) or 0) + 1
                        if bool(news_status.get('blocked')):
                            S._news_filter_stats['news_filter_blocks_count'] = int(S._news_filter_stats.get('news_filter_blocks_count', 0) or 0) + 1
                            logging.info('[NEWS] %s blocked: reason=%s', symbol, news_status.get('reason'))
                            continue

                    symbol_info_bp = None
                    if engine_obj is not None and hasattr(engine_obj, "get_symbol_info"):
                        try:
                            symbol_info_bp = engine_obj.get_symbol_info(symbol)
                        except Exception:
                            symbol_info_bp = None
                    candidate_signals, _ = generate_runtime_signals(
                        symbol=symbol,
                        frames_by_tf=shared_tf_frames,
                        cfg=cfg_symbol if isinstance(cfg_symbol, dict) else {},
                        symbol_info=symbol_info_bp if isinstance(symbol_info_bp, dict) else None,
                        logger=logging.getLogger(__name__),
                    )
                    bp_cfg_symbol = cfg_symbol.get('strategy_blueprint', {}) if isinstance(cfg_symbol, dict) else {}
                    candle_audit_enabled = bool(bp_cfg_symbol.get('candle_audit_enabled', True) if isinstance(bp_cfg_symbol, dict) else True)
                    if candle_audit_enabled:
                        try:
                            sdiag = snapshot_blueprint_diagnostics() or {}
                            cycle_detected_signals += int(sdiag.get("detected_count", 0) or 0)
                            cycle_accepted_signals += int(sdiag.get("accepted_count", 0) or 0)
                            rr_summary = update_reject_report(
                                cfg_local if isinstance(cfg_local, dict) else {},
                                state=S._reject_report_state,
                                symbol=symbol,
                                signal_log_diag=sdiag,
                            )
                            S._reject_report_stats["updates"] = int(S._reject_report_stats.get("updates", 0) or 0) + 1
                            S._reject_report_stats["last_reason"] = str(rr_summary.get("reason", "UNKNOWN"))
                            if bool(rr_summary.get("flushed", False)):
                                S._reject_report_stats["flush_count"] = int(
                                    S._reject_report_stats.get("flush_count", 0) or 0
                                ) + 1
                                S._reject_report_stats["last_path"] = rr_summary.get("path")
                                logging.info(
                                    "[REJECT-REPORT] flushed path=%s symbol=%s",
                                    rr_summary.get("path"),
                                    symbol,
                                )
                        except Exception:
                            record_exception(
                                "live.scan_pipeline.run_scan_cycle",
                                operation="collect_signal_log_diagnostics",
                                logger=logging.getLogger(__name__),
                                symbol=symbol,
                                timeframe=primary_tf,
                                recoverable=True,
                            )
                    atr_for_dedup = atr_from_frame(
                        df,
                        period=int(execution_cfg_symbol.get('atr_window', 14)),
                    )
                    dedup_state = _signal_dedup_state_by_symbol.setdefault(symbol, {})
                    candidate_signals, dedup_blocked = apply_signal_dedup(
                        candidate_signals,
                        symbol=symbol,
                        entry_tf=entry_tf_for_symbol,
                        current_bar_index=max(0, len(df) - 1),
                        atr_value=atr_for_dedup,
                        state=dedup_state,
                        enabled=bool(dedup_enabled_symbol),
                        cooldown_bars=dedup_cooldown_bars_symbol,
                        bucket_atr_mult=dedup_bucket_atr_mult_symbol,
                    )
                    if dedup_blocked:
                        logging.info('[SCAN] %s dedup blocked %d overlapping signal(s)', symbol, len(dedup_blocked))
                    
                    if candidate_signals and len(candidate_signals) > 0:
                        try:
                            vol_info_now = analyze_volatility(df) if len(df) > 0 else {}
                            regime_now = str((vol_info_now or {}).get('regime', 'NORMAL')).upper()
                        except Exception:
                            regime_now = 'NORMAL'
                        signals_count += len(candidate_signals)
                        for sig in candidate_signals:
                            if block_new_orders_due_to_brake:
                                logging.info(
                                    '[EXEC] Risk brake blocked new order for %s %s (reason=%s)',
                                    symbol,
                                    str(getattr(sig, 'direction', '')).upper(),
                                    S._risk_brake_stats.get('last_reason'),
                                )
                                if signal_log_enabled:
                                    action_tmp = 'BUY' if getattr(sig, 'direction', '').lower().startswith('b') else 'SELL'
                                    brake_reason = str(S._risk_brake_stats.get('last_reason'))
                                    emit_signal_event(
                                        logging.getLogger(__name__),
                                        level=signal_log_level,
                                        event='SIGNAL_REJECTED',
                                        symbol=symbol,
                                        direction=action_tmp,
                                        message=(
                                            f'event=SIGNAL_REJECTED | symbol={symbol} | direction={action_tmp} | '
                                            f'tf={primary_tf} | reason=RISK_BRAKE_{brake_reason}'
                                        ),
                                        extra={
                                            'signal_reason': f'RISK_BRAKE_{brake_reason}',
                                            'signal_tf': str(primary_tf),
                                        },
                                    )
                                continue
                            logging.info('[SIGNAL DETECTED] %s | Direction=%s | Entry=%.5f | Score=%.2f', 
                                       symbol, sig.direction, sig.entry_price, sig.confidence_score)
                            if verbose:
                                print(f'[SIGNAL] {symbol} {sig.direction.upper()} @ {sig.entry_price:.5f} (conf={sig.confidence_score:.0f}%)')

                            action = 'BUY' if getattr(sig, 'direction', '').lower().startswith('b') else 'SELL'
                            rg_ok, rg_reason, rg_ctx = evaluate_regime_gate(
                                regime=regime_now,
                                direction=action,
                                strategy_cfg=strategy_cfg_symbol,
                            )
                            if not rg_ok:
                                _bump_regime_gate_reject(str(rg_reason), regime_now, symbol)
                                logging.info(
                                    '[EXEC] Regime gate blocked %s %s: regime=%s reason=%s detail=%s',
                                    symbol,
                                    action,
                                    regime_now,
                                    rg_reason,
                                    rg_ctx,
                                )
                                if signal_log_enabled:
                                    emit_signal_event(
                                        logging.getLogger(__name__),
                                        level=signal_log_level,
                                        event='SIGNAL_REJECTED',
                                        symbol=symbol,
                                        direction=action,
                                        message=(
                                            f'event=SIGNAL_REJECTED | symbol={symbol} | direction={action} | '
                                            f'tf={primary_tf} | reason=REGIME_GATE_{rg_reason} | regime={regime_now}'
                                        ),
                                        extra={
                                            'signal_reason': f'REGIME_GATE_{rg_reason}',
                                            'signal_tf': str(primary_tf),
                                        },
                                    )
                                continue
                            risk_cfg_local = risk_cfg_symbol
                            signal_risk_percent = signal_effective_risk_percent(sig, risk_percent_cfg_symbol)
                            pr_ok, pr_reason, pr_ctx = evaluate_portfolio_risk(
                                candidate_symbol=symbol,
                                candidate_direction=action,
                                candidate_risk_percent=float(signal_risk_percent),
                                open_positions=_active_trades_snapshot(),
                                pending_orders=None,
                                risk_cfg=risk_cfg_local,
                            )
                            if not pr_ok:
                                _bump_portfolio_risk_reject(str(pr_reason), symbol)
                                logging.info(
                                    '[EXEC] Portfolio risk blocked %s %s: reason=%s detail=%s',
                                    symbol,
                                    action,
                                    pr_reason,
                                    pr_ctx,
                                )
                                if signal_log_enabled:
                                    emit_signal_event(
                                        logging.getLogger(__name__),
                                        level=signal_log_level,
                                        event='SIGNAL_REJECTED',
                                        symbol=symbol,
                                        direction=action,
                                        message=(
                                            f'event=SIGNAL_REJECTED | symbol={symbol} | direction={action} | '
                                            f'tf={primary_tf} | reason=PORTFOLIO_RISK_{pr_reason}'
                                        ),
                                        extra={
                                            'signal_reason': f'PORTFOLIO_RISK_{pr_reason}',
                                            'signal_tf': str(primary_tf),
                                        },
                                    )
                                continue

                            # Risk calculation
                            try:
                                sl_val = getattr(sig, 'sl', None)
                                entry_val = getattr(sig, 'entry_price', getattr(sig, 'entry', None))
                                tp_val = getattr(sig, 'tp', None)
                                if sl_val is None or entry_val is None:
                                    logging.warning('[EXEC] Skipping execution: missing SL or entry for %s', symbol)
                                    continue

                                info = {}
                                if engine_obj is not None and hasattr(engine_obj, 'get_symbol_info'):
                                    try:
                                        info = engine_obj.get_symbol_info(symbol) or {}
                                    except Exception:
                                        record_exception(
                                            "live.scan_pipeline.run_scan_cycle",
                                            operation="get_symbol_info",
                                            logger=logging.getLogger(__name__),
                                            symbol=symbol,
                                            timeframe=primary_tf,
                                            recoverable=True,
                                        )
                                        info = {}
                                tick_size = info.get('tick_size') or info.get('point')
                                point = info.get('point')
                                try:
                                    min_stop_points = int(risk_cfg_local.get('min_stop_points', 10))
                                except Exception:
                                    min_stop_points = 10
                                try:
                                    max_spread_cfg = float(risk_cfg_local.get('max_spread', 0.0))
                                except Exception:
                                    max_spread_cfg = 0.0
                                try:
                                    min_sl_spread_ratio_cfg = float(risk_cfg_local.get('min_sl_spread_ratio', 0.0))
                                except Exception:
                                    min_sl_spread_ratio_cfg = 0.0
                                auto_adjust_sl_for_spread = bool(risk_cfg_local.get('auto_adjust_sl_for_spread', False))
                                spread_price = info.get('spread_price')
                                spread_points = info.get('spread_points')
                                if spread_points is None:
                                    spread_points = spread_price_to_points(
                                        spread_price,
                                        point=point,
                                        tick_size=tick_size,
                                    )
                                max_spread_points = resolve_max_spread_points(
                                    symbol,
                                    risk_cfg_local,
                                    point=point,
                                    tick_size=tick_size,
                                )
                                try:
                                    cfg_min_stop_price = (float(point) * float(min_stop_points)) if point is not None else None
                                except Exception:
                                    cfg_min_stop_price = None
                                broker_stop_price = info.get('stops_level_price')
                                freeze_level_price = info.get('freeze_level_price')
                                min_stop_distance = None
                                if cfg_min_stop_price is not None and broker_stop_price is not None:
                                    min_stop_distance = max(float(cfg_min_stop_price), float(broker_stop_price))
                                elif cfg_min_stop_price is not None:
                                    min_stop_distance = float(cfg_min_stop_price)
                                elif broker_stop_price is not None:
                                    min_stop_distance = float(broker_stop_price)

                                is_levels_ok, levels_reason, norm_sl, norm_tp = validate_levels(
                                    symbol=symbol,
                                    direction=action,
                                    entry_price=float(entry_val),
                                    sl=float(sl_val),
                                    tp=float(tp_val) if tp_val is not None else float(entry_val),
                                    spread=spread_price,
                                    spread_points=spread_points,
                                    tick_size=tick_size,
                                    min_stop_distance=min_stop_distance,
                                    freeze_level=freeze_level_price,
                                    max_spread=max_spread_cfg if (max_spread_cfg > 0 and (max_spread_points is None or max_spread_points <= 0)) else None,
                                    max_spread_points=max_spread_points,
                                    min_sl_spread_ratio=min_sl_spread_ratio_cfg if min_sl_spread_ratio_cfg > 0 else None,
                                )
                                if not is_levels_ok:
                                    if (
                                        auto_adjust_sl_for_spread
                                        and str(levels_reason) == 'SL_TOO_CLOSE_FOR_SPREAD'
                                        and min_sl_spread_ratio_cfg > 0
                                    ):
                                        adj_sl, adj_tp, adj_reason = widen_levels_for_spread_floor(
                                            direction=action,
                                            entry_price=float(entry_val),
                                            sl=float(sl_val),
                                            tp=float(tp_val) if tp_val is not None else float(entry_val),
                                            spread=spread_price,
                                            min_sl_spread_ratio=min_sl_spread_ratio_cfg,
                                            tick_size=tick_size,
                                        )
                                        if adj_sl is not None and adj_tp is not None:
                                            adj_ok, adj_levels_reason, adj_norm_sl, adj_norm_tp = validate_levels(
                                                symbol=symbol,
                                                direction=action,
                                                entry_price=float(entry_val),
                                                sl=float(adj_sl),
                                                tp=float(adj_tp),
                                                spread=spread_price,
                                                spread_points=spread_points,
                                                tick_size=tick_size,
                                                min_stop_distance=min_stop_distance,
                                                freeze_level=freeze_level_price,
                                                max_spread=max_spread_cfg if (max_spread_cfg > 0 and (max_spread_points is None or max_spread_points <= 0)) else None,
                                                max_spread_points=max_spread_points,
                                                min_sl_spread_ratio=min_sl_spread_ratio_cfg if min_sl_spread_ratio_cfg > 0 else None,
                                            )
                                            if adj_ok:
                                                is_levels_ok = True
                                                levels_reason = str(adj_reason or SPREAD_FLOOR_ADJUSTED)
                                                norm_sl = adj_norm_sl if adj_norm_sl is not None else float(adj_sl)
                                                norm_tp = adj_norm_tp if adj_norm_tp is not None else float(adj_tp)
                                                logging.info(
                                                    '[EXEC] Spread-floor adjustment applied for %s %s: reason=%s sl=%.8f tp=%.8f',
                                                    symbol,
                                                    action,
                                                    levels_reason,
                                                    float(norm_sl),
                                                    float(norm_tp),
                                                )
                                            else:
                                                levels_reason = adj_levels_reason
                                    logging.warning(
                                        '[EXEC] Level validation failed for %s %s: %s (spread_points=%s max_spread_points=%s spread_price=%s)',
                                        symbol,
                                        action,
                                        levels_reason,
                                        spread_points,
                                        max_spread_points,
                                        spread_price,
                                    )
                                    if signal_log_enabled:
                                        emit_signal_event(
                                            logging.getLogger(__name__),
                                            level=signal_log_level,
                                            event='SIGNAL_REJECTED',
                                            symbol=symbol,
                                            direction=action,
                                            message=(
                                                f'event=SIGNAL_REJECTED | symbol={symbol} | direction={action} | '
                                                f'tf={primary_tf} | reason=INVALID_LEVELS_{levels_reason}'
                                            ),
                                            extra={
                                                'signal_reason': f'INVALID_LEVELS_{levels_reason}',
                                                'signal_tf': str(primary_tf),
                                            },
                                        )
                                    continue

                                sl_val = float(norm_sl) if norm_sl is not None else float(sl_val)
                                tp_val = float(norm_tp) if norm_tp is not None else (float(tp_val) if tp_val is not None else None)
                                rr_guard_enabled = False
                                min_rr_floor = 0.0
                                try:
                                    strategy_cfg_local = strategy_cfg_symbol
                                    rr_guard_enabled = bool(strategy_cfg_local.get('rr_quality_guard_enabled', False))
                                    min_rr_floor = float(strategy_cfg_local.get('min_rr_quality_floor', 0.0) or 0.0)
                                except Exception:
                                    rr_guard_enabled = False
                                    min_rr_floor = 0.0
                                if rr_guard_enabled and min_rr_floor > 0:
                                    rr_ok, rr_reason, rr_ratio_now = validate_rr_floor(
                                        direction=action,
                                        entry_price=float(entry_val),
                                        sl=float(sl_val),
                                        tp=float(tp_val) if tp_val is not None else float(entry_val),
                                        min_rr_floor=min_rr_floor,
                                    )
                                    if not rr_ok:
                                        _bump_rr_quality_reject(rr_reason, symbol)
                                        logging.info(
                                            '[EXEC] RR quality rejected for %s %s: reason=%s rr=%.4f floor=%.4f',
                                            symbol,
                                            action,
                                            rr_reason,
                                            float(rr_ratio_now or 0.0),
                                            float(min_rr_floor),
                                        )
                                        if signal_log_enabled:
                                            emit_signal_event(
                                                logging.getLogger(__name__),
                                                level=signal_log_level,
                                                event='SIGNAL_REJECTED',
                                                symbol=symbol,
                                                direction=action,
                                                message=(
                                                    f'event=SIGNAL_REJECTED | symbol={symbol} | direction={action} | '
                                                    f'tf={primary_tf} | reason=RR_QUALITY_{rr_reason}'
                                                ),
                                                extra={
                                                    'signal_reason': f'RR_QUALITY_{rr_reason}',
                                                    'signal_tf': str(primary_tf),
                                                    'rr_ratio': float(rr_ratio_now or 0.0),
                                                    'rr_floor': float(min_rr_floor),
                                                },
                                            )
                                        continue
                                risk_distance = abs(float(entry_val) - float(sl_val))
                                try:
                                    ts = float(tick_size) if tick_size is not None else None
                                    sl_distance = (risk_distance / ts) if ts is not None and ts > 0 else risk_distance
                                except Exception:
                                    sl_distance = risk_distance

                                try:
                                    acct_balance = float((engine_obj or NullEngine()).get_account_balance())
                                except Exception:
                                    acct_balance = None
                                try:
                                    free_margin = float((engine_obj or NullEngine()).get_account_free_margin()) if hasattr((engine_obj or NullEngine()), 'get_account_free_margin') else acct_balance
                                except Exception:
                                    free_margin = acct_balance
                                try:
                                    max_cap = float(risk_cfg_local.get('max_lot_cap', 1.0))
                                except Exception:
                                    max_cap = 1.0
                                try:
                                    min_volume_policy = str(risk_cfg_local.get('min_volume_policy', 'REJECT')).strip().upper()
                                except Exception:
                                    min_volume_policy = 'REJECT'
                                try:
                                    max_risk_mult_round = float(risk_cfg_local.get('max_risk_multiplier_when_rounding', 1.2))
                                except Exception:
                                    max_risk_mult_round = 1.2
                                max_vol_broker = info.get('volume_max')
                                max_vol_effective = max_cap
                                try:
                                    if max_vol_broker is not None and float(max_vol_broker) > 0:
                                        max_vol_effective = min(float(max_vol_broker), float(max_cap))
                                except Exception:
                                    max_vol_effective = max_cap

                                signal_risk_percent = signal_effective_risk_percent(sig, risk_percent_cfg_symbol)
                                vol_ok, vol_reason, vol = compute_volume(
                                    symbol=symbol,
                                    risk_pct=signal_risk_percent,
                                    sl_distance=sl_distance,
                                    tick_value=info.get('tick_value'),
                                    min_volume=info.get('volume_min'),
                                    max_volume=max_vol_effective,
                                    volume_step=info.get('volume_step'),
                                    free_margin=free_margin,
                                    account_balance=acct_balance,
                                    min_volume_policy=min_volume_policy,
                                    max_risk_multiplier_when_rounding=max_risk_mult_round,
                                )
                                if (not vol_ok) or vol is None or float(vol) <= 0:
                                    logging.warning('[EXEC] Risk calc rejected for %s %s: %s', symbol, action, vol_reason)
                                    if signal_log_enabled:
                                        emit_signal_event(
                                            logging.getLogger(__name__),
                                            level=signal_log_level,
                                            event='SIGNAL_REJECTED',
                                            symbol=symbol,
                                            direction=action,
                                            message=(
                                                f'event=SIGNAL_REJECTED | symbol={symbol} | direction={action} | '
                                                f'tf={primary_tf} | reason=RISK_CALC_{vol_reason}'
                                            ),
                                            extra={
                                                'signal_reason': f'RISK_CALC_{vol_reason}',
                                                'signal_tf': str(primary_tf),
                                            },
                                        )
                                    continue
                            except Exception:
                                record_exception(
                                    "live.scan_pipeline.run_scan_cycle",
                                    operation="risk_calc",
                                    logger=logging.getLogger(__name__),
                                    symbol=symbol,
                                    timeframe=primary_tf,
                                    recoverable=True,
                                )
                                continue

                            # Execute: DRY or LIVE
                            try:
                                if _active_trades_count() >= int(max_open_trades):
                                    logging.info('[EXEC] Max open trades reached (%s); skipping %s %s', max_open_trades, symbol, action)
                                    continue

                                # Duplicate guard: do not open same-side position for same symbol twice.
                                if _has_active_trade_side(symbol, action):
                                    logging.info('[EXEC] Skip duplicate local position for %s %s', symbol, action)
                                    continue

                                if not dry_mode and engine_obj is not None:
                                    try:
                                        if hasattr(engine_obj, 'check_open_position_side'):
                                            if bool(engine_obj.check_open_position_side(symbol, action)):
                                                logging.info('[EXEC] Skip %s: broker already has %s position', symbol, action)
                                                continue
                                        elif hasattr(engine_obj, 'check_open_positions'):
                                            if bool(engine_obj.check_open_positions(symbol)):
                                                logging.info('[EXEC] Skip %s: broker already has open position(s)', symbol)
                                                continue
                                    except Exception:
                                        record_exception(
                                            "live.scan_pipeline.run_scan_cycle",
                                            operation="broker_duplicate_check",
                                            logger=logging.getLogger(__name__),
                                            symbol=symbol,
                                            timeframe=primary_tf,
                                            recoverable=True,
                                        )

                                if dry_mode:
                                    # Dry-run execution: pass DB and state_mgr (may be null) for optional persistence
                                    res = execute_dry_order(sig, {'volume': vol}, context_score=getattr(sig, 'confidence_score', None), db=db if isinstance(db, DatabaseManager) else None, state_mgr=state_mgr)
                                    logging.info('[EXEC][DRY] mode=DRY symbol=%s signal_id=%s lot=%s risk_percent=%s score=%s result=%s', symbol, getattr(sig, 'signal_id', None), vol, signal_risk_percent, getattr(sig, 'confidence_score', None), res)
                                    if res.get('ok'):
                                        try:
                                            signal_entry = _safe_float(entry_val)
                                            canonical_entry = signal_entry if signal_entry is not None else _safe_float(getattr(sig, "entry_price", None))
                                            sim_ticket = res.get('sim_id')
                                            if sim_ticket is not None:
                                                appended = _append_active_trade_if_absent({
                                                    'symbol': symbol,
                                                    'type': str(getattr(sig, 'direction', 'buy')).upper(),
                                                    'entry': float(canonical_entry or 0.0),
                                                    'entry_price': float(canonical_entry or 0.0),
                                                    'signal_entry': float(signal_entry) if signal_entry is not None else None,
                                                    'fill_price_open': float(canonical_entry or 0.0),
                                                    'sl': float(sl_val or 0.0),
                                                    'tp': float(tp_val or 0.0),
                                                    'initial_sl': float(sl_val or 0.0),
                                                    'signal_id': getattr(sig, 'signal_id', None),
                                                    'tg_msg_id': None,
                                                    'position_ticket': sim_ticket,
                                                    'volume': float(vol),
                                                    'risk_percent': float(signal_risk_percent),
                                                    'partial_taken': False,
                                                    'timestamp': datetime.now(timezone.utc).isoformat(),
                                                })
                                                if not appended:
                                                    logging.debug('[RACE-GUARD] Prevented duplicate dry trade append for %s ticket=%s', symbol, sim_ticket)
                                        except Exception:
                                            record_exception(
                                                "live.scan_pipeline.run_scan_cycle",
                                                operation="append_dry_trade",
                                                logger=logging.getLogger(__name__),
                                                symbol=symbol,
                                                timeframe=primary_tf,
                                                recoverable=True,
                                            )
                                else:
                                    # Safety guard: require real MT5 connection
                                    connected = bool(getattr(engine_obj, 'connected', False))
                                    if not connected:
                                        raise RuntimeError('MT5 not connected but live execution requested')
                                    # call engine.execute_trade synchronously
                                    exec_res = engine_obj.execute_trade(symbol, action, vol, sl=sl_val, tp=tp_val)
                                    signal_entry = _safe_float(entry_val)
                                    live_ticket = exec_res.get('order') or exec_res.get('deal')
                                    fill_pos = _extract_fill_position(exec_res, action, requested_volume=vol)
                                    if live_ticket is None and isinstance(fill_pos, dict):
                                        live_ticket = fill_pos.get('ticket')
                                    fill_price = _safe_float(fill_pos.get('price_open')) if isinstance(fill_pos, dict) else None
                                    if fill_price is None:
                                        fill_price = _safe_float(exec_res.get('price'))
                                    if fill_price is None:
                                        fill_price = signal_entry
                                    canonical_entry = fill_price
                                    if signal_entry is not None and canonical_entry is not None and abs(canonical_entry - signal_entry) > max(1e-8, abs(signal_entry) * 1e-7):
                                        _bump_post_fill_stat('post_fill_reanchor_count')
                                        logging.info(
                                            '[POST-FILL] Re-anchoring %s %s to fill price (signal_entry=%.8f fill_price=%.8f)',
                                            symbol,
                                            action,
                                            signal_entry,
                                            canonical_entry,
                                        )
                                    final_sl = _safe_float(fill_pos.get('sl')) if isinstance(fill_pos, dict) else None
                                    if final_sl is None:
                                        final_sl = _safe_float(sl_val)
                                    final_tp = _safe_float(fill_pos.get('tp')) if isinstance(fill_pos, dict) else None
                                    if final_tp is None:
                                        final_tp = _safe_float(tp_val)
                                    desired_sl = None
                                    desired_tp = None
                                    should_modify_for_reanchor = False

                                    if exec_res.get('success') and canonical_entry is not None:
                                        try:
                                            cand_sl, cand_tp = reanchor_levels_to_fill(
                                                action,
                                                signal_entry,
                                                _safe_float(sl_val),
                                                _safe_float(tp_val),
                                                canonical_entry,
                                            )
                                            if cand_sl is not None and cand_tp is not None:
                                                lvl_ok, _, norm_sl_fill, norm_tp_fill = validate_levels(
                                                    symbol=symbol,
                                                    direction=action,
                                                    entry_price=float(canonical_entry),
                                                    sl=float(cand_sl),
                                                    tp=float(cand_tp),
                                                    spread=spread_price,
                                                    spread_points=spread_points,
                                                    tick_size=tick_size,
                                                    min_stop_distance=min_stop_distance,
                                                    freeze_level=freeze_level_price,
                                                    max_spread=max_spread_cfg if (max_spread_cfg > 0 and (max_spread_points is None or max_spread_points <= 0)) else None,
                                                    max_spread_points=max_spread_points,
                                                    min_sl_spread_ratio=min_sl_spread_ratio_cfg if min_sl_spread_ratio_cfg > 0 else None,
                                                )
                                                if lvl_ok:
                                                    desired_sl = float(norm_sl_fill) if norm_sl_fill is not None else float(cand_sl)
                                                    desired_tp = float(norm_tp_fill) if norm_tp_fill is not None else float(cand_tp)
                                                    tol = max(1e-8, abs(float(canonical_entry)) * 1e-7)
                                                    if (
                                                        final_sl is None
                                                        or final_tp is None
                                                        or abs(float(final_sl) - float(desired_sl)) > tol
                                                        or abs(float(final_tp) - float(desired_tp)) > tol
                                                    ):
                                                        should_modify_for_reanchor = True
                                        except Exception:
                                            desired_sl = None
                                            desired_tp = None
                                            should_modify_for_reanchor = False

                                    if exec_res.get('success'):
                                        if should_modify_for_reanchor and live_ticket is not None and hasattr(engine_obj, 'modify_position'):
                                            _bump_post_fill_stat('post_fill_modify_attempts')
                                            modify_ok = False
                                            modify_res = None
                                            try:
                                                modify_res = engine_obj.modify_position(live_ticket, sl=desired_sl, tp=desired_tp)
                                                if isinstance(modify_res, dict):
                                                    modify_ok = bool(modify_res.get('success'))
                                                else:
                                                    modify_ok = bool(modify_res)
                                            except Exception:
                                                modify_ok = False
                                                modify_res = None
                                            if modify_ok:
                                                final_sl = desired_sl
                                                final_tp = desired_tp
                                                _append_post_fill_event(
                                                    engine_obj,
                                                    event_type='POST_FILL_LEVELS_MODIFIED',
                                                    reason_code='POST_FILL_REANCHORED',
                                                    symbol=symbol,
                                                    direction=action,
                                                    ticket=live_ticket,
                                                    signal_entry=signal_entry,
                                                    fill_price=canonical_entry,
                                                    sl=final_sl,
                                                    tp=final_tp,
                                                    corrected_sl=desired_sl,
                                                    corrected_tp=desired_tp,
                                                )
                                                logging.info(
                                                    '[POST-FILL] Re-anchored SL/TP for %s %s ticket=%s sl=%s tp=%s',
                                                    symbol,
                                                    action,
                                                    live_ticket,
                                                    final_sl,
                                                    final_tp,
                                                )
                                            else:
                                                _bump_post_fill_stat('post_fill_modify_failures')
                                                logging.error(
                                                    '[POST-FILL] Re-anchor modify failed for %s %s ticket=%s modify_res=%s',
                                                    symbol,
                                                    action,
                                                    live_ticket,
                                                    modify_res,
                                                )
                                        elif should_modify_for_reanchor:
                                            logging.warning(
                                                '[POST-FILL] Re-anchor requested but modify_position unavailable for %s %s ticket=%s',
                                                symbol,
                                                action,
                                                live_ticket,
                                            )
                                        side_ok = False
                                        side_reason = None
                                        try:
                                            if canonical_entry is not None and final_sl is not None and final_tp is not None:
                                                side_ok, side_reason = validate_levels_relative_to_fill(action, canonical_entry, final_sl, final_tp)
                                            else:
                                                side_ok = False
                                                side_reason = 'NAN_OR_ZERO'
                                        except Exception:
                                            side_ok = False
                                            side_reason = 'POST_FILL_SIDE_CHECK_FAILED'

                                        if not side_ok:
                                            _bump_post_fill_stat('post_fill_invalid_levels_count')
                                            _append_post_fill_event(
                                                engine_obj,
                                                event_type='POST_FILL_LEVELS_INVALID',
                                                reason_code=str(side_reason or 'POST_FILL_LEVELS_INVALID'),
                                                symbol=symbol,
                                                direction=action,
                                                ticket=live_ticket,
                                                signal_entry=signal_entry,
                                                fill_price=canonical_entry,
                                                sl=final_sl,
                                                tp=final_tp,
                                            )
                                            logging.error(
                                                '[POST-FILL] Invalid levels after fill for %s %s ticket=%s signal_entry=%s fill_price=%s sl=%s tp=%s reason=%s',
                                                symbol,
                                                action,
                                                live_ticket,
                                                signal_entry,
                                                canonical_entry,
                                                final_sl,
                                                final_tp,
                                                side_reason,
                                            )

                                            corrected_sl = None
                                            corrected_tp = None
                                            corrected_ok = False
                                            try:
                                                cand_sl, cand_tp = reanchor_levels_to_fill(
                                                    action,
                                                    signal_entry,
                                                    _safe_float(sl_val),
                                                    _safe_float(tp_val),
                                                    canonical_entry,
                                                )
                                                if cand_sl is not None and cand_tp is not None and canonical_entry is not None:
                                                    lvl_ok, lvl_reason, norm_sl_fill, norm_tp_fill = validate_levels(
                                                        symbol=symbol,
                                                        direction=action,
                                                        entry_price=float(canonical_entry),
                                                        sl=float(cand_sl),
                                                        tp=float(cand_tp),
                                                        spread=spread_price,
                                                        spread_points=spread_points,
                                                        tick_size=tick_size,
                                                        min_stop_distance=min_stop_distance,
                                                        freeze_level=freeze_level_price,
                                                        max_spread=max_spread_cfg if (max_spread_cfg > 0 and (max_spread_points is None or max_spread_points <= 0)) else None,
                                                        max_spread_points=max_spread_points,
                                                        min_sl_spread_ratio=min_sl_spread_ratio_cfg if min_sl_spread_ratio_cfg > 0 else None,
                                                    )
                                                    if lvl_ok:
                                                        corrected_sl = float(norm_sl_fill) if norm_sl_fill is not None else float(cand_sl)
                                                        corrected_tp = float(norm_tp_fill) if norm_tp_fill is not None else float(cand_tp)
                                                        corrected_ok = True
                                                    else:
                                                        side_reason = str(lvl_reason)
                                            except Exception:
                                                corrected_ok = False
                                                side_reason = 'POST_FILL_REANCHOR_VALIDATE_FAILED'

                                            if corrected_ok and live_ticket is not None and hasattr(engine_obj, 'modify_position'):
                                                _bump_post_fill_stat('post_fill_modify_attempts')
                                                modify_ok = False
                                                modify_res = None
                                                try:
                                                    modify_res = engine_obj.modify_position(live_ticket, sl=corrected_sl, tp=corrected_tp)
                                                    if isinstance(modify_res, dict):
                                                        modify_ok = bool(modify_res.get('success'))
                                                    else:
                                                        modify_ok = bool(modify_res)
                                                except Exception:
                                                    modify_ok = False
                                                    modify_res = None
                                                if modify_ok:
                                                    final_sl = corrected_sl
                                                    final_tp = corrected_tp
                                                    side_ok = True
                                                    _append_post_fill_event(
                                                        engine_obj,
                                                        event_type='POST_FILL_LEVELS_MODIFIED',
                                                        reason_code='POST_FILL_REANCHORED',
                                                        symbol=symbol,
                                                        direction=action,
                                                        ticket=live_ticket,
                                                        signal_entry=signal_entry,
                                                        fill_price=canonical_entry,
                                                        sl=final_sl,
                                                        tp=final_tp,
                                                        corrected_sl=corrected_sl,
                                                        corrected_tp=corrected_tp,
                                                    )
                                                    logging.warning(
                                                        '[POST-FILL] Corrected SL/TP after fill for %s %s ticket=%s sl=%s tp=%s',
                                                        symbol,
                                                        action,
                                                        live_ticket,
                                                        final_sl,
                                                        final_tp,
                                                    )
                                                else:
                                                    _bump_post_fill_stat('post_fill_modify_failures')
                                                    side_reason = MODIFY_REJECTED_AFTER_FILL
                                                    logging.error(
                                                        '[POST-FILL] Modify rejected after fill for %s %s ticket=%s modify_res=%s',
                                                        symbol,
                                                        action,
                                                        live_ticket,
                                                        modify_res,
                                                    )

                                            if not side_ok:
                                                close_reason = str(side_reason or MODIFY_REJECTED_AFTER_FILL)
                                                closed = _close_position_safe(engine_obj, live_ticket, symbol, action, close_reason)
                                                if closed:
                                                    _bump_post_fill_stat('post_fill_force_close_count')
                                                    _append_post_fill_event(
                                                        engine_obj,
                                                        event_type='POST_FILL_FORCE_CLOSE',
                                                        reason_code=close_reason,
                                                        symbol=symbol,
                                                        direction=action,
                                                        ticket=live_ticket,
                                                        signal_entry=signal_entry,
                                                        fill_price=canonical_entry,
                                                        sl=final_sl,
                                                        tp=final_tp,
                                                    )
                                                    logging.error(
                                                        '[POST-FILL] Force-closed %s %s ticket=%s due to invalid post-fill levels reason=%s',
                                                        symbol,
                                                        action,
                                                        live_ticket,
                                                        close_reason,
                                                    )
                                                    continue
                                                logging.error(
                                                    '[POST-FILL] Could not close invalid post-fill position for %s %s ticket=%s reason=%s; keeping for guardian sync',
                                                    symbol,
                                                    action,
                                                    live_ticket,
                                                    close_reason,
                                                )

                                    # persist live execution to DB and StateManager
                                    try:
                                        if db is not None:
                                            db.add_trade({
                                                'trade_id': live_ticket or f'live-{uuid.uuid4()}',
                                                'pair': symbol,
                                                'entry_price': canonical_entry if canonical_entry is not None else entry_val,
                                                'status': 'open' if exec_res.get('success') else 'failed',
                                                'opened_at': datetime.now(timezone.utc).isoformat(),
                                                'metadata': {
                                                    'exec': exec_res,
                                                    'signal_entry': signal_entry,
                                                    'fill_price_open': canonical_entry,
                                                    'post_fill_sl': final_sl,
                                                    'post_fill_tp': final_tp,
                                                },
                                            })
                                        if state_mgr is not None and exec_res.get('success'):
                                            state_mgr.save_open_trade({
                                                'ticket': live_ticket or None,
                                                'symbol': symbol,
                                                'entry': canonical_entry if canonical_entry is not None else entry_val,
                                                'sl': final_sl if final_sl is not None else sl_val,
                                                'tp': final_tp if final_tp is not None else tp_val,
                                                'volume': vol,
                                                'reason': 'live_exec',
                                                'status': 'open',
                                                'metadata': {
                                                    'exec': exec_res,
                                                    'signal_entry': signal_entry,
                                                    'fill_price_open': canonical_entry,
                                                    'entry_price': canonical_entry if canonical_entry is not None else entry_val,
                                                    'initial_sl': _safe_float(sl_val),
                                                    'type': str(action).upper(),
                                                },
                                                'partial_taken': 0,
                                                'opened_at': datetime.now(timezone.utc).isoformat(),
                                            })
                                    except Exception:
                                        record_exception(
                                            "live.scan_pipeline.run_scan_cycle",
                                            operation="persist_live_execution",
                                            logger=logging.getLogger(__name__),
                                            symbol=symbol,
                                            timeframe=primary_tf,
                                            recoverable=True,
                                        )

                                    if exec_res.get('success'):
                                        try:
                                            drift_summary = update_execution_drift(
                                                cfg_local if isinstance(cfg_local, dict) else {},
                                                state=S._execution_drift_state,
                                                symbol=symbol,
                                                direction=action,
                                                signal_entry=signal_entry,
                                                fill_price=canonical_entry,
                                                sl=final_sl,
                                                tp=final_tp,
                                                point=point,
                                                tick_size=tick_size,
                                            )
                                            if bool(drift_summary.get("enabled", False)):
                                                S._execution_drift_stats["samples"] = int(
                                                    S._execution_drift_stats.get("samples", 0) or 0
                                                ) + 1
                                                S._execution_drift_stats["last_reason"] = str(
                                                    drift_summary.get("reason", "UNKNOWN")
                                                )
                                                S._execution_drift_stats["last_slippage_mean_points"] = float(
                                                    drift_summary.get("slippage_mean_points", 0.0) or 0.0
                                                )
                                                S._execution_drift_stats["last_wrong_side_rate"] = float(
                                                    drift_summary.get("wrong_side_rate", 0.0) or 0.0
                                                )
                                                S._execution_drift_stats["last_reanchor_rate"] = float(
                                                    drift_summary.get("reanchor_rate", 0.0) or 0.0
                                                )
                                                if bool(drift_summary.get("breach", False)):
                                                    S._execution_drift_stats["breach_count"] = int(
                                                        S._execution_drift_stats.get("breach_count", 0) or 0
                                                    ) + 1
                                                    logging.warning(
                                                        "[EXEC-DRIFT] breach symbol=%s reason=%s mean_slip_pts=%.3f wrong_side_rate=%.3f reanchor_rate=%.3f",
                                                        symbol,
                                                        drift_summary.get("reason"),
                                                        float(drift_summary.get("slippage_mean_points", 0.0) or 0.0),
                                                        float(drift_summary.get("wrong_side_rate", 0.0) or 0.0),
                                                        float(drift_summary.get("reanchor_rate", 0.0) or 0.0),
                                                    )
                                                if bool(drift_summary.get("force_shadow", False)):
                                                    if not bool(S._execution_drift_state.get("shadow_forced", False)):
                                                        try:
                                                            write_control_state(
                                                                True,
                                                                updated_by="execution_drift_guard",
                                                                reason=f"execution_drift_breach:{drift_summary.get('reason')}",
                                                                mode="shadow",
                                                            )
                                                            S._execution_drift_state["shadow_forced"] = True
                                                            S._execution_drift_stats["forced_shadow_count"] = int(
                                                                S._execution_drift_stats.get("forced_shadow_count", 0)
                                                                or 0
                                                            ) + 1
                                                            logging.warning(
                                                                "[EXEC-DRIFT] forcing runtime mode to SHADOW due to drift breach"
                                                            )
                                                        except Exception:
                                                            record_exception(
                                                                "live.scan_pipeline.run_scan_cycle",
                                                                operation="execution_drift_force_shadow_write_control_state",
                                                                logger=logging.getLogger(__name__),
                                                                symbol=symbol,
                                                                timeframe=primary_tf,
                                                                recoverable=True,
                                                            )
                                        except Exception:
                                            record_exception(
                                                "live.scan_pipeline.run_scan_cycle",
                                                operation="update_execution_drift",
                                                logger=logging.getLogger(__name__),
                                                symbol=symbol,
                                                timeframe=primary_tf,
                                                recoverable=True,
                                            )
                                        try:
                                            if live_ticket is not None:
                                                appended = _append_active_trade_if_absent({
                                                    'symbol': symbol,
                                                    'type': str(action).upper(),
                                                    'entry': float(canonical_entry if canonical_entry is not None else entry_val),
                                                    'entry_price': float(canonical_entry if canonical_entry is not None else entry_val),
                                                    'signal_entry': float(signal_entry) if signal_entry is not None else None,
                                                    'fill_price_open': float(canonical_entry if canonical_entry is not None else entry_val),
                                                    'sl': float(final_sl if final_sl is not None else (sl_val or 0.0)),
                                                    'tp': float(final_tp if final_tp is not None else (tp_val or 0.0)),
                                                    'initial_sl': float(sl_val or 0.0),
                                                    'signal_id': getattr(sig, 'signal_id', None),
                                                    'tg_msg_id': None,
                                                    'position_ticket': live_ticket,
                                                    'volume': float(vol),
                                                    'risk_percent': float(signal_risk_percent),
                                                    'partial_taken': False,
                                                    'timestamp': datetime.now(timezone.utc).isoformat(),
                                                })
                                                if not appended:
                                                    logging.debug('[RACE-GUARD] Prevented duplicate live trade append for %s ticket=%s', symbol, live_ticket)
                                        except Exception:
                                            record_exception(
                                                "live.scan_pipeline.run_scan_cycle",
                                                operation="append_live_trade",
                                                logger=logging.getLogger(__name__),
                                                symbol=symbol,
                                                timeframe=primary_tf,
                                                recoverable=True,
                                            )
                                    logging.info('[EXEC][LIVE] mode=LIVE symbol=%s lot=%s risk_percent=%s score=%s result=%s', symbol, vol, signal_risk_percent, getattr(sig, 'confidence_score', None), exec_res)
                            except Exception:
                                record_exception(
                                    "live.scan_pipeline.run_scan_cycle",
                                    operation="execute_order",
                                    logger=logging.getLogger(__name__),
                                    symbol=symbol,
                                    timeframe=primary_tf,
                                    recoverable=True,
                                )
                                continue
                    else:
                        if verbose:
                            logging.debug('[SCAN] %s: No signals', symbol)
                else:
                    logging.warning('[SCAN] %s: No market data', symbol)
            
            except Exception:
                record_exception(
                    "live.scan_pipeline.run_scan_cycle",
                    operation="analyze_symbol",
                    logger=logging.getLogger(__name__),
                    symbol=symbol,
                    timeframe=scan_tf,
                    recoverable=True,
                )
                continue
        
        # Adaptive strictness has been retired with the legacy scoring path.

        logging.info(
            '[HEARTBEAT] Scan complete: %d signals generated (detected=%d accepted=%d)',
            signals_count,
            int(cycle_detected_signals),
            int(cycle_accepted_signals),
        )
    
    except Exception:
        record_exception(
            "live.scan_pipeline.run_scan_cycle",
            operation="run_cycle_outer",
            logger=logging.getLogger(__name__),
            recoverable=True,
        )
    
    return signals_count


