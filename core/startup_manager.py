import os
import logging
import atexit
import signal
import threading
from typing import Any, List, Dict, Tuple, Optional
from datetime import datetime
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)


def setup_logging(base_dir: str, trim_log_fn: Any = None) -> str:
    """Configure logging to file with Tehran timestamps. Returns log_path."""
    from utils import TehranFormatter
    logger_root = logging.getLogger()
    logger_root.setLevel(logging.INFO)
    logs_dir = os.path.join(base_dir, 'logs')
    try:
        os.makedirs(logs_dir, exist_ok=True)
    except Exception:
        pass
    log_path = os.path.join(logs_dir, 'bot_log.txt')
    # trim log at startup if function provided
    if trim_log_fn is not None:
        try:
            trim_log_fn(log_path, max_lines=10000)
        except Exception:
            pass
    fh = logging.FileHandler(log_path, encoding='utf-8')
    fmt = '[%(asctime)s] %(levelname)s: %(message)s'
    fh.setFormatter(TehranFormatter(fmt=fmt, datefmt='%Y-%m-%d %H:%M:%S %Z'))
    logger_root.handlers = []
    logger_root.addHandler(fh)
    return log_path


def init_state_manager(base_dir: str, config_loader: Any):
    """Initialize state manager using configured DB path."""
    try:
        from core.state_manager import get_state_manager
        try:
            cfg = config_loader.config.load() if config_loader is not None else {}
        except Exception:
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
        logger.exception('Failed to init state manager')
        return None


def restore_active_trades(state_mgr: Any) -> List[Dict[str, Any]]:
    """Restore persisted open trades from state manager."""
    active_trades = []
    try:
        if state_mgr is not None:
            loaded = state_mgr.get_open_trades()
            if loaded:
                for t in loaded:
                    try:
                        ticket = t.get('ticket')
                        ticket_val = None
                        try:
                            ticket_val = int(ticket)
                        except Exception:
                            ticket_val = ticket
                        pos = {
                            'symbol': t.get('symbol'),
                            'type': 'BUY' if (t.get('entry') and t.get('tp') and float(t.get('tp')) > float(t.get('entry'))) else 'SELL',
                            'entry': t.get('entry'),
                            'sl': t.get('sl'),
                            'tp': t.get('tp'),
                            'signal_id': None,
                            'tg_msg_id': None,
                            'position_ticket': ticket_val,
                            'volume': t.get('volume'),
                            'partial_taken': bool(t.get('partial_taken')),
                            'timestamp': t.get('opened_at')
                        }
                        active_trades.append(pos)
                    except Exception:
                        logger.exception('Failed to restore persisted trade %s', t)
                logger.info('Restored %s persisted open trades into active_trades', len(loaded))
    except Exception:
        logger.exception('Failed to restore persisted open trades at startup')
    return active_trades


def setup_shutdown_handlers(base_dir: str, engine: Any, db: Any, state_mgr: Any, active_trades: List[Dict[str, Any]]) -> str:
    """Register graceful shutdown (atexit + signal handlers). Returns pidfile_path."""
    pidfile = os.path.join(base_dir, 'bot.pid')

    def safe_shutdown() -> None:
        try:
            logger.info('Safe shutdown: notifier removed, proceeding with engine/db cleanup')
        except Exception:
            pass
        try:
            if engine:
                try:
                    engine.shutdown()
                except Exception:
                    pass
        except Exception:
            pass
        try:
            if db:
                try:
                    db.close()
                except Exception:
                    pass
        except Exception:
            pass
        try:
            if os.path.exists(pidfile):
                os.remove(pidfile)
        except Exception:
            pass

    # Persist active trades before shutdown
    def persist_trades() -> None:
        try:
            if state_mgr is None:
                return
            for t in list(active_trades):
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
                        'metadata': {'partial_taken': t.get('partial_taken', False)},
                        'partial_taken': 1 if t.get('partial_taken') else 0,
                        'opened_at': t.get('timestamp') or datetime.now(__import__('datetime').timezone.utc).isoformat()
                    })
                except Exception:
                    logger.exception('Failed persisting trade %s', t)
        except Exception:
            logger.exception('Failed during shutdown persistence')

    atexit.register(persist_trades)
    atexit.register(safe_shutdown)
    # Stronger signal handling: ensure shutdown proceeds and force-exit if it hangs
    def _signal_handler(signum, frame):
        logger.info('Received signal %s, initiating graceful shutdown', signum)

        def _do_shutdown():
            try:
                persist_trades()
            except Exception:
                logger.exception('Error persisting trades during signal shutdown')
            try:
                safe_shutdown()
            except Exception:
                logger.exception('Error during safe_shutdown in signal handler')

        # run shutdown in a separate thread so signal handler returns quickly
        t = threading.Thread(target=_do_shutdown, name='shutdown-thread', daemon=True)
        t.start()

        # schedule a forced exit if shutdown does not complete in time
        def _force_exit():
            logger.warning('Forced exit triggered after shutdown timeout')
            try:
                os._exit(1)
            except Exception:
                pass

        timer = threading.Timer(5.0, _force_exit)
        timer.daemon = True
        timer.start()

        # Also attempt to trigger async runtime shutdown if available
        try:
            from core import async_runtime
            try:
                async_runtime.initiate_shutdown_from_signal(timeout=5.0)
            except Exception:
                logger.exception('Failed to initiate async runtime shutdown from signal')
        except Exception:
            pass

    # Register OS signals
    try:
        signal.signal(signal.SIGINT, _signal_handler)
        signal.signal(signal.SIGTERM, _signal_handler)
    except Exception:
        logger.exception('Failed to register signal handlers')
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
                except Exception:
                    pass
            except Exception:
                pass
        with open(pidfile, 'w', encoding='utf-8') as f:
            f.write(str(os.getpid()))
        logger.info('Started bot with pid %s and interval %s', os.getpid(), interval)
        print(f"[START] PID: {os.getpid()} | Interval: {interval} seconds")
        return True
    except Exception:
        logger.exception('Failed to create pidfile')
        return False


def startup_notify(dry_run: bool):
    """Log startup notification (notifier removed)."""
    try:
        if not dry_run:
            logger.info('Startup: system online (notifier removed)')
        else:
            print('[NOTIFIER][DRY] Skipping System Online message (dry-run)')
    except Exception:
        logger.exception('Startup notify log failed')
