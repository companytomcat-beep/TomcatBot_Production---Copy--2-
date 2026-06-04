"""Active trade management loop."""
import logging
from typing import Any

from core import config_loader
from core.exception_hygiene import record_exception
from live import state as S

def manage_active_trades(engine_obj: Any, verbose: bool = False) -> None:
    """Manage active trade positions: check Take Profit, trailing Stop Loss, partial TP."""
    try:
        global _last_management_tf_logged, _last_trade_mgr_log_at, _last_trade_mgr_count
        active_snapshot = _active_trades_snapshot()
        if len(active_snapshot) == 0:
            if verbose:
                logging.debug('[TRADE_MGR] No active trades')
            return

        now_utc = datetime.now(timezone.utc)
        current_count = int(len(active_snapshot))
        should_log_info = False
        if _last_trade_mgr_count is None or _last_trade_mgr_count != current_count:
            should_log_info = True
        elif _last_trade_mgr_log_at is None:
            should_log_info = True
        elif (now_utc - _last_trade_mgr_log_at).total_seconds() >= 60.0:
            should_log_info = True

        if should_log_info:
            logging.info('[TRADE_MGR] Managing %d active trade(s)', current_count)
            _last_trade_mgr_log_at = now_utc
        else:
            logging.debug('[TRADE_MGR] Managing %d active trade(s)', current_count)
        _last_trade_mgr_count = current_count
        from execution_layer.trade_guardian import manage_open_positions
        
        cfg = config_loader.config.load() or {}
        execution_cfg = cfg.get('execution', {})
        dry_mode = bool(execution_cfg.get('dry_run_orders', False))
        try:
            control_state = read_control_state()
        except Exception:
            control_state = {"enabled": True, "mode": "live"}
        control_mode = str(control_state.get("mode", "live") or "live").strip().lower()
        if control_mode not in ("live", "shadow"):
            control_mode = "live"
        if control_mode == "shadow":
            dry_mode = True
        trail_atr_multiplier = float(execution_cfg.get('trail_atr_multiplier', 0.2))
        atr_window = int(execution_cfg.get('atr_window', 14))
        partial_tp_pct = float(execution_cfg.get('partial_tp_pct', 0.5))
        partial_rr = float(execution_cfg.get('partial_rr', 2.0))
        be_enabled = bool(execution_cfg.get('be_enabled', True))
        be_trigger_rr = float(execution_cfg.get('be_trigger_rr', 1.0))
        be_offset_ticks = int(execution_cfg.get('be_offset_ticks', 0))
        trailing_enabled = bool(execution_cfg.get('trailing_enabled', True))
        trailing_start_rr = float(execution_cfg.get('trailing_start_rr', 0.0))
        trailing_step_rr = float(execution_cfg.get('trailing_step_rr', 0.0))
        time_mgmt_cfg = {
            'time_mgmt_enabled': bool(execution_cfg.get('time_mgmt_enabled', False)),
            'time_mgmt_entry_tf_only': bool(execution_cfg.get('time_mgmt_entry_tf_only', True)),
            'time_mgmt_grace_bars': int(execution_cfg.get('time_mgmt_grace_bars', 12)),
            'time_mgmt_protection_bars': int(execution_cfg.get('time_mgmt_protection_bars', 24)),
            'time_mgmt_hard_bars': int(execution_cfg.get('time_mgmt_hard_bars', 48)),
            'time_mgmt_allow_loss_exit': bool(execution_cfg.get('time_mgmt_allow_loss_exit', False)),
            'time_mgmt_max_loss_r_multiple': float(execution_cfg.get('time_mgmt_max_loss_r_multiple', 0.2)),
            'time_mgmt_min_progress_r': float(execution_cfg.get('time_mgmt_min_progress_r', 0.2)),
        }
        verbose_management_logs = bool(execution_cfg.get('verbose_management_logs', False))
        tf_cfg = config_loader.resolve_timeframes(cfg)
        entry_tf_cfg = str(tf_cfg.get('entry_tf') or 'M15').upper()
        management_tf = _resolve_management_timeframe(cfg)
        if _last_management_tf_logged != management_tf:
            logging.info('[TRADE_MGR] management timeframe=%s', management_tf)
            _last_management_tf_logged = management_tf

        # In live mode, drop locally persisted trades that are already closed on broker.
        if not dry_mode and engine_obj is not None and hasattr(engine_obj, 'get_open_positions'):
            try:
                broker_positions = engine_obj.get_open_positions()
                open_tickets = {str(p.get('ticket')) for p in broker_positions if p.get('ticket') is not None}
                stale_tickets = [
                    t.get('position_ticket')
                    for t in _active_trades_snapshot()
                    if t.get('position_ticket') is not None and str(t.get('position_ticket')) not in open_tickets
                ]
                removed = _remove_active_trades_by_tickets(stale_tickets, context='manage_active_prune')
                if removed:
                    for t in removed:
                        try:
                            completed_trades.append(dict(t))
                        except Exception:
                            record_exception(
                                "live.trade_lifecycle.manage_active_trades",
                                operation="append_completed_trade",
                                logger=logging.getLogger(__name__),
                                symbol=str(t.get("symbol") or ""),
                                timeframe=management_tf,
                                recoverable=True,
                            )
                        try:
                            if state_mgr is not None:
                                state_mgr.remove_trade(str(t.get('position_ticket')))
                        except Exception:
                            record_exception(
                                "live.trade_lifecycle.manage_active_trades",
                                operation="remove_state_trade",
                                logger=logging.getLogger(__name__),
                                symbol=str(t.get("symbol") or ""),
                                timeframe=management_tf,
                                recoverable=True,
                                extra={"ticket": t.get("position_ticket")},
                            )
                    logging.info('[TRADE_MGR] Removed %d stale local trade(s) already closed on broker', len(removed))
            except Exception:
                record_exception(
                    "live.trade_lifecycle.manage_active_trades",
                    operation="sync_with_broker_open_positions",
                    logger=logging.getLogger(__name__),
                    timeframe=management_tf,
                    recoverable=True,
                )
        
        if engine_obj and hasattr(engine_obj, 'fetch_symbol_data'):
            by_symbol = {}
            for t in _active_trades_snapshot():
                sym = t.get('symbol')
                if sym:
                    by_symbol.setdefault(sym, []).append(t)

            for symbol, symbol_trades in by_symbol.items():
                try:
                    df = engine_obj.fetch_symbol_data(
                        symbol,
                        management_tf,
                        closed_only=True,
                        incremental=bool(execution_cfg.get("incremental_data_enabled", False)),
                    )
                except TypeError:
                    df = engine_obj.fetch_symbol_data(symbol, management_tf)
                if df is None or len(df) == 0:
                    continue
                tick_size = None
                try:
                    if hasattr(engine_obj, 'get_symbol_info'):
                        sinfo = engine_obj.get_symbol_info(symbol)
                        if isinstance(sinfo, dict):
                            tick_size = (
                                sinfo.get('trade_tick_size')
                                or sinfo.get('tick_size')
                                or sinfo.get('point')
                            )
                        else:
                            tick_size = (
                                getattr(sinfo, 'trade_tick_size', None)
                                or getattr(sinfo, 'tick_size', None)
                                or getattr(sinfo, 'point', None)
                            )
                except Exception:
                    record_exception(
                        "live.trade_lifecycle.manage_active_trades",
                        operation="get_symbol_info_for_tick_size",
                        logger=logging.getLogger(__name__),
                        symbol=symbol,
                        timeframe=management_tf,
                        recoverable=True,
                    )
                    tick_size = None

                updated_symbol_trades = manage_open_positions(
                    symbol_trades, df,
                    trail_atr_multiplier=trail_atr_multiplier,
                    atr_window=atr_window,
                    engine=engine_obj,
                    partial_tp_pct=partial_tp_pct,
                    partial_rr=partial_rr,
                    be_enabled=be_enabled,
                    be_trigger_rr=be_trigger_rr,
                    be_offset_ticks=be_offset_ticks,
                    trailing_enabled=trailing_enabled,
                    trailing_start_rr=trailing_start_rr,
                    trailing_step_rr=trailing_step_rr,
                    tick_size=tick_size,
                    time_mgmt_cfg=time_mgmt_cfg,
                    management_timeframe=management_tf,
                    entry_timeframe=entry_tf_cfg,
                    verbose_management_logs=verbose_management_logs,
                )

                for old_trade, new_trade in zip(symbol_trades, updated_symbol_trades):
                    # Propagate SL/TP changes to broker before updating local state.
                    try:
                        old_sl = old_trade.get('sl')
                        old_tp = old_trade.get('tp')
                        new_sl = new_trade.get('sl')
                        new_tp = new_trade.get('tp')
                        changed = (old_sl != new_sl) or (old_tp != new_tp)
                        ticket = new_trade.get('position_ticket') or old_trade.get('position_ticket')
                        if changed and ticket is not None and hasattr(engine_obj, 'modify_position'):
                            try:
                                engine_obj.modify_position(ticket, sl=new_sl, tp=new_tp)
                            except Exception:
                                record_exception(
                                    "live.trade_lifecycle.manage_active_trades",
                                    operation="sync_sltp_to_broker",
                                    logger=logging.getLogger(__name__),
                                    symbol=symbol,
                                    timeframe=management_tf,
                                    recoverable=True,
                                    extra={"ticket": ticket},
                                )
                    except Exception:
                        record_exception(
                            "live.trade_lifecycle.manage_active_trades",
                            operation="prepare_sltp_sync",
                            logger=logging.getLogger(__name__),
                            symbol=symbol,
                            timeframe=management_tf,
                            recoverable=True,
                        )
                    ticket = new_trade.get('position_ticket') or old_trade.get('position_ticket')
                    if not _update_active_trade_by_ticket(ticket, new_trade):
                        logging.debug('[RACE-GUARD] Skipped active trade update; ticket not found (%s)', ticket)

            if verbose:
                logging.info('[TRADE_MGR] Updated trades')
    
    except Exception:
        record_exception(
            "live.trade_lifecycle.manage_active_trades",
            operation="manage_active_outer",
            logger=logging.getLogger(__name__),
            recoverable=True,
        )


