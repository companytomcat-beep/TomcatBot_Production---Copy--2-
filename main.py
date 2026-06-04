"""TomcatBot v1.0 Production Entry Point."""
import os
import sys
import threading
import argparse
import logging
from typing import Optional, Any, List

from utils import NullEngine, NullDatabase
from core.database_manager import DatabaseManager
from core import config_loader
from core.mt5_manager import init_engine
from core.orchestrator import run_orchestrator
from core.exception_hygiene import record_exception
from core.news_filter import start_background_refresh

from live import state as live_state
from live.scan_pipeline import run_scan_cycle as run_cycle
from live.trade_lifecycle import manage_active_trades
from live.state import (
    BASE_DIR,
    trim_log,
    load_bot_state,
    save_bot_state,
    _active_trades_guard,
    _cleanup_process_resources,
    _request_async_shutdown,
    _resolve_management_timeframe,
    _resolve_scan_timeframe,
    _append_active_trade_if_absent,
    _active_trades_snapshot,
    _active_trades_stats,
    _bump_post_fill_stat,
)

engine = live_state.engine
db = live_state.db
state_mgr = live_state.state_mgr
active_trades = live_state.active_trades
_stop_event = live_state._stop_event
shutdown_flag = live_state.shutdown_flag
_post_fill_stats = live_state._post_fill_stats

def main() -> None:
    """Lightweight entry point: parse args, setup subsystems, restore state, run orchestrator."""
    global engine, db, state_mgr, active_trades, shutdown_flag, once_mode
    
    # Parse command-line arguments
    parser = argparse.ArgumentParser(description='TomcatBot v1.0 Trading Engine')
    parser.add_argument('--once', action='store_true', help='Run one scan cycle then exit')
    parser.add_argument('--interval', type=int, default=60, help='Seconds between scan cycles')
    parser.add_argument('--verbose', action='store_true', help='Verbose console output')
    parser.add_argument('--dry-run', action='store_true', help='Skip Telegram notifications')
    parser.add_argument('--dry-run-orders', dest='dry_run_orders', action='store_const', const=True, default=None, help='Force dry-run order execution (overrides config)')
    parser.add_argument('--no-dry-run-orders', dest='dry_run_orders', action='store_const', const=False, help='Force live order execution (overrides config)')
    parser.add_argument('--skip-mt5', action='store_true', help='Use cached data instead of MT5')
    args = parser.parse_args()
    once_mode = bool(args.once)
    
    try:
        # Best-effort stale pidfile cleanup only (never kill external processes here).
        try:
            stale_pidfile = os.path.join(BASE_DIR, 'bot.pid')
            if os.path.exists(stale_pidfile):
                try:
                    with open(stale_pidfile, 'r', encoding='utf-8') as f:
                        raw_pid = f.read().strip()
                    old_pid = int(raw_pid)
                except Exception:
                    record_exception(
                        "main.main",
                        operation="read_stale_pidfile",
                        logger=logging.getLogger(__name__),
                        recoverable=True,
                        extra={"pidfile": stale_pidfile},
                    )
                    old_pid = None

                if old_pid is None or old_pid == os.getpid():
                    try:
                        os.remove(stale_pidfile)
                    except Exception:
                        record_exception(
                            "main.main",
                            operation="remove_stale_pidfile",
                            logger=logging.getLogger(__name__),
                            recoverable=True,
                            extra={"pidfile": stale_pidfile},
                        )
                else:
                    try:
                        os.kill(old_pid, 0)
                    except Exception:
                        try:
                            os.remove(stale_pidfile)
                        except Exception:
                            record_exception(
                                "main.main",
                                operation="remove_dead_process_pidfile",
                                logger=logging.getLogger(__name__),
                                recoverable=True,
                                extra={"pidfile": stale_pidfile, "old_pid": old_pid},
                            )
        except Exception:
            record_exception(
                "main.main",
                operation="stale_pidfile_cleanup",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )

        # Setup logging via startup_manager
        from core.startup_manager import (
            setup_logging, init_state_manager, restore_active_trades,
            setup_shutdown_handlers, setup_pidfile, startup_notify
        )
        import threading
        
        log_path = setup_logging(BASE_DIR, trim_log_fn=trim_log)
        print('[BOOT] Logging initialized')
        
        # Initialize engine with 30s timeout for MT5
        print('[BOOT] [01/07] Initializing engine...')
        logging.info('[BOOT] Starting engine initialization')
        engine_result: List[Any] = [None]
        def _init_engine_thread():
            try:
                engine_result[0] = init_engine(args.skip_mt5, BASE_DIR)
            except Exception:
                record_exception(
                    "main.main",
                    operation="init_engine_thread",
                    logger=logging.getLogger(__name__),
                    recoverable=True,
                    extra={"skip_mt5": bool(args.skip_mt5)},
                )
                engine_result[0] = NullEngine()
        
        engine_thread = threading.Thread(target=_init_engine_thread, daemon=True)
        engine_thread.start()
        timeout = 5 if args.skip_mt5 else 30
        engine_thread.join(timeout=timeout)
        if engine_thread.is_alive():
            logging.warning('[BOOT] Engine init timed out after %ds, using NullEngine', timeout)
            live_state.engine = NullEngine()
        else:
            live_state.engine = engine_result[0] or NullEngine()
        engine = live_state.engine
        try:
            start_background_refresh()
        except Exception:
            record_exception(
                "main.main",
                operation="start_news_background_refresh",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        print('[BOOT] [02/07] Engine ready')
        
        # Notifier removed; using logging instead
        print('[BOOT] [02/07] Notifier disabled; using logs')
        
        # Initialize database (10s timeout)
        print('[BOOT] [03/07] Initializing database...')
        logging.info('[BOOT] Starting database initialization')
        db_result: List[Any] = [None]
        def _init_db():
            try:
                db_result[0] = DatabaseManager(os.path.join(BASE_DIR, 'bot_data.db'))
            except Exception:
                record_exception(
                    "main.main",
                    operation="init_db_thread",
                    logger=logging.getLogger(__name__),
                    recoverable=True,
                )
                db_result[0] = NullDatabase()
        
        db_thread = threading.Thread(target=_init_db, daemon=True)
        db_thread.start()
        db_thread.join(timeout=10)
        live_state.db = db_result[0] or NullDatabase()
        db = live_state.db
        print('[BOOT] [04/07] Database ready')
        
        # Initialize state manager and restore persisted trades
        print('[BOOT] [04/07] Initializing state manager...')
        logging.info('[BOOT] Initializing state manager')
        live_state.state_mgr = init_state_manager(BASE_DIR, config_loader)
        state_mgr = live_state.state_mgr
        restored = restore_active_trades(state_mgr)
        if restored:
            with _active_trades_guard('restore_active_trades'):
                live_state.active_trades.extend(restored)
                active_trades = live_state.active_trades
        load_bot_state()  # Restore last_daily_report_date
        logging.info('[BOOT] Restored %d active trades', len(restored) if restored else 0)
        print('[BOOT] [05/07] State manager ready')
        
        # Setup graceful shutdown (registers atexit + signal handlers)
        print('[BOOT] [05/07] Setting up shutdown handlers...')
        logging.info('[BOOT] Registering signal handlers and atexit')
        pidfile = setup_shutdown_handlers(
            BASE_DIR,
            engine,
            db,
            state_mgr,
            active_trades,
            active_trades_lock=_active_trades_lock,
            shutdown_event=_stop_event,
        )
        print('[BOOT] [06/07] Shutdown handlers registered')
        
        # Check single-instance lock
        if not setup_pidfile(pidfile, args.interval):
            return
        
        # Notify system online (skip if dry-run)
        print('[BOOT] [06/07] Sending startup notification...')
        logging.info('[BOOT] Sending system online notification (log only)')
        startup_notify(args.dry_run)
        
        # Ensure config is re-read (support runtime toggles)
        print('[BOOT] [07/07] Loading configuration...')
        logging.info('[BOOT] Loading config and symbols')
        try:
            config_loader.config._loaded = False
        except Exception:
            record_exception(
                "main.main",
                operation="reset_config_loader_cache",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        # Load symbols from config
        cfg = config_loader.config.load() or {}
        # CLI override of execution.dry_run_orders must take precedence
        try:
            if args.dry_run_orders is not None:
                if not isinstance(cfg, dict):
                    cfg = {}
                exec_block = cfg.get('execution', {}) or {}
                exec_block['dry_run_orders'] = bool(args.dry_run_orders)
                cfg['execution'] = exec_block
                # push override into singleton cache
                try:
                    config_loader.config._data = cfg
                except Exception:
                    record_exception(
                        "main.main",
                        operation="apply_cli_dry_run_override_to_cache",
                        logger=logging.getLogger(__name__),
                        recoverable=True,
                    )
        except Exception:
            record_exception(
                "main.main",
                operation="apply_cli_dry_run_override",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        try:
            pg_summary = evaluate_live_promotion_guard(cfg if isinstance(cfg, dict) else {})
            if bool(pg_summary.get("enabled", False)) and not bool(pg_summary.get("allow_live", True)):
                fail_mode = str(pg_summary.get("fail_mode", "FORCE_SHADOW")).upper()
                reason = f"promotion_gate:{pg_summary.get('reason')} decision={pg_summary.get('decision')} source={pg_summary.get('source')}"
                if fail_mode == "DISABLE_BOT":
                    write_control_state(
                        False,
                        updated_by="promotion_gate_guard",
                        reason=reason,
                        mode="shadow",
                    )
                    logging.error("[PROMOTION-GATE] live blocked -> bot disabled (%s)", reason)
                else:
                    write_control_state(
                        True,
                        updated_by="promotion_gate_guard",
                        reason=reason,
                        mode="shadow",
                    )
                    logging.warning("[PROMOTION-GATE] live blocked -> forcing SHADOW mode (%s)", reason)
            elif bool(pg_summary.get("enabled", False)):
                logging.info(
                    "[PROMOTION-GATE] allow_live=%s decision=%s source=%s",
                    bool(pg_summary.get("allow_live", True)),
                    pg_summary.get("decision"),
                    pg_summary.get("source"),
                )
        except Exception:
            record_exception(
                "main.main",
                operation="evaluate_live_promotion_guard",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        symbols: List[str] = cfg.get('symbols', [])
        try:
            tf_cfg = config_loader.resolve_timeframes(cfg)
            blueprint_enabled = bool(is_primary_strategy_enabled(cfg if isinstance(cfg, dict) else {}))
            logging.info(
                '[INIT] Strategy=BLUEPRINT_ONLY enabled=%s trend=%s confirm=%s/%s entry=%s',
                blueprint_enabled,
                str(tf_cfg.get('trend_tf') or 'H4').upper(),
                str(tf_cfg.get('confirm_tf') or 'H1').upper(),
                bool(tf_cfg.get('confirm_tf_enabled', False)),
                str(tf_cfg.get('entry_tf') or 'M15').upper(),
            )
            try:
                contract = config_loader.resolve_config_contracts(cfg if isinstance(cfg, dict) else {})
                for line in config_loader.render_config_contract_summary(contract):
                    logging.info(line)
            except Exception:
                record_exception(
                    "main.main",
                    operation="render_config_contract_summary",
                    logger=logging.getLogger(__name__),
                    recoverable=True,
                )
        except Exception:
            logging.exception('[INIT] Failed to resolve strategy summary')
        logging.info('[INIT] Loaded %d symbols from config', len(symbols))
        print(f'[BOOT] [07/07] Ready! Loaded {len(symbols)} symbols')
        logging.info('[BOOT] ========== STARTUP COMPLETE ==========')
        logging.info('[INIT] Loaded %d symbols from config: %s', len(symbols), symbols[:5] if len(symbols) > 5 else symbols)
        try:
            if hasattr(engine, "ensure_symbols_selected"):
                select_map = engine.ensure_symbols_selected(symbols)
                selected_ok = sum(1 for ok in select_map.values() if bool(ok))
                logging.info(
                    "[INIT] Symbol selection requested ok=%d/%d",
                    selected_ok,
                    len(select_map),
                )
        except Exception:
            record_exception(
                "main.main",
                operation="ensure_symbols_selected",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        try:
            execution_cfg = cfg.get("execution", {}) if isinstance(cfg, dict) else {}
            tick_feed_enabled = bool(execution_cfg.get("tick_feed_enabled", False))
            tick_poll_interval = float(execution_cfg.get("tick_poll_interval_sec", 0.5))
            if tick_feed_enabled and hasattr(engine, "start_tick_feed"):
                started = bool(engine.start_tick_feed(symbols=symbols, interval_sec=tick_poll_interval))
                logging.info(
                    "[INIT] Tick feed enabled=%s started=%s interval=%.3fs symbols=%d",
                    tick_feed_enabled,
                    started,
                    tick_poll_interval,
                    len(symbols),
                )
        except Exception:
            record_exception(
                "main.main",
                operation="start_tick_feed",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        try:
            execution_cfg = cfg.get("execution", {}) if isinstance(cfg, dict) else {}
            mt5_history_export_enabled = bool(execution_cfg.get("mt5_history_export_enabled", False))
            mt5_history_export_interval = float(execution_cfg.get("mt5_history_export_interval_sec", 60.0))
            mt5_history_export_output_dir = str(
                execution_cfg.get("mt5_history_export_output_dir", "runtime/mt5_history") or "runtime/mt5_history"
            )
            mt5_history_export_positions = bool(execution_cfg.get("mt5_history_export_positions_enabled", True))
            if mt5_history_export_enabled:
                exporter = MT5HistoryExporter(
                    engine,
                    output_dir=mt5_history_export_output_dir,
                    interval_sec=mt5_history_export_interval,
                    stop_event=_stop_event,
                    export_positions_snapshot=mt5_history_export_positions,
                )
                started = bool(exporter.start())
                logging.info(
                    "[INIT] MT5 history export enabled=%s started=%s interval=%.1fs out=%s positions=%s",
                    mt5_history_export_enabled,
                    started,
                    mt5_history_export_interval,
                    mt5_history_export_output_dir,
                    mt5_history_export_positions,
                )
        except Exception:
            record_exception(
                "main.main",
                operation="start_mt5_history_exporter",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        
        # Run core loop(s)
        if args.once:
            # Single cycle: run_cycle then exit
            try:
                run_cycle(engine, symbols, verbose=args.verbose)
            except Exception:
                record_exception(
                    "main.main",
                    operation="once_run_cycle",
                    logger=logging.getLogger(__name__),
                    recoverable=True,
                )
            finally:
                shutdown_flag = True
                _stop_event.set()
                _request_async_shutdown(timeout=2.0)
                _cleanup_process_resources(pidfile=pidfile)
            return
        else:
            # Continuous mode: delegate to orchestrator
            run_orchestrator(
                run_cycle,
                manage_active_trades,
                engine,
                symbols,
                args,
                log_path,
                trim_log,
                config_loader.config,
                stop_event=_stop_event,
            )
            shutdown_flag = True
            _stop_event.set()
            _request_async_shutdown(timeout=2.0)
            _cleanup_process_resources(pidfile=pidfile)
            return
    
    except KeyboardInterrupt:
        print('\n[STOP] Shutting down gracefully...')
        try:
            logging.info('KeyboardInterrupt: sending offline log and shutting down')
        except Exception:
            record_exception(
                "main.main",
                operation="keyboard_interrupt_log",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        shutdown_flag = True
        _stop_event.set()
        _request_async_shutdown(timeout=2.0)
        _cleanup_process_resources()
        return
    except Exception:
        record_exception(
            "main.main",
            operation="main_outer_unhandled",
            logger=logging.getLogger(__name__),
            recoverable=False,
        )
        shutdown_flag = True
        _stop_event.set()
        _request_async_shutdown(timeout=2.0)
        _cleanup_process_resources()
        raise


if __name__ == '__main__':
    try:
        main()
    except Exception:
        record_exception(
            "main.__main__",
            operation="fatal_error",
            logger=logging.getLogger(__name__),
            recoverable=False,
        )
        raise
