import time
import logging
from typing import Optional, Callable, Any
from enum import Enum

logger = logging.getLogger(__name__)


class MT5Error(Enum):
    INSUFFICIENT_FUNDS = 'INSUFFICIENT_FUNDS'
    INVALID_STOPS = 'INVALID_STOPS'
    REQUOTE = 'REQUOTE'
    TRADE_CONTEXT_BUSY = 'TRADE_CONTEXT_BUSY'
    OFF_QUOTE = 'OFF_QUOTE'
    UNKNOWN = 'UNKNOWN'


_ERROR_MAP = {
    10013: MT5Error.INSUFFICIENT_FUNDS,
    10018: MT5Error.INVALID_STOPS,
    10019: MT5Error.REQUOTE,
    10004: MT5Error.TRADE_CONTEXT_BUSY,
    10009: MT5Error.OFF_QUOTE,
}


def interpret_error(error_code: Optional[int]) -> MT5Error:
    """Map MT5 numeric error codes to MT5Error enum for human-readable handling.

    Returns MT5Error.UNKNOWN for unmapped codes or None input.
    """
    try:
        if error_code is None:
            return MT5Error.UNKNOWN
        if isinstance(error_code, str) and error_code.isdigit():
            error_code = int(error_code)
        return _ERROR_MAP.get(int(error_code), MT5Error.UNKNOWN)
    except Exception:
        return MT5Error.UNKNOWN


def safe_connect(mt5_module: Optional[Any] = None,
                 max_attempts: int = 7,
                 initial_delay: float = 1.0,
                 sleep_func: Callable[[float], None] = time.sleep) -> bool:
    """Attempt to initialize MT5 with exponential backoff and validate hedging account.

    Parameters:
      - mt5_module: injected MetaTrader5-like module (for testing). If None, we import inside.
      - max_attempts: number of attempts before giving up.
      - initial_delay: first delay in seconds (doubles each retry).
      - sleep_func: injectable sleep function to avoid real delays in tests.

    Returns True on successful connect and validation, otherwise raises RuntimeError.
    """
    if mt5_module is None:
        try:
            import MetaTrader5 as mt5_module
        except Exception:
            logger.exception('MetaTrader5 module not available')
            raise

    attempt = 0
    delay = float(initial_delay)
    last_exc = None
    while attempt < max_attempts:
        attempt += 1
        try:
            logger.info('MT5 connect attempt %s', attempt)
            ok = mt5_module.initialize()
            if ok:
                logger.info('MT5 initialized on attempt %s', attempt)
                # verify account supports hedging
                try:
                    acc = mt5_module.account_info()
                    # account info object may have different attributes depending on MT5 build
                    is_hedging = False
                    if acc is not None:
                        if hasattr(acc, 'hedge'):
                            is_hedging = bool(getattr(acc, 'hedge'))
                        elif hasattr(acc, 'trade_mode'):
                            is_hedging = str(getattr(acc, 'trade_mode')).lower() == 'hedging'
                        else:
                            # fallback: look for any attribute naming hedg* or is_hedging
                            for k in dir(acc):
                                if 'hedg' in k.lower():
                                    try:
                                        is_hedging = bool(getattr(acc, k))
                                        break
                                    except Exception:
                                        continue
                    # ENFORCE hedging account for safety: reject netting (non-hedging)
                    if not is_hedging:
                        logger.error('Account is NOT hedging (netting mode); refusing to proceed')
                        raise RuntimeError('MT5 account is non-hedging (netting). Aborting for safety.')
                    else:
                        logger.info('Account is hedging; connection OK')
                        logger.info('MT5 connected (hedging=%s)', is_hedging)
                        return True
                except Exception:
                    logger.exception('Account validation failed after MT5 init')
                    raise
            else:
                logger.warning('MT5.initialize() returned False on attempt %s', attempt)
                last_exc = RuntimeError('MT5 initialize failed')
        except Exception as e:
            logger.exception('MT5 initialize raised exception on attempt %s', attempt)
            last_exc = e

        # backoff before retrying
        if attempt < max_attempts:
            logger.info('Sleeping %.1fs before next MT5 connect attempt', delay)
            try:
                sleep_func(delay)
            except Exception:
                logger.debug('sleep_func raised; continuing')
            delay *= 2.0

    # exhausted
    logger.error('Exhausted MT5 connect attempts (%s)', max_attempts)
    if last_exc:
        raise last_exc
    raise RuntimeError('MT5 connect failed')
