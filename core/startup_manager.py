import os
import logging
import atexit
import signal
import threading
from typing import Any, List, Dict, Tuple, Optional
from datetime import datetime
from zoneinfo import ZoneInfo
from core.exception_hygiene import record_exception

logger = logging.getLogger(__name__)


def setup_logging(base_dir: str, trim_log_fn: Any = None) -> str:
    """Configure logging to file with Tehran timestamps. Returns log_path."""
    from utils import TehranFormatter
    from core.colored_logger import SignalConsoleFormatter
    logger_root = logging.getLogger()
    logger_root.setLevel(logging.INFO)
    logs_dir = os.path.join(base_dir, 'logs')
    try:
        os.makedirs(logs_dir, exist_ok=True)
    except OSError:
        record_exception(
            "core.startup_manager.setup_logging",
            operation="create_logs_dir",
            logger=logger,
            recoverable=True,
            extra={"logs_dir": logs_dir},
        )
    log_path = os.path.join(logs_dir, 'bot_log.txt')
    # trim log at startup if function provided
    if trim_log_fn is not None:
        try:
            trim_log_fn(log_path, max_lines=10000)
        except Exception:
            record_exception(
                "core.startup_manager.setup_logging",
                operation="trim_startup_log",
                logger=logger,
                recoverable=True,
                extra={"log_path": log_path},
            )
    fh = logging.FileHandler(log_path, encoding='utf-8')
    fmt = '[%(asctime)s] %(levelname)s: %(message)s'
    fh.setFormatter(TehranFormatter(fmt=fmt, datefmt='%Y-%m-%d %H:%M:%S %Z'))
    ch = logging.StreamHandler()
    # Keep plain message body; color is injected by formatter only for signal records.
    ch.setFormatter(SignalConsoleFormatter(fmt=fmt))
    logger_root.handlers = []
    logger_root.addHandler(fh)
    logger_root.addHandler(ch)
    return log_path


def init_state_manager(base_dir: str, config_loader: Any):
    """Initialize state manager using configured DB path."""
    try:
        from core.state_manager import get_state_manager
        try:
            cfg = config_loader.config.load() if config_loader is not None else {}
        except Exception:
            record_exception(
                "core.startup_manager.init_state_manager",
                operation="load_config",
                logger=logger,
                recoverable=True,
            )
            cfg = {}
        state_db_cfg = cfg.get('state_db') if isinstance(cfg, dict) else None
        if state_db_cfg:
            if not os.path.isabs(state_db_cfg):
                state_db_path = os.path.abspath(os.path.join(base_dir, state_db_cfg))
            else:
                state_db_path = state_db_cfg
        else:
            state_db_path = os.path.join(base_dir, 'bot_state.db')
        return get_state_manager(state_db_path)
    except Exception:
        record_exception(
            "core.startup_manager.init_state_manager",
            operation="get_state_manager",
            logger=logger,
            recoverable=True,
        )
        return None


def restore_active_trades(state_mgr: Any) -> List[Dict[str, Any]]:
    """Restore persisted open trades from state manager."""
    active_trades = []
    skipped_sim = 0
    try:
        if state_mgr is not None:
            loaded = state_mgr.get_open_trades()
            if loaded:
                for t in loaded:
                    try:
                        ticket_raw = t.get('ticket')
                        ticket_str = str(ticket_raw or '').strip()
                        if ticket_str.lower().startswith('sim-'):
                            skipped_sim += 1
                            try:
                                state_mgr.remove_trade(ticket_str)
                            except Exception:
                                record_exception(
                                    "core.startup_manager.restore_active_trades",
                                    operation="remove_sim_trade_from_state",
                                    logger=logger,
                                    recoverable=True,
                                    extra={"ticket": ticket_str},
                                )
                            continue
                        metadata = t.get('metadata') if isinstance(t.get('metadata'), dict) else {}
                        fill_entry = t.get('entry')
                        signal_entry = metadata.get('signal_entry', fill_entry) if isinstance(metadata, dict) else fill_entry
                        fill_price_open = metadata.get('fill_price_open', fill_entry) if isinstance(metadata, dict) else fill_entry
                        restored_side = None
                        if isinstance(metadata, dict):
                            restored_side = metadata.get('side') or metadata.get('type')
                        if restored_side is not None:
                            restored_side = str(restored_side).upper()
                        ticket = t.get('ticket')
                        ticket_val = None
                        try:
                            ticket_val = int(ticket)
                        except (TypeError, ValueError):
                            ticket_val = ticket
                        inferred_side = 'SELL'
                        try:
                            if fill_entry is not None and t.get('tp') is not None and float(t.get('tp')) > float(fill_entry):
                                inferred_side = 'BUY'
                        except Exception:
                            inferred_side = 'SELL'
                        pos = {
                            'symbol': t.get('symbol'),
                            'type': restored_side if restored_side in ('BUY', 'SELL') else inferred_side,
                            'entry': fill_entry,
                            'entry_price': fill_entry,
                            'signal_entry': signal_entry,
                            'fill_price_open': fill_price_open,
                            'sl': t.get('sl'),
                            'tp': t.get('tp'),
                            'initial_sl': metadata.get('initial_sl') if isinstance(metadata, dict) else None,
                            'signal_id': None,
                            'tg_msg_id': None,
                            'position_ticket': ticket_val,
                            'volume': t.get('volume'),
                            'partial_taken': bool(t.get('partial_taken')),
                            'timestamp': t.get('opened_at')
                        }
                        active_trades.append(pos)
                    except Exception:
                        record_exception(
                            "core.startup_manager.restore_active_trades",
                            operation="restore_trade_row",
                            logger=logger,
                            recoverable=True,
                            extra={"trade": t},
                        )
                logger.info(
                    'Restored %s persisted open trades into active_trades (skipped_sim=%s, loaded=%s)',
                    len(active_trades),
                    skipped_sim,
                    len(loaded),
                )
    except Exception:
        record_exception(
            "core.startup_manager.restore_active_trades",
            operation="restore_open_trades",
            logger=logger,
            recoverable=True,
        )
    return active_trades


def setup_shutdown_handlers(
    base_dir: str,
    engine: Any,
    db: Any,
    state_mgr: Any,
    active_trades: List[Dict[str, Any]],
    active_trades_lock: Any = None,
    shutdown_event: Any = None,
) -> str:
    """Register graceful shutdown (atexit + signal handlers). Returns pidfile_path."""
    pidfile = os.path.join(base_dir, 'bot.pid')

    def safe_shutdown() -> None:
        try:
            logger.info('Safe shutdown: notifier removed, proceeding with engine/db cleanup')
        except Exception:
            record_exception(
                "core.startup_manager.setup_shutdown_handlers.safe_shutdown",
                operation="log_shutdown_start",
                logger=logger,
                recoverable=True,
            )
        try:
            if engine:
                try:
                    engine.shutdown()
                except Exception:
                    record_exception(
                        "core.startup_manager.setup_shutdown_handlers.safe_shutdown",
                        operation="engine_shutdown",
                        logger=logger,
                        recoverable=True,
                    )
        except Exception:
            record_exception(
                "core.startup_manager.setup_shutdown_handlers.safe_shutdown",
                operation="engine_shutdown_outer",
                logger=logger,
                recoverable=True,
            )
        try:
            if db:
                try:
                    db.close()
                except Exception:
                    record_exception(
                        "core.startup_manager.setup_shutdown_handlers.safe_shutdown",
                        operation="db_close",
                        logger=logger,
                        recoverable=True,
                    )
        except Exception:
            record_exception(
                "core.startup_manager.setup_shutdown_handlers.safe_shutdown",
                operation="db_close_outer",
                logger=logger,
                recoverable=True,
            )
        try:
            if os.path.exists(pidfile):
                os.remove(pidfile)
        except OSError:
            record_exception(
                "core.startup_manager.setup_shutdown_handlers.safe_shutdown",
                operation="remove_pidfile",
                logger=logger,
                recoverable=True,
                extra={"pidfile": pidfile},
            )

    # Persist active trades before shutdown
    def persist_trades() -> None:
        try:
            if state_mgr is None:
                return
            if active_trades_lock is not None:
                try:
                    with active_trades_lock:
                        trades_snapshot = [dict(t) for t in list(active_trades)]
                except Exception:
                    record_exception(
                        "core.startup_manager.setup_shutdown_handlers.persist_trades",
                        operation="snapshot_with_lock",
                        logger=logger,
                        recoverable=True,
                    )
                    trades_snapshot = [dict(t) for t in list(active_trades)]
            else:
                trades_snapshot = [dict(t) for t in list(active_trades)]
            for t in trades_snapshot:
                try:
                    ticket = t.get('position_ticket') or t.get('ticket')
                    if ticket is None:
                        continue
                    state_mgr.save_open_trade({
                        'ticket': ticket,
                        'symbol': t.get('symbol'),
                        'entry': t.get('entry'),
                        'sl': t.get('sl'),
                        'tp': t.get('tp'),
                        'volume': t.get('volume'),
                        'reason': str(t.get('reason', '')),
                        'status': 'open',
                        'metadata': {
                            'partial_taken': t.get('partial_taken', False),
                            'signal_entry': t.get('signal_entry'),
                            'fill_price_open': t.get('fill_price_open') or t.get('entry_price') or t.get('entry'),
                            'entry_price': t.get('entry_price') or t.get('entry'),
                            'initial_sl': t.get('initial_sl'),
                            'type': t.get('type'),
                        },
                        'partial_taken': 1 if t.get('partial_taken') else 0,
                        'opened_at': t.get('timestamp') or datetime.now(__import__('datetime').timezone.utc).isoformat()
                    })
                except Exception:
                    record_exception(
                        "core.startup_manager.setup_shutdown_handlers.persist_trades",
                        operation="save_open_trade",
                        logger=logger,
                        recoverable=True,
                        extra={"trade": t},
                    )
        except Exception:
            record_exception(
                "core.startup_manager.setup_shutdown_handlers.persist_trades",
                operation="persist_shutdown_snapshot",
                logger=logger,
                recoverable=True,
            )

    atexit.register(persist_trades)
    atexit.register(safe_shutdown)
    # Stronger signal handling: ensure shutdown proceeds and force-exit if it hangs
    def _signal_handler(signum, frame):
        logger.info('Received signal %s, initiating graceful shutdown', signum)
        try:
            if shutdown_event is not None and hasattr(shutdown_event, 'set'):
                shutdown_event.set()
        except Exception:
            record_exception(
                "core.startup_manager.setup_shutdown_handlers.signal_handler",
                operation="set_shutdown_event",
                logger=logger,
                recoverable=True,
            )

        def _do_shutdown():
            try:
                persist_trades()
            except Exception:
                record_exception(
                    "core.startup_manager.setup_shutdown_handlers.signal_handler",
                    operation="persist_trades_from_signal",
                    logger=logger,
                    recoverable=True,
                )
            try:
                safe_shutdown()
            except Exception:
                record_exception(
                    "core.startup_manager.setup_shutdown_handlers.signal_handler",
                    operation="safe_shutdown_from_signal",
                    logger=logger,
                    recoverable=True,
                )

        # run shutdown in a separate thread so signal handler returns quickly
        t = threading.Thread(target=_do_shutdown, name='shutdown-thread', daemon=True)
        t.start()

        # Also attempt to trigger async runtime shutdown if available
        try:
            from core import async_runtime
            try:
                async_runtime.initiate_shutdown_from_signal(timeout=5.0)
            except Exception:
                record_exception(
                    "core.startup_manager.setup_shutdown_handlers.signal_handler",
                    operation="initiate_async_shutdown",
                    logger=logger,
                    recoverable=True,
                )
        except Exception:
            record_exception(
                "core.startup_manager.setup_shutdown_handlers.signal_handler",
                operation="import_async_runtime",
                logger=logger,
                recoverable=True,
            )

    # Register OS signals
    try:
        signal.signal(signal.SIGINT, _signal_handler)
        signal.signal(signal.SIGTERM, _signal_handler)
        if hasattr(signal, 'SIGBREAK'):
            signal.signal(signal.SIGBREAK, _signal_handler)
    except Exception:
        record_exception(
            "core.startup_manager.setup_shutdown_handlers",
            operation="register_signal_handlers",
            logger=logger,
            recoverable=True,
        )
    return pidfile


def setup_pidfile(pidfile: str, interval: int) -> bool:
    """Check pidfile for instance lock and write current PID. Returns True if OK to proceed."""
    try:
        if os.path.exists(pidfile):
            with open(pidfile, 'r', encoding='utf-8') as f:
                old = f.read().strip()
            try:
                oldpid = int(old)
                try:
                    os.kill(oldpid, 0)
                    print(f"[LOCK] Another instance is running (pid={oldpid}). Exiting.")
                    logger.info('Another instance detected (pid=%s). Exiting.', oldpid)
                    return False
                except OSError:
                    # stale pidfile; continue and overwrite.
                    logger.info('Stale pidfile detected for pid=%s; overwriting pidfile', oldpid)
            except Exception:
                record_exception(
                    "core.startup_manager.setup_pidfile",
                    operation="parse_old_pid",
                    logger=logger,
                    recoverable=True,
                    extra={"raw_old_pid": old},
                )
        with open(pidfile, 'w', encoding='utf-8') as f:
            f.write(str(os.getpid()))
        logger.info('Started bot with pid %s and interval %s', os.getpid(), interval)
        print(f"[START] PID: {os.getpid()} | Interval: {interval} seconds")
        return True
    except Exception:
        record_exception(
            "core.startup_manager.setup_pidfile",
            operation="write_pidfile",
            logger=logger,
            recoverable=True,
            extra={"pidfile": pidfile},
        )
        return False


def startup_notify(dry_run: bool):
    """Log startup notification (notifier removed)."""
    try:
        if not dry_run:
            logger.info('Startup: system online (notifier removed)')
        else:
            print('[NOTIFIER][DRY] Skipping System Online message (dry-run)')
    except Exception:
        record_exception(
            "core.startup_manager.startup_notify",
            operation="startup_notify_log",
            logger=logger,
            recoverable=True,
            extra={"dry_run": bool(dry_run)},
        )
