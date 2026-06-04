import asyncio
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Callable, Any, List, Dict
from core.exception_hygiene import record_exception

logger = logging.getLogger(__name__)


async def _scan_and_signal_loop(
    run_cycle: Callable[..., int],
    engine: Any,
    symbols: List[str],
    interval: int,
    log_path: str,
    trim_log_fn: Callable[[str, int], None],
    args: Any,
    stop_event: Any,
):
    loop = asyncio.get_running_loop()
    sent_in_hour_local = 0
    last_hour_check_local = datetime.now(tz=ZoneInfo('Asia/Tehran'))
    while not stop_event.is_set():
        try:
            sent_this_cycle = await loop.run_in_executor(None, run_cycle, engine, symbols, args.verbose)
            sent_in_hour_local += sent_this_cycle

            try:
                if getattr(args, 'once', False):
                    logger.info('once flag detected in scan loop; exiting scan loop')
                    stop_event.set()
                    return
            except Exception:
                record_exception(
                    "core.orchestrator._scan_and_signal_loop",
                    operation="check_once_flag",
                    logger=logger,
                    recoverable=True,
                    extra={"interval": interval},
                )
        except Exception:
            record_exception(
                "core.orchestrator._scan_and_signal_loop",
                operation="run_cycle",
                logger=logger,
                recoverable=True,
                extra={"symbols_count": len(symbols), "interval": interval},
            )
            await asyncio.sleep(1)
            continue

        now_tehran = datetime.now(tz=ZoneInfo('Asia/Tehran'))
        if (now_tehran - last_hour_check_local) >= timedelta(hours=1):
            if sent_in_hour_local == 0:
                try:
                    logger.info('Hourly keepalive: no signals in last hour')
                except Exception:
                    logger.exception('Failed during hourly keepalive log')
            last_hour_check_local = now_tehran
            sent_in_hour_local = 0

        try:
            trim_log_fn(log_path, 10000)
        except Exception:
            record_exception(
                "core.orchestrator._scan_and_signal_loop",
                operation="trim_log",
                logger=logger,
                recoverable=True,
                extra={"log_path": log_path},
            )

        remaining = int(interval)
        while remaining > 0 and not stop_event.is_set():
            await asyncio.sleep(1)
            remaining -= 1


async def _trade_management_loop(
    manage_active_trades_fn: Callable[..., None],
    engine: Any,
    stop_event: Any,
    interval_sec: int = 1,
):
    loop = asyncio.get_running_loop()
    while not stop_event.is_set():
        try:
            await loop.run_in_executor(None, manage_active_trades_fn, engine, False)
        except Exception:
            record_exception(
                "core.orchestrator._trade_management_loop",
                operation="manage_active_trades",
                logger=logger,
                recoverable=True,
            )
        remaining = max(1, int(interval_sec))
        while remaining > 0 and not stop_event.is_set():
            await asyncio.sleep(1)
            remaining -= 1


def _resolve_trade_mgmt_interval_sec(config_loader: Any, default: int = 1) -> int:
    try:
        cfg = config_loader.config.load() if config_loader is not None else {}
        exec_cfg = cfg.get("execution", {}) if isinstance(cfg, dict) else {}
        return max(1, int(exec_cfg.get("trade_management_interval_sec", default)))
    except Exception:
        return max(1, int(default))


def run_orchestrator(
    run_cycle: Callable[..., int],
    manage_active_trades_fn: Callable[..., None],
    engine: Any,
    symbols: List[str],
    args: Any,
    log_path: str,
    trim_log_fn: Callable[[str, int], None],
    config_loader: Any,
    stop_event: Any = None,
):
    """Start scan and trade-management loops and stop gracefully on shutdown."""
    import threading
    from core import async_runtime

    stop_evt = stop_event if stop_event is not None else threading.Event()

    async def _orchestrator():
        loop = asyncio.get_running_loop()
        async_runtime.set_event_loop(loop)

        task_a = asyncio.create_task(
            _scan_and_signal_loop(
                run_cycle,
                engine,
                symbols,
                args.interval,
                log_path,
                trim_log_fn,
                args,
                stop_evt,
            )
        )
        mgmt_interval = _resolve_trade_mgmt_interval_sec(config_loader)
        task_b = asyncio.create_task(
            _trade_management_loop(
                manage_active_trades_fn,
                engine,
                stop_evt,
                interval_sec=mgmt_interval,
            )
        )

        try:
            async_runtime.register_task(task_a)
            async_runtime.register_task(task_b)
        except Exception:
            record_exception(
                "core.orchestrator.run_orchestrator",
                operation="register_tasks",
                logger=logger,
                recoverable=True,
            )

        try:
            await asyncio.gather(task_a, task_b)
        except asyncio.CancelledError:
            logger.info("Orchestrator tasks cancelled during shutdown")
        finally:
            for t in (task_a, task_b):
                if not t.done():
                    t.cancel()
            await asyncio.gather(task_a, task_b, return_exceptions=True)
            try:
                await async_runtime.shutdown_async_runtime()
            except Exception:
                record_exception(
                    "core.orchestrator.run_orchestrator",
                    operation="shutdown_async_runtime",
                    logger=logger,
                    recoverable=True,
                )

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    async_runtime.set_event_loop(loop)

    try:
        loop.run_until_complete(_orchestrator())
    except KeyboardInterrupt:
        logger.info('KeyboardInterrupt received; initiating graceful shutdown')
        stop_evt.set()
        try:
            async_runtime.initiate_shutdown_from_signal(timeout=5.0)
        except Exception:
            record_exception(
                "core.orchestrator.run_orchestrator",
                operation="initiate_shutdown_from_signal",
                logger=logger,
                recoverable=True,
            )
    finally:
        stop_evt.set()
        try:
            loop.run_until_complete(async_runtime.force_shutdown(timeout=5.0))
        except Exception:
            record_exception(
                "core.orchestrator.run_orchestrator",
                operation="force_shutdown",
                logger=logger,
                recoverable=True,
            )
        try:
            loop.run_until_complete(loop.shutdown_asyncgens())
        except Exception:
            record_exception(
                "core.orchestrator.run_orchestrator",
                operation="shutdown_asyncgens",
                logger=logger,
                recoverable=True,
            )
        try:
            shutdown_default_executor = getattr(loop, 'shutdown_default_executor', None)
            if callable(shutdown_default_executor):
                loop.run_until_complete(shutdown_default_executor())
        except Exception:
            record_exception(
                "core.orchestrator.run_orchestrator",
                operation="shutdown_default_executor",
                logger=logger,
                recoverable=True,
            )
        try:
            loop.close()
        except Exception:
            record_exception(
                "core.orchestrator.run_orchestrator",
                operation="loop_close",
                logger=logger,
                recoverable=True,
            )
