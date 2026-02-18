import time
import logging
from typing import Optional, Callable, Any, Dict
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


def _safe_int(value: Any) -> Optional[int]:
    try:
        if value is None:
            return None
        return int(value)
    except Exception:
        return None


def _detect_hedging_from_margin_mode(acc: Any, mt5_module: Optional[Any]) -> Optional[bool]:
    try:
        margin_mode = getattr(acc, "margin_mode", None)
    except Exception:
        margin_mode = None
    if margin_mode is None:
        return None

    mm_int = _safe_int(margin_mode)
    if mm_int is not None:
        hedging_values = set()
        netting_values = set()
        if mt5_module is not None:
            try:
                if hasattr(mt5_module, "ACCOUNT_MARGIN_MODE_RETAIL_HEDGING"):
                    hedging_values.add(int(getattr(mt5_module, "ACCOUNT_MARGIN_MODE_RETAIL_HEDGING")))
                if hasattr(mt5_module, "ACCOUNT_MARGIN_MODE_RETAIL_NETTING"):
                    netting_values.add(int(getattr(mt5_module, "ACCOUNT_MARGIN_MODE_RETAIL_NETTING")))
                if hasattr(mt5_module, "ACCOUNT_MARGIN_MODE_EXCHANGE"):
                    netting_values.add(int(getattr(mt5_module, "ACCOUNT_MARGIN_MODE_EXCHANGE")))
            except Exception:
                pass

        # MT5 commonly uses: 0=RETAIL_NETTING, 1=EXCHANGE, 2=RETAIL_HEDGING.
        if not hedging_values and not netting_values:
            hedging_values.add(2)
            netting_values.update({0, 1})

        if mm_int in hedging_values:
            return True
        if mm_int in netting_values:
            return False
        return None

    try:
        mm_str = str(margin_mode).strip().lower()
    except Exception:
        mm_str = ""
    if "hedg" in mm_str:
        return True
    if "net" in mm_str or "exchange" in mm_str:
        return False
    return None


def _detect_is_hedging_account(acc: Any, mt5_module: Optional[Any]) -> Optional[bool]:
    if acc is None:
        return None

    for attr in ("hedge", "is_hedging"):
        try:
            if hasattr(acc, attr):
                val = getattr(acc, attr)
                if val is not None:
                    return bool(val)
        except Exception:
            continue

    by_margin_mode = _detect_hedging_from_margin_mode(acc, mt5_module)
    if by_margin_mode is not None:
        return by_margin_mode

    try:
        if hasattr(acc, "trade_mode"):
            tm = getattr(acc, "trade_mode")
            # trade_mode is often numeric and not suitable for hedging/netting detection.
            if isinstance(tm, str):
                low = tm.lower()
                if "hedg" in low:
                    return True
                if "net" in low:
                    return False
    except Exception:
        pass

    try:
        for k in dir(acc):
            if "hedg" in str(k).lower():
                try:
                    return bool(getattr(acc, k))
                except Exception:
                    continue
    except Exception:
        pass

    return None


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
                 sleep_func: Callable[[float], None] = time.sleep,
                 allow_netting: bool = False,
                 login: Optional[Any] = None,
                 password: Optional[str] = None,
                 server: Optional[str] = None) -> bool:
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
            init_kwargs: Dict[str, Any] = {}
            login_i = _safe_int(login)
            if login_i is not None:
                init_kwargs["login"] = login_i
            elif login not in (None, ""):
                init_kwargs["login"] = login
            if password not in (None, ""):
                init_kwargs["password"] = password
            if server not in (None, ""):
                init_kwargs["server"] = server
            ok = mt5_module.initialize(**init_kwargs) if init_kwargs else mt5_module.initialize()
            if ok:
                logger.info('MT5 initialized on attempt %s', attempt)
                # verify account supports hedging
                try:
                    acc = mt5_module.account_info()
                    # account info object may have different attributes depending on MT5 build
                    is_hedging = None
                    if acc is not None:
                        is_hedging = _detect_is_hedging_account(acc, mt5_module)
                        # By default we enforce hedging accounts for safety; callers may opt out
                        if is_hedging is False and not allow_netting:
                            logger.error('Account is NOT hedging (netting mode); refusing to proceed')
                            raise RuntimeError('MT5 account is non-hedging (netting). Aborting for safety.')
                        if is_hedging is None:
                            logger.warning(
                                'Unable to determine hedging/netting mode from account_info; continuing cautiously '
                                '(allow_netting=%s)',
                                allow_netting,
                            )
                        logger.info('Account hedging flag=%s (allow_netting=%s)', is_hedging, allow_netting)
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
    logger.error('Exhausted MT5 connect attempts (%s); last_exc=%s', max_attempts, repr(last_exc))
    if last_exc:
        raise last_exc
    raise RuntimeError('MT5 connect failed')


def order_check_adapter(check_res: Optional[Any], account_info: Optional[Any] = None) -> dict:
    """Normalize `mt5.order_check` results into a consistent dict.

    Returns keys: retcode (int|None), margin_required (float|None), error (MT5Error), raw
    """
    try:
        retcode = None
        margin_required = None
        if check_res is None:
            return {'retcode': None, 'margin_required': None, 'error': MT5Error.UNKNOWN, 'raw': None}

        # common attr names across brokers
        for attr in ('retcode', 'ret_code', 'return_code'):
            try:
                val = getattr(check_res, attr, None)
            except Exception:
                val = None
            if val is not None:
                try:
                    retcode = int(val)
                    break
                except Exception:
                    pass

        for attr in ('margin', 'required_margin', 'margin_required', 'required_margin_for_open'):
            try:
                val = getattr(check_res, attr, None)
            except Exception:
                val = None
            if val is not None:
                try:
                    margin_required = float(val)
                    break
                except Exception:
                    margin_required = None

        # interpret retcode via mapping where possible
        err = interpret_error(retcode)

        # if account info present, include margin_free compare
        margin_free = None
        try:
            if account_info is not None:
                margin_free = float(getattr(account_info, 'margin_free', None) or getattr(account_info, 'free_margin', None) or 0.0)
        except Exception:
            margin_free = None

        return {'retcode': retcode, 'margin_required': margin_required, 'margin_free': margin_free, 'error': err, 'raw': check_res}
    except Exception:
        logger.exception('order_check_adapter failed')
        return {'retcode': None, 'margin_required': None, 'margin_free': None, 'error': MT5Error.UNKNOWN, 'raw': check_res}


def estimate_required_margin(symbol: str, volume: float, mt5_module: Optional[Any] = None, engine: Optional[Any] = None, account_info: Optional[Any] = None) -> Optional[float]:
    """Best-effort estimate of required margin when broker does not return it.

    Uses: symbol contract_size, current price, and account leverage when available.
    Returns float or None if insufficient data.
    """
    try:
        price = None
        contract = None
        leverage = None
        # try to get symbol info from engine if provided
        if engine is not None and hasattr(engine, 'get_symbol_info'):
            try:
                info = engine.get_symbol_info(symbol)
                if isinstance(info, dict):
                    contract = info.get('contract_size')
            except Exception:
                info = None

        # fallback to mt5 symbol_info
        if mt5_module is not None:
            try:
                tick = mt5_module.symbol_info_tick(symbol)
                if tick is not None:
                    price = float(getattr(tick, 'ask', None) or getattr(tick, 'last', None) or getattr(tick, 'bid', None))
            except Exception:
                pass
            try:
                sinfo = mt5_module.symbol_info(symbol)
                if sinfo is not None:
                    contract = contract or getattr(sinfo, 'trade_contract_size', None) or getattr(sinfo, 'contract_size', None)
            except Exception:
                pass

        # account leverage
        try:
            if account_info is not None:
                leverage = getattr(account_info, 'leverage', None)
        except Exception:
            leverage = None

        if contract is None or price is None or leverage is None:
            return None

        # simple margin formula: price * contract_size * volume / leverage
        try:
            margin = (float(price) * float(contract) * float(volume)) / float(leverage)
            return float(margin)
        except Exception:
            return None
    except Exception:
        logger.exception('estimate_required_margin failed')
        return None
