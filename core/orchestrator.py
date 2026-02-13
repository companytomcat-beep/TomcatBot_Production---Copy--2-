import asyncio
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Callable, Any, List, Dict

logger = logging.getLogger(__name__)


async def _scan_and_signal_loop(run_cycle: Callable[..., int], engine: Any, symbols: List[str], interval: int, log_path: str, trim_log_fn: Callable[[str, int], None], args: Any):
    loop = asyncio.get_running_loop()
    sent_in_hour_local = 0
    last_hour_check_local = datetime.now(tz=ZoneInfo('Asia/Tehran'))
    while True:
        try:
            sent_this_cycle = await loop.run_in_executor(None, run_cycle, engine, symbols, args.verbose)
            sent_in_hour_local += sent_this_cycle

            # If orchestrator was started in once-mode, break after a single scan
            try:
                if getattr(args, 'once', False):
                    logger.info('once flag detected in scan loop; exiting scan loop')
                    return
            except Exception:
                pass
        except Exception:
            logger.exception('Error during scan cycle')
            await asyncio.sleep(60)
            continue

        # hourly keepalive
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
            # Call using positional args so Callable typing accepts it
            trim_log_fn(log_path, 10000)
        except Exception:
            pass

        remaining = int(interval)
        while remaining > 0:
            await asyncio.sleep(1)
            remaining -= 1


async def _trade_management_loop(manage_active_trades_fn: Callable[..., None], tg_manage_fn: Callable[..., List[Dict[str, Any]]], engine: Any, active_trades: List[Dict[str, Any]], config_loader: Any):
    loop = asyncio.get_running_loop()
    while True:
        try:
            # Single source of truth for trade management is `manage_active_trades_fn`.
            # This prevents duplicate guardian passes and conflicting SL/TP updates.
            await loop.run_in_executor(None, manage_active_trades_fn, engine, False)
        except Exception:
            logging.exception('Error in trade management loop')
        await asyncio.sleep(1)


def run_orchestrator(run_cycle: Callable[..., int], manage_active_trades_fn: Callable[..., None], tg_manage_fn: Callable[..., List[Dict[str, Any]]], engine: Any, symbols: List[str], args: Any, active_trades: List[Dict[str, Any]], config_loader: Any, log_path: str, trim_log_fn: Callable[[str, int], None]):
    """Start the two concurrent loops: scanning/signals and trade management.

    - `run_cycle` should be a callable(engine, symbols, verbose) -> int (number signals sent)
    - `manage_active_trades_fn` should be callable(engine, verbose)
    - `tg_manage_fn` should be the trade_guardian manage_open_positions function
    """
    async def _orchestrator():
        from core import async_runtime
        loop = asyncio.get_running_loop()
        async_runtime.set_event_loop(loop)

        task_a = asyncio.create_task(_scan_and_signal_loop(run_cycle, engine, symbols, args.interval, log_path, trim_log_fn, args))
        task_b = asyncio.create_task(_trade_management_loop(manage_active_trades_fn, tg_manage_fn, engine, active_trades, config_loader))

        # register tasks in central registry for coordinated shutdown
        try:
            async_runtime.register_task(task_a)
            async_runtime.register_task(task_b)
        except Exception:
            logger.exception('Failed to register orchestrator tasks')

        try:
            await asyncio.gather(task_a, task_b)
        except asyncio.CancelledError:
            pass
        finally:
            # ensure cleanup of any remaining registered tasks
            try:
                await async_runtime.shutdown_async_runtime()
            except Exception:
                logger.exception('Error during orchestrator shutdown')

    from core import async_runtime
    import sys, os, threading, gc

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    async_runtime.set_event_loop(loop)

    try:
        try:
            loop.run_until_complete(_orchestrator())
        except KeyboardInterrupt:
            print('\n[STOP] Received KeyboardInterrupt, shutting down.')
            try:
                logging.info('KeyboardInterrupt received; initiating shutdown')
            except Exception:
                pass
            try:
                async_runtime.initiate_shutdown_from_signal(timeout=5.0)
            except Exception:
                pass
    finally:
        # Finalize async runtime (tasks, asyncgens, executors)
        try:
            try:
                logger.info('[EXIT] Running force_shutdown')
                loop.run_until_complete(async_runtime.force_shutdown(timeout=2.0))
            except Exception:
                logger.exception('Error during force_shutdown')

            logger.info('[EXIT] Loop stop')
            try:
                loop.stop()
            except Exception:
                pass

            logger.info('[EXIT] Loop close')
            try:
                loop.close()
            except Exception:
                pass

            # Final GC and quick exit watchdog
            try:
                gc.collect()
            except Exception:
                pass

            logger.info('[EXIT] Process exit (watchdog 2s)')
            def _force():
                try:
                    os._exit(0)
                except Exception:
                    pass

            t = threading.Timer(2.0, _force)
            t.daemon = True
            t.start()
            try:
                sys.exit(0)
            except SystemExit:
                pass
        except Exception:
            logger.exception('Unexpected error during orchestrator finalization')
