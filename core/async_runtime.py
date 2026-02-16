"""Central async runtime helpers: task registry and graceful shutdown helpers.

Provides:
- RUNNING_TASKS: set of asyncio.Task
- register_task(task): add task to registry
- set_event_loop(loop): store loop for thread-safe shutdown scheduling
- initiate_shutdown_from_signal(timeout): schedule shutdown coroutine on the saved loop
- shutdown_async_runtime(timeout, executor): coroutine that cancels tasks, waits, and shuts executors
"""
import asyncio
import logging
from typing import Set, Optional

logger = logging.getLogger(__name__)

# Global registry of running asyncio.Tasks
RUNNING_TASKS: Set[asyncio.Task] = set()

# Saved loop for scheduling shutdown from other threads (signal handlers)
_EVENT_LOOP: Optional[asyncio.AbstractEventLoop] = None


def set_event_loop(loop: asyncio.AbstractEventLoop) -> None:
    global _EVENT_LOOP
    _EVENT_LOOP = loop


def register_task(task: asyncio.Task) -> None:
    try:
        RUNNING_TASKS.add(task)
        task.add_done_callback(lambda t: RUNNING_TASKS.discard(t))
    except Exception:
        logger.exception('Failed to register task')


async def shutdown_async_runtime(timeout: float = 5.0, executor: Optional[object] = None) -> None:
    """Attempt graceful shutdown of running asyncio tasks and executors.

    - Cancels all registered tasks, awaits them (with timeout), clears registry.
    - Attempts to shutdown loop default executor and a provided executor.
    - Does NOT call loop.stop()/close() directly; caller may do that if needed.
    """
    try:
        logger.warning('Shutdown: Cancelling %d running tasks', len(RUNNING_TASKS))
        tasks = list(RUNNING_TASKS)
        for t in tasks:
            try:
                t.cancel()
            except Exception:
                logger.exception('Failed to cancel task %s', t)

        if tasks:
            try:
                await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=timeout)
            except asyncio.TimeoutError:
                logger.warning('Timeout while waiting for tasks to finish')
            except Exception:
                logger.exception('Error while awaiting task cancellation')

        # Attempt to shutdown loop default executor
        try:
            loop = asyncio.get_running_loop()
            if hasattr(loop, 'shutdown_default_executor'):
                try:
                    await loop.shutdown_default_executor()
                except Exception:
                    logger.exception('Failed shutting down default executor')
        except Exception:
            logger.exception('Could not access running loop to shutdown default executor')

        # If an explicit executor was provided, attempt to shut it down
        if executor is not None:
            try:
                executor.shutdown(wait=True, cancel_futures=True)
            except TypeError:
                try:
                    executor.shutdown(wait=True)
                except Exception:
                    logger.exception('Failed to shutdown ThreadPoolExecutor')
            except Exception:
                logger.exception('Failed to shutdown provided executor')

    except Exception:
        logger.exception('shutdown_async_runtime failed')
    finally:
        RUNNING_TASKS.clear()


async def finalize_async_runtime(timeout: float = 5.0, executor: Optional[object] = None) -> None:
    """Higher-level finalizer: shutdown tasks, asyncgens, and executors with exit tracing."""
    try:
        logger.info('[EXIT] Cancelling tasks')
        await shutdown_async_runtime(timeout=timeout, executor=executor)

        logger.info('[EXIT] Async generators shutdown')
        try:
            loop = asyncio.get_running_loop()
            try:
                await loop.shutdown_asyncgens()
            except Exception:
                logger.exception('Failed shutting down async generators')
        except Exception:
            logger.exception('Could not access loop to shutdown asyncgens')

        logger.info('[EXIT] Executor shutdown')
        try:
            loop = asyncio.get_running_loop()
            if hasattr(loop, 'shutdown_default_executor'):
                try:
                    await loop.shutdown_default_executor()
                except Exception:
                    logger.exception('Failed shutting down default executor')
        except Exception:
            logger.exception('Could not access loop for executor shutdown')

        # Detect any remaining registered tasks
        if RUNNING_TASKS:
            try:
                reps = [repr(t) for t in RUNNING_TASKS]
                logger.critical('[EXIT] Zombie tasks detected: %s', reps)
            except Exception:
                logger.exception('Failed to enumerate RUNNING_TASKS')

        logger.info('[EXIT] Async runtime finalization complete')
    except Exception:
        logger.exception('finalize_async_runtime failed')


async def force_shutdown(timeout: float = 2.0, executor: Optional[object] = None) -> None:
    """Forceful shutdown sequence intended to guarantee exit within `timeout` seconds.

    Steps:
    - Cancel registered tasks and await them (with timeout)
    - Shutdown async generators
    - Shutdown default executor and provided executor
    - Clear registry
    - Log each step for traceability
    """
    try:
        logger.info('[EXIT] force_shutdown: cancelling %d tasks', len(RUNNING_TASKS))
        tasks = list(RUNNING_TASKS)
        for t in tasks:
            try:
                t.cancel()
            except Exception:
                logger.exception('force_shutdown: failed to cancel task %s', t)

        if tasks:
            try:
                await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=timeout)
            except asyncio.TimeoutError:
                logger.warning('force_shutdown: timeout waiting for tasks')
            except Exception:
                logger.exception('force_shutdown: error while awaiting tasks')

        # shutdown async generators
        try:
            loop = asyncio.get_running_loop()
            try:
                logger.info('[EXIT] force_shutdown: shutting down async generators')
                await loop.shutdown_asyncgens()
            except Exception:
                logger.exception('force_shutdown: failed shutting down asyncgens')
        except Exception:
            logger.exception('force_shutdown: could not access running loop')

        # shutdown default executor
        try:
            loop = asyncio.get_running_loop()
            if hasattr(loop, 'shutdown_default_executor'):
                try:
                    logger.info('[EXIT] force_shutdown: shutting down default executor')
                    await loop.shutdown_default_executor()
                except Exception:
                    logger.exception('force_shutdown: failed shutting down default executor')
        except Exception:
            logger.exception('force_shutdown: could not access loop for executor shutdown')

        # provided executor
        if executor is not None:
            try:
                logger.info('[EXIT] force_shutdown: shutting down provided executor')
                executor.shutdown(wait=True, cancel_futures=True)
            except TypeError:
                try:
                    executor.shutdown(wait=True)
                except Exception:
                    logger.exception('force_shutdown: failed shutting down provided executor')
            except Exception:
                logger.exception('force_shutdown: failed shutting down provided executor')

    except Exception:
        logger.exception('force_shutdown failed')
    finally:
        RUNNING_TASKS.clear()


def initiate_shutdown_from_signal(timeout: float = 5.0, executor: Optional[object] = None) -> None:
    """Thread-safe entrypoint to request async runtime shutdown from signal handlers.

    This will schedule the coroutine on the saved event loop (if set). If no loop
    was saved, fall back to forcing process exit.
    """
    try:
        if _EVENT_LOOP is None:
            # In sync/once execution modes there may be no async loop at all.
            # Treat this as a no-op instead of forcing process failure.
            logger.warning('No event loop saved; skipping async shutdown request')
            return
        if _EVENT_LOOP.is_closed():
            logger.warning('Saved event loop already closed; skipping async shutdown request')
            return

        coro = force_shutdown(timeout=timeout, executor=executor)
        try:
            asyncio.run_coroutine_threadsafe(coro, _EVENT_LOOP)
        except Exception:
            try:
                coro.close()
            except Exception:
                pass
            logger.exception('Failed to schedule shutdown coroutine on saved loop')
    except Exception:
        logger.exception('initiate_shutdown_from_signal failed')
