import os
from dotenv import load_dotenv
import MetaTrader5 as mt5
import pandas as pd
import time
import logging
from collections import deque
from typing import Dict, Optional, Any, List, Tuple
import requests
from datetime import datetime, timedelta, timezone
import math
from core.exception_hygiene import record_exception

# base directory for path management
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _verify_position_row_after_fill(
    *,
    expected_side: str,
    requested_volume: Optional[float],
    requested_sl: Optional[float],
    requested_tp: Optional[float],
    point: Optional[float],
    position_row: Dict[str, Any],
) -> Tuple[bool, List[str]]:
    """Validate one broker position row against post-fill invariants."""
    reasons: List[str] = []
    pos_side = str(position_row.get("type") or "").upper()
    if expected_side in ("BUY", "SELL") and pos_side and pos_side != expected_side:
        reasons.append("SIDE_MISMATCH")

    try:
        req_vol = float(requested_volume) if requested_volume is not None else None
        pos_vol = float(position_row.get("volume")) if position_row.get("volume") is not None else None
        if req_vol is not None:
            if pos_vol is None:
                reasons.append("VOLUME_MISSING")
            else:
                tol = max(0.0001, req_vol * 0.01)
                if abs(pos_vol - req_vol) > tol:
                    reasons.append("VOLUME_MISMATCH")
    except Exception:
        reasons.append("VOLUME_CHECK_FAILED")

    tol_point = 1e-6
    try:
        p = float(point) if point is not None else 0.0
        tol_point = max(p * 10.0, 1e-6)
    except Exception:
        tol_point = 1e-6
    try:
        if requested_sl is not None:
            pos_sl = position_row.get("sl")
            if pos_sl is None:
                reasons.append("SL_MISSING")
            elif abs(float(pos_sl) - float(requested_sl)) > tol_point:
                reasons.append("SL_MISMATCH")
    except Exception:
        reasons.append("SL_CHECK_FAILED")
    try:
        if requested_tp is not None:
            pos_tp = position_row.get("tp")
            if pos_tp is None:
                reasons.append("TP_MISSING")
            elif abs(float(pos_tp) - float(requested_tp)) > tol_point:
                reasons.append("TP_MISMATCH")
    except Exception:
        reasons.append("TP_CHECK_FAILED")

    try:
        from core.order_validation import validate_levels_relative_to_fill

        side_for_validation = expected_side if expected_side in ("BUY", "SELL") else pos_side
        side_ok, side_reason = validate_levels_relative_to_fill(
            side_for_validation,
            float(position_row.get("price_open")),
            float(position_row.get("sl")),
            float(position_row.get("tp")),
        )
        if not side_ok:
            reasons.append(str(side_reason))
    except Exception:
        reasons.append("VERIFY_SIDE_CHECK_FAILED")

    return len(reasons) == 0, reasons


class MetaTraderEngine:
    """Engine to fetch and persist market data from MetaTrader 5.

    - Reads MT5 credentials from a `.env` file using `python-dotenv`.
    - Uses `mt5.initialize(...)` to connect.
    - Supports symbols: ["               ,"].
    - Provides `fetch_all_data(symbols=None)` which returns a nested dict
      { symbol: { 'D1': df, 'H4': df, 'M15': df } }.
    - Persists CSV files to `data_history/{symbol}_{timeframe}.csv`.
    """

    def __init__(self, env_path=None, connect_on_init: bool = True):
        # Load credentials with precedence:
        # 1) process environment / .env
        # 2) config.yaml secrets fallback
        root_dir = os.path.dirname(BASE_DIR)
        dotenv_path = env_path or os.path.join(root_dir, '.env')
        try:
            load_dotenv(dotenv_path=dotenv_path, override=False)
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.__init__",
                operation="load_dotenv",
                logger=logging.getLogger(__name__),
                recoverable=True,
                extra={"dotenv_path": dotenv_path},
            )

        self.login = os.getenv('MT5_LOGIN')
        self.password = os.getenv('MT5_PASSWORD')
        self.server = os.getenv('MT5_SERVER')
        
        try:
            from core import config_loader
            cfg = config_loader.config.load()
            if cfg and isinstance(cfg, dict) and 'secrets' in cfg:
                secrets = cfg['secrets']
                if not self.login:
                    self.login = secrets.get('MT5_LOGIN')
                if not self.password:
                    self.password = secrets.get('MT5_PASSWORD')
                if not self.server:
                    self.server = secrets.get('MT5_SERVER')
                logging.info('[MT5] Credentials loaded (env preferred, config fallback)')
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.__init__",
                operation="load_config_loader_secrets",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        
        # Validate credentials loaded
        if not self.login or not self.password or not self.server:
            logging.error('[MT5] MT5 credentials missing! login=%s password=%s server=%s', 
                         self.login, '***' if self.password else None, self.server)
            raise ValueError('MT5 credentials (MT5_LOGIN, MT5_PASSWORD, MT5_SERVER) not found in config.yaml/secrets')
        
        self.symbols = [
            "XAUUSD", "EURUSD", "GBPUSD", "USDJPY",
            "AUDJPY", "CADJPY", "AUDUSD", "GBPAUD", "EURGBP", "GBPCAD",
            "BTCUSD", "AUDCHF", "CADCHF", "CHFJPY", "EURAUD", "EURCHF",
            "EURJPY", "GBPCHF", "USDCAD", "USDCHF", "EURCAD",
            # include DXY index symbol (if available on broker)
            "DXY",
        ]
        self.connected = False
        # in-memory cache: { symbol: { timeframe: deque_of_rows_or_df } }
        # we will store full DataFrames but keep only last N rows per timeframe
        self.cache: Dict[str, Dict[str, pd.DataFrame]] = {}
        # attempt to connect depending on flag; connect() will retry up to max_retries
        if connect_on_init:
            # default max_retries used here; callers can call connect(max_retries=...) explicitly
            self.connect()

    def connect(self, max_retries: int = 3):
        # Robust connect: retry up to `max_retries` times then raise
        attempt = 0
        while attempt < max_retries:
            try:
                login_val = int(self.login) if self.login and str(self.login).isdigit() else self.login
            except Exception:
                record_exception(
                    "core.data_engine.MetaTraderEngine.connect",
                    operation="normalize_login",
                    logger=logging.getLogger(__name__),
                    recoverable=True,
                )
                login_val = self.login

            try:
                ok = mt5.initialize(login=login_val, password=self.password, server=self.server)
            except Exception:
                record_exception(
                    "core.data_engine.MetaTraderEngine.connect",
                    operation="mt5_initialize",
                    logger=logging.getLogger(__name__),
                    recoverable=True,
                )
                ok = False

            if ok:
                try:
                    acct_info = mt5.account_info()
                    acct_num = getattr(acct_info, 'login', self.login)
                    logging.info('Connected to MT5 Account: %s', acct_num)
                    print(f"[SUCCESS] Connected to MT5 Account: {acct_num}")
                except Exception:
                    record_exception(
                        "core.data_engine.MetaTraderEngine.connect",
                        operation="account_info_after_connect",
                        logger=logging.getLogger(__name__),
                        recoverable=True,
                    )
                    logging.info('Connected to MT5 (account info unavailable)')
                self.connected = True
                return
            else:
                err = mt5.last_error()
                logging.warning('Failed to connect to MT5: %s. Retrying...', err)
                print(f"[MT5][WARN] Failed to connect to MT5 -> {err}. Retrying...")
                self.connected = False
                attempt += 1
                if attempt >= max_retries:
                    raise ConnectionError(f"Failed to connect to MT5 after {max_retries} attempts: {err}")
                time.sleep(10)
                continue

    def fetch_all_data(self, symbols=None):
        """Fetch D1 (50), H4 (150), M15 (400) for given symbols.

        Returns: dict { symbol: { 'D1': df, 'H4': df, 'M15': df } }
        """
        if not self.connected:
            print("[ERROR] Not connected to MT5. Call connect() first.")
            return {}
        symbols = symbols or self.symbols
        # include H1 timeframe and fetch counts appropriate for each
        timeframe_map = {
            'D1': (mt5.TIMEFRAME_D1, 50),
            'H4': (mt5.TIMEFRAME_H4, 150),
            'H1': (mt5.TIMEFRAME_H1, 200),
            'M15': (mt5.TIMEFRAME_M15, 400),
        }

        results = {}
        for symbol in symbols:
            results[symbol] = {}
            for tf_name, (tf_const, count) in timeframe_map.items():
                try:
                    rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, count)
                except Exception as e:
                    record_exception(
                        "core.data_engine.MetaTraderEngine.fetch_all_data",
                        operation="copy_rates_from_pos",
                        logger=logging.getLogger(__name__),
                        symbol=symbol,
                        timeframe=tf_name,
                        recoverable=True,
                    )
                    rates = None

                if rates is None:
                    mt5_err = mt5.last_error()
                    print(f"[DATA] No data for {symbol} on {tf_name} -> {mt5_err}")
                    df = pd.DataFrame(columns=['time', 'open', 'high', 'low', 'close', 'tick_volume'])
                else:
                    df = pd.DataFrame(rates)
                    # keep only required columns and convert time
                    # handle case where expected columns missing
                    expected = ['time', 'open', 'high', 'low', 'close', 'tick_volume']
                    available = [c for c in expected if c in df.columns]
                    df = df[available]
                    if 'time' in df.columns:
                        # convert epoch seconds to timezone-aware UTC timestamps
                        try:
                            df['time'] = pd.to_datetime(df['time'], unit='s', utc=True)
                        except Exception:
                            record_exception(
                                "core.data_engine.MetaTraderEngine.fetch_all_data",
                                operation="parse_time_utc",
                                logger=logging.getLogger(__name__),
                                symbol=symbol,
                                timeframe=tf_name,
                                recoverable=True,
                            )
                            try:
                                # fallback: convert without utc then localize
                                df['time'] = pd.to_datetime(df['time'], unit='s')
                                if df['time'].dt.tz is None:
                                    df['time'] = df['time'].dt.tz_localize('UTC')
                            except Exception:
                                # leave as-is; callers will handle
                                record_exception(
                                    "core.data_engine.MetaTraderEngine.fetch_all_data",
                                    operation="parse_time_fallback",
                                    logger=logging.getLogger(__name__),
                                    symbol=symbol,
                                    timeframe=tf_name,
                                    recoverable=True,
                                )
                    if len(df) < count:
                        logging.warning('Data: %s %s got %s/%s candles', symbol, tf_name, len(df), count)
                    # store in in-memory cache (keep last 500 rows)
                    self._update_cache(symbol, tf_name, df)

                # return a copy to avoid external mutation of cache objects
                results[symbol][tf_name] = df.copy() if isinstance(df, pd.DataFrame) else df

        return results

    def _update_cache(self, symbol: str, timeframe: str, df: pd.DataFrame, max_rows: int = 500):
        try:
            if symbol not in self.cache:
                self.cache[symbol] = {}
            # keep only the tail of df (last max_rows rows)
            trimmed = df.tail(max_rows).copy()
            self.cache[symbol][timeframe] = trimmed
        except Exception:
            logging.exception('Failed to update in-memory cache for %s %s', symbol, timeframe)

    def get_cached(self, symbol: str, timeframe: str) -> Optional[pd.DataFrame]:
        return self.cache.get(symbol, {}).get(timeframe)

    def fetch_symbol_data(self, symbol: str, timeframe, count: int = 100) -> pd.DataFrame:
        """Fetch candles for a single `symbol` and `timeframe`.

        timeframe may be a string like 'H4','D1','M15','H1' or an MT5 timeframe constant.
        Returns a pandas DataFrame with columns ['time','open','high','low','close','tick_volume'].
        On failure returns an empty DataFrame with those columns.
        """
        expected = ['time', 'open', 'high', 'low', 'close', 'tick_volume']
        # ensure connected
        if not self.connected:
            try:
                self.connect()
            except Exception:
                record_exception(
                    "core.data_engine.MetaTraderEngine.fetch_symbol_data",
                    operation="connect_before_fetch",
                    logger=logging.getLogger(__name__),
                    symbol=symbol,
                    timeframe=str(timeframe),
                    recoverable=True,
                )
                logging.warning('fetch_symbol_data: not connected and connect() failed')
                return pd.DataFrame(columns=expected)

        # map string timeframes to mt5 constants
        tf_const = None
        try:
            # allow passing mt5 constants directly
            if isinstance(timeframe, str):
                t = timeframe.upper()
                tf_map = {
                    'D1': getattr(mt5, 'TIMEFRAME_D1', None),
                    'H4': getattr(mt5, 'TIMEFRAME_H4', None),
                    'H1': getattr(mt5, 'TIMEFRAME_H1', None),
                    'M15': getattr(mt5, 'TIMEFRAME_M15', None),
                    'M1': getattr(mt5, 'TIMEFRAME_M1', None),
                }
                tf_const = tf_map.get(t)
            else:
                tf_const = timeframe
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.fetch_symbol_data",
                operation="resolve_timeframe_constant",
                logger=logging.getLogger(__name__),
                symbol=symbol,
                timeframe=str(timeframe),
                recoverable=True,
            )
            tf_const = timeframe

        if tf_const is None:
            logging.warning('fetch_symbol_data: unknown timeframe %s', timeframe)
            return pd.DataFrame(columns=expected)

        try:
            rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, int(count))
        except Exception as e:
            record_exception(
                "core.data_engine.MetaTraderEngine.fetch_symbol_data",
                operation="copy_rates_from_pos",
                logger=logging.getLogger(__name__),
                symbol=symbol,
                timeframe=str(timeframe),
                recoverable=True,
            )
            rates = None

        # Some brokers require the symbol to be explicitly selected/visible before rates are available.
        try:
            need_retry = rates is None
            if not need_retry:
                try:
                    need_retry = len(rates) == 0
                except Exception:
                    need_retry = False
            if need_retry and hasattr(mt5, "symbol_select"):
                selected = bool(mt5.symbol_select(symbol, True))
                if selected:
                    rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, int(count))
                else:
                    logging.warning("fetch_symbol_data: symbol_select failed for %s", symbol)
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.fetch_symbol_data",
                operation="symbol_select_retry",
                logger=logging.getLogger(__name__),
                symbol=symbol,
                timeframe=str(timeframe),
                recoverable=True,
            )

        if rates is None:
            mt5_err = None
            try:
                mt5_err = mt5.last_error()
            except Exception:
                record_exception(
                    "core.data_engine.MetaTraderEngine.fetch_symbol_data",
                    operation="mt5_last_error_after_no_rates",
                    logger=logging.getLogger(__name__),
                    symbol=symbol,
                    timeframe=str(timeframe),
                    recoverable=True,
                )
            logging.warning('fetch_symbol_data: no data for %s %s -> %s', symbol, str(timeframe), mt5_err)
            df = pd.DataFrame(columns=expected)
        else:
            df = pd.DataFrame(rates)
            available = [c for c in expected if c in df.columns]
            df = df[available]
            if 'time' in df.columns:
                try:
                    df['time'] = pd.to_datetime(df['time'], unit='s', utc=True)
                except Exception:
                    record_exception(
                        "core.data_engine.MetaTraderEngine.fetch_symbol_data",
                        operation="parse_time_utc",
                        logger=logging.getLogger(__name__),
                        symbol=symbol,
                        timeframe=str(timeframe),
                        recoverable=True,
                    )
                    try:
                        df['time'] = pd.to_datetime(df['time'], unit='s')
                        if df['time'].dt.tz is None:
                            df['time'] = df['time'].dt.tz_localize('UTC')
                    except Exception:
                        record_exception(
                            "core.data_engine.MetaTraderEngine.fetch_symbol_data",
                            operation="parse_time_fallback",
                            logger=logging.getLogger(__name__),
                            symbol=symbol,
                            timeframe=str(timeframe),
                            recoverable=True,
                        )
            if len(df) < int(count):
                logging.warning('fetch_symbol_data: %s %s got %s/%s candles', symbol, str(timeframe), len(df), count)
            # update cache
            try:
                self._update_cache(symbol, str(timeframe), df)
            except Exception:
                record_exception(
                    "core.data_engine.MetaTraderEngine.fetch_symbol_data",
                    operation="update_cache",
                    logger=logging.getLogger(__name__),
                    symbol=symbol,
                    timeframe=str(timeframe),
                    recoverable=True,
                )

        return df.copy() if isinstance(df, pd.DataFrame) else pd.DataFrame(columns=expected)

    def _compute_atr(self, df: pd.DataFrame, period: int = 14) -> Optional[float]:
        try:
            if df is None or df.empty:
                return None
            high = df['high']
            low = df['low']
            close = df['close']
            prev_close = close.shift(1)
            tr1 = high - low
            tr2 = (high - prev_close).abs()
            tr3 = (low - prev_close).abs()
            tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
            atr = tr.rolling(window=period, min_periods=1).mean()
            return float(atr.iloc[-1])
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine._compute_atr",
                operation="compute_atr",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
            return None

    def get_market_context(self, symbol: str) -> Dict[str, Optional[float]]:
        """Return current spread and ATR (H1) for given symbol.

        Returns: {'spread': float_or_None, 'atr': float_or_None}
        """
        spread = None
        atr = None
        try:
            tick = mt5.symbol_info_tick(symbol)
            if tick is not None:
                # prefer ask-bid when available
                ask = getattr(tick, 'ask', None)
                bid = getattr(tick, 'bid', None)
                if ask is not None and bid is not None:
                    spread = float(abs(ask - bid))
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.get_market_context",
                operation="symbol_info_tick",
                logger=logging.getLogger(__name__),
                symbol=symbol,
                recoverable=True,
            )

        # attempt H1 cached data then H4/M15 fallback
        h1 = self.get_cached(symbol, 'H1')
        if h1 is None or h1.empty:
            h1 = self.get_cached(symbol, 'H4')
        if h1 is None or h1.empty:
            h1 = self.get_cached(symbol, 'M15')

        atr = self._compute_atr(h1) if h1 is not None else None
        return {'spread': spread, 'atr': atr}

    def get_account_balance(self) -> Optional[float]:
        try:
            info = mt5.account_info()
            if info is None:
                return None
            return float(getattr(info, 'balance', 0.0))
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.get_account_balance",
                operation="account_info",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
            return None

    def shutdown(self):
        try:
            mt5.shutdown()
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.shutdown",
                operation="mt5_shutdown",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        self.connected = False

    def get_symbol_point(self, symbol: str) -> Optional[float]:
        try:
            info = mt5.symbol_info(symbol)
            if info is None:
                return None
            return float(getattr(info, 'point', 0.0))
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.get_symbol_point",
                operation="symbol_info_point",
                logger=logging.getLogger(__name__),
                symbol=symbol,
                recoverable=True,
            )
            return None

    def get_symbol_info(self, symbol: str) -> Dict[str, Optional[float]]:
        """Return broker symbol constraints and helpful values.

        Returns dict with keys:
          volume_min, volume_step, volume_max, digits, contract_size, tick_value, tick_size, point,
          spread_points, spread_price, stops_level_points, freeze_level_points, stops_level_price, freeze_level_price
        """
        try:
            info = mt5.symbol_info(symbol)
            if info is None:
                return {
                    'volume_min': None,
                    'volume_step': None,
                    'volume_max': None,
                    'digits': None,
                    'contract_size': None,
                    'tick_value': None,
                    'tick_size': None,
                    'point': None,
                    'spread_points': None,
                    'spread_price': None,
                    'stops_level_points': None,
                    'freeze_level_points': None,
                    'stops_level_price': None,
                    'freeze_level_price': None,
                }
            volume_min = getattr(info, 'volume_min', None) or getattr(info, 'lot_min', None)
            volume_step = getattr(info, 'volume_step', None) or getattr(info, 'lot_step', None)
            volume_max = getattr(info, 'volume_max', None) or getattr(info, 'lot_max', None)
            digits = getattr(info, 'digits', None)
            contract = getattr(info, 'trade_contract_size', None) or getattr(info, 'contract_size', None)
            # tick value: trade_tick_value or contract*point
            tick_val = getattr(info, 'trade_tick_value', None)
            point = getattr(info, 'point', None)
            tick_size = getattr(info, 'trade_tick_size', None) or getattr(info, 'tick_size', None) or point
            if tick_val is None and contract is not None and point is not None:
                try:
                    tick_val = float(contract) * float(point)
                except Exception:
                    record_exception(
                        "core.data_engine.MetaTraderEngine.get_symbol_info",
                        operation="derive_tick_value",
                        logger=logging.getLogger(__name__),
                        symbol=symbol,
                        recoverable=True,
                    )
                    tick_val = None
            spread_points = getattr(info, 'spread', None)
            stops_level_points = getattr(info, 'trade_stops_level', None) or getattr(info, 'stops_level', None)
            freeze_level_points = getattr(info, 'trade_freeze_level', None) or getattr(info, 'freeze_level', None)
            try:
                spread_price = float(spread_points) * float(point) if spread_points is not None and point is not None else None
            except Exception:
                record_exception(
                    "core.data_engine.MetaTraderEngine.get_symbol_info",
                    operation="derive_spread_price",
                    logger=logging.getLogger(__name__),
                    symbol=symbol,
                    recoverable=True,
                )
                spread_price = None
            try:
                stops_level_price = float(stops_level_points) * float(point) if stops_level_points is not None and point is not None else None
            except Exception:
                record_exception(
                    "core.data_engine.MetaTraderEngine.get_symbol_info",
                    operation="derive_stops_level_price",
                    logger=logging.getLogger(__name__),
                    symbol=symbol,
                    recoverable=True,
                )
                stops_level_price = None
            try:
                freeze_level_price = float(freeze_level_points) * float(point) if freeze_level_points is not None and point is not None else None
            except Exception:
                record_exception(
                    "core.data_engine.MetaTraderEngine.get_symbol_info",
                    operation="derive_freeze_level_price",
                    logger=logging.getLogger(__name__),
                    symbol=symbol,
                    recoverable=True,
                )
                freeze_level_price = None

            return {
                'volume_min': float(volume_min) if volume_min is not None else None,
                'volume_step': float(volume_step) if volume_step is not None else None,
                'volume_max': float(volume_max) if volume_max is not None else None,
                'digits': int(digits) if digits is not None else None,
                'contract_size': float(contract) if contract is not None else None,
                'tick_value': float(tick_val) if tick_val is not None else None,
                'tick_size': float(tick_size) if tick_size is not None else None,
                'point': float(point) if point is not None else None,
                'spread_points': float(spread_points) if spread_points is not None else None,
                'spread_price': float(spread_price) if spread_price is not None else None,
                'stops_level_points': float(stops_level_points) if stops_level_points is not None else None,
                'freeze_level_points': float(freeze_level_points) if freeze_level_points is not None else None,
                'stops_level_price': float(stops_level_price) if stops_level_price is not None else None,
                'freeze_level_price': float(freeze_level_price) if freeze_level_price is not None else None,
            }
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.get_symbol_info",
                operation="symbol_info",
                logger=logging.getLogger(__name__),
                symbol=symbol,
                recoverable=True,
            )
            return {
                'volume_min': None,
                'volume_step': None,
                'volume_max': None,
                'digits': None,
                'contract_size': None,
                'tick_value': None,
                'tick_size': None,
                'point': None,
                'spread_points': None,
                'spread_price': None,
                'stops_level_points': None,
                'freeze_level_points': None,
                'stops_level_price': None,
                'freeze_level_price': None,
            }

    def normalize_volume(self, symbol: str, raw_volume: float) -> Optional[float]:
        """Round `raw_volume` to broker allowed `volume_step` and ensure within min/max.

        Returns rounded volume (float) or None if below min or invalid.
        """
        try:
            if raw_volume is None:
                return None
            info = self.get_symbol_info(symbol)
            if not info:
                return None
            vmin = info.get('volume_min')
            vstep = info.get('volume_step')
            vmax = info.get('volume_max')
            if vmin is None or vstep is None:
                # fallback: require at least 0.01 lots
                vmin = 0.01 if vmin is None else vmin
                vstep = 0.01 if vstep is None else vstep

            # avoid negative
            raw = float(raw_volume)
            if raw < float(vmin):
                return None

            # compute number of steps from min
            try:
                # compute nearest step count from vmin using floor to avoid rounding up
                steps = math.floor((raw - float(vmin)) / float(vstep))
                vol = float(vmin) + steps * float(vstep)
            except Exception:
                # fallback simple rounding to 2 decimals
                vol = round(raw, 2)

            # ensure not below min
            if vol < float(vmin):
                vol = float(vmin)

            # ensure within max
            if vmax is not None and vol > float(vmax):
                vol = float(vmax)

            # final check
            if vol < float(vmin):
                return None
            return float(round(vol, 2))
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.normalize_volume",
                operation="normalize_volume",
                logger=logging.getLogger(__name__),
                symbol=symbol,
                recoverable=True,
                extra={"raw_volume": raw_volume},
            )
            return None

    def get_symbol_tick_value(self, symbol: str) -> Optional[float]:
        try:
            # Prefer central symbol_info helper which already computes tick_value/contract
            info = self.get_symbol_info(symbol)
            if info and isinstance(info, dict):
                tv = info.get('tick_value')
                if tv is not None:
                    return float(tv)
                # attempt contract_size * point if available in raw mt5 info
            # fallback to direct mt5 symbol_info() probing for additional attributes
            raw = mt5.symbol_info(symbol)
            if raw is None:
                return None
            val = getattr(raw, 'trade_tick_value', None)
            if val is not None:
                return float(val)
            contract = getattr(raw, 'trade_contract_size', None) or getattr(raw, 'contract_size', None)
            point = getattr(raw, 'point', None)
            if contract is not None and point is not None:
                try:
                    return float(contract) * float(point)
                except Exception:
                    return None
            return None
        except Exception:
            logging.exception('get_symbol_tick_value failed for %s', symbol)
            return None

    def check_open_positions(self, symbol: str) -> bool:
        """Return True if there is any open position for `symbol`."""
        try:
            pos = mt5.positions_get(symbol=symbol)
            return bool(pos and len(pos) > 0)
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.check_open_positions",
                operation="positions_get",
                logger=logging.getLogger(__name__),
                symbol=symbol,
                recoverable=True,
            )
            return False

    def get_open_positions(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return normalized open positions from broker."""
        try:
            raw_positions = mt5.positions_get(symbol=symbol) if symbol else mt5.positions_get()
            if raw_positions is None:
                return []
            out: List[Dict[str, Any]] = []
            for p in raw_positions:
                p_type = getattr(p, 'type', None)
                if p_type == getattr(mt5, 'POSITION_TYPE_BUY', 0):
                    side = 'BUY'
                elif p_type == getattr(mt5, 'POSITION_TYPE_SELL', 1):
                    side = 'SELL'
                else:
                    side = str(p_type)
                out.append({
                    'ticket': getattr(p, 'ticket', None),
                    'symbol': getattr(p, 'symbol', None),
                    'type': side,
                    'volume': getattr(p, 'volume', None),
                    'price_open': getattr(p, 'price_open', None),
                    'sl': getattr(p, 'sl', None),
                    'tp': getattr(p, 'tp', None),
                })
            return out
        except Exception:
            logging.exception('get_open_positions failed for symbol=%s', symbol)
            return []

    def check_open_position_side(self, symbol: str, action: str) -> bool:
        """Return True if an open position exists for symbol with the same side (BUY/SELL)."""
        try:
            want = str(action or '').upper()
            for pos in self.get_open_positions(symbol=symbol):
                if str(pos.get('type', '')).upper() == want:
                    return True
            return False
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.check_open_position_side",
                operation="check_position_side",
                logger=logging.getLogger(__name__),
                symbol=symbol,
                recoverable=True,
            )
            return False

    def execute_trade(self, symbol: str, action: str, volume: float, sl: Optional[float] = None, tp: Optional[float] = None, deviation: int = 20) -> Dict[str, Any]:
        """Execute a market trade via mt5.order_send.

        action: 'BUY' or 'SELL'
        volume: lots
        sl/tp: absolute price values or None
        Returns dict from mt5.order_send or fallback dict on error.
        """
        max_attempts = 3
        delays = [1, 2, 4]
        attempt = 0
        last_err = None
        while attempt < max_attempts:
            try:
                if not self.connected:
                    try:
                        self.connect()
                    except Exception:
                        record_exception(
                            "core.data_engine.MetaTraderEngine.execute_trade",
                            operation="connect_before_trade",
                            logger=logging.getLogger(__name__),
                            symbol=symbol,
                            recoverable=True,
                            extra={"action": action},
                        )
                        return {'success': False, 'error': 'not connected'}

                # normalize volume to broker constraints
                norm_vol = self.normalize_volume(symbol, volume)
                if norm_vol is None:
                    return {'success': False, 'error': 'volume_below_min_or_invalid', 'requested_volume': volume}

                tick = mt5.symbol_info_tick(symbol)
                if tick is None:
                    return {'success': False, 'error': 'no tick info'}

                if action.upper() == 'BUY':
                    order_type = mt5.ORDER_TYPE_BUY
                    price = float(getattr(tick, 'ask', None) or getattr(tick, 'last', None))
                else:
                    order_type = mt5.ORDER_TYPE_SELL
                    price = float(getattr(tick, 'bid', None) or getattr(tick, 'last', None))

                request = {
                    'action': mt5.TRADE_ACTION_DEAL,
                    'symbol': symbol,
                    'volume': float(norm_vol),
                    'type': order_type,
                    'price': price,
                    'sl': float(sl) if sl is not None else None,
                    'tp': float(tp) if tp is not None else None,
                    'deviation': int(deviation),
                    'magic': 123456,
                    'comment': 'auto_trade'
                }

                # Pre-send: run order_check to verify required margin and other broker-side validations
                try:
                    check_res = mt5.order_check(request)
                except Exception as e:
                    check_res = None
                    record_exception(
                        "core.data_engine.MetaTraderEngine.execute_trade",
                        operation="order_check",
                        logger=logging.getLogger(__name__),
                        symbol=symbol,
                        recoverable=True,
                    )

                try:
                    from core.mt5_connector import order_check_adapter, estimate_required_margin

                    try:
                        acc = mt5.account_info()
                    except Exception:
                        acc = None

                    check_info = order_check_adapter(check_res, account_info=acc)
                    check_retcode = check_info.get('retcode')
                    margin_required = check_info.get('margin_required')
                    margin_free = check_info.get('margin_free')

                    # fallback estimation when broker does not return required margin in order_check
                    if margin_required is None:
                        margin_required = estimate_required_margin(
                            symbol=symbol,
                            volume=float(norm_vol),
                            mt5_module=mt5,
                            engine=self,
                            account_info=acc
                        )

                    balance = float(getattr(acc, 'balance', 0.0)) if acc is not None else 0.0
                    equity = float(getattr(acc, 'equity', 0.0)) if acc is not None else 0.0
                    leverage = getattr(acc, 'leverage', None) if acc is not None else None
                    logging.info(
                        'Order check for %s: retcode=%s required_margin=%s margin_free=%s balance=%s equity=%s leverage=%s',
                        symbol, check_retcode, margin_required, margin_free, balance, equity, leverage
                    )

                    if margin_required is not None and margin_free is not None and float(margin_required) > float(margin_free):
                        logging.warning('Order check rejected for %s: required_margin %s > margin_free %s', symbol, margin_required, margin_free)
                        return {
                            'success': False,
                            'error': 'no_money',
                            'required_margin': margin_required,
                            'margin_free': margin_free,
                            'retcode': check_retcode
                        }

                    # if check_retcode present and non-zero, abort early (broker-specific)
                    if check_retcode is not None and int(check_retcode) != 0:
                        logging.warning('Order check returned non-zero retcode %s for %s; aborting', check_retcode, symbol)
                        return {'success': False, 'error': 'order_check_failed', 'retcode': check_retcode, 'check': str(check_res)}
                except Exception:
                    record_exception(
                        "core.data_engine.MetaTraderEngine.execute_trade",
                        operation="process_order_check_result",
                        logger=logging.getLogger(__name__),
                        symbol=symbol,
                        recoverable=True,
                    )

                result = mt5.order_send(request)
                # normalize result
                try:
                    ret = {
                        'retcode': int(getattr(result, 'retcode', -1)),
                        'order': getattr(result, 'order', None),
                        'deal': getattr(result, 'deal', None),
                        'price': getattr(result, 'price', price),
                        'comment': getattr(result, 'comment', '')
                    }
                except Exception:
                    ret = {'retcode': -1, 'error': 'unexpected mt5 response'}

                # determine success using MT5 constants when available
                success_codes = set()
                try:
                    success_codes.add(int(mt5.TRADE_RETCODE_DONE))
                except Exception:
                    record_exception(
                        "core.data_engine.MetaTraderEngine.execute_trade",
                        operation="resolve_trade_retcode_done",
                        logger=logging.getLogger(__name__),
                        symbol=symbol,
                        recoverable=True,
                    )
                try:
                    success_codes.add(int(mt5.TRADE_RETCODE_PLACED))
                except Exception:
                    record_exception(
                        "core.data_engine.MetaTraderEngine.execute_trade",
                        operation="resolve_trade_retcode_placed",
                        logger=logging.getLogger(__name__),
                        symbol=symbol,
                        recoverable=True,
                    )

                # fallback: some setups return 0 on success
                success = (ret.get('retcode') in success_codes) or (ret.get('retcode') == 0)
                ret['success'] = success

                if not success:
                    # log mt5 last_error if present
                    try:
                        mt_err = mt5.last_error()
                        logging.warning('Order send failed for %s attempt %s: %s | mt5.last_error=%s', symbol, attempt + 1, ret, mt_err)
                        ret['mt5_last_error'] = mt_err
                    except Exception:
                        logging.warning('Order send failed for %s attempt %s: %s', symbol, attempt + 1, ret)
                    last_err = ret
                    # retry on transient failures
                    attempt += 1
                    if attempt < max_attempts:
                        time.sleep(delays[min(attempt - 1, len(delays) - 1)])
                        continue
                    else:
                        return ret

                # Post-open verification: check positions exist and SL/TP applied
                try:
                    # fetch symbol info for point size
                    info = mt5.symbol_info(symbol)
                    time.sleep(0.5)
                    positions = mt5.positions_get(symbol=symbol)
                    verified = False
                    pos_info = []
                    verify_reasons = []
                    expected_side = str(action or "").upper()
                    point = float(getattr(info, 'point', 0.0)) if info is not None else 0.0
                    if positions:
                        for p in positions:
                            try:
                                p_type = getattr(p, 'type', None)
                                if p_type == getattr(mt5, 'POSITION_TYPE_BUY', 0):
                                    pos_side = 'BUY'
                                elif p_type == getattr(mt5, 'POSITION_TYPE_SELL', 1):
                                    pos_side = 'SELL'
                                else:
                                    pos_side = str(p_type)
                                pos = {
                                    'ticket': getattr(p, 'ticket', None) or getattr(p, 'position', None),
                                    'symbol': symbol,
                                    'volume': getattr(p, 'volume', None),
                                    'price_open': getattr(p, 'price_open', None) or getattr(p, 'price', None),
                                    'sl': getattr(p, 'sl', None),
                                    'tp': getattr(p, 'tp', None),
                                    'type': pos_side,
                                }
                                pos_info.append(pos)
                                row_ok, row_reasons = _verify_position_row_after_fill(
                                    expected_side=expected_side,
                                    requested_volume=norm_vol,
                                    requested_sl=sl,
                                    requested_tp=tp,
                                    point=point,
                                    position_row=pos,
                                )
                                if row_ok:
                                    verified = True
                                else:
                                    verify_reasons.extend([str(r) for r in row_reasons if str(r).strip()])
                            except Exception:
                                record_exception(
                                    "core.data_engine.MetaTraderEngine.execute_trade",
                                    operation="post_open_verify_position_row",
                                    logger=logging.getLogger(__name__),
                                    symbol=symbol,
                                    recoverable=True,
                                )
                                continue
                    ret['verified'] = verified
                    ret['positions'] = pos_info
                    if verify_reasons:
                        uniq_reasons: List[str] = []
                        seen = set()
                        for r in verify_reasons:
                            rs = str(r)
                            if rs and rs not in seen:
                                seen.add(rs)
                                uniq_reasons.append(rs)
                        ret['verify_reasons'] = uniq_reasons
                except Exception:
                    record_exception(
                        "core.data_engine.MetaTraderEngine.execute_trade",
                        operation="post_open_verification",
                        logger=logging.getLogger(__name__),
                        symbol=symbol,
                        recoverable=True,
                    )
                    ret['verified'] = False

                return ret
            except Exception as e:
                record_exception(
                    "core.data_engine.MetaTraderEngine.execute_trade",
                    operation="execute_trade_attempt",
                    logger=logging.getLogger(__name__),
                    symbol=symbol,
                    recoverable=True,
                    extra={"attempt": attempt + 1, "action": action},
                )
                last_err = {'success': False, 'error': str(e)}
                attempt += 1
                if attempt < max_attempts:
                    time.sleep(delays[min(attempt - 1, len(delays) - 1)])
                    continue
                return last_err

    def modify_position(self, position_ticket: int, sl: Optional[float] = None, tp: Optional[float] = None, deviation: int = 20) -> Dict[str, Any]:
        """Modify SL/TP for an existing position identified by `position_ticket`.

        Returns a dict similar to execute_trade with keys including 'retcode' and 'success'.
        """
        try:
            if position_ticket is None:
                return {'success': False, 'error': 'no_ticket'}
            # ensure connection
            if not self.connected:
                try:
                    self.connect(max_retries=2)
                except Exception as e:
                    record_exception(
                        "core.data_engine.MetaTraderEngine.modify_position",
                        operation="connect_before_modify",
                        logger=logging.getLogger(__name__),
                        recoverable=True,
                        extra={"ticket": position_ticket},
                    )
                    return {'success': False, 'error': f'not_connected:{e}'}

            # build request for SL/TP modification
            req = {
                'action': mt5.TRADE_ACTION_SLTP,
                'position': int(position_ticket),
                'sl': float(sl) if sl is not None else None,
                'tp': float(tp) if tp is not None else None,
                'deviation': int(deviation),
                'magic': 123456,
                'comment': 'modify_sltp'
            }

            # attempt send with small retries on transient errors
            attempts = 0
            last_ret = None
            while attempts < 3:
                try:
                    res = mt5.order_send(req)
                except Exception as e:
                    record_exception(
                        "core.data_engine.MetaTraderEngine.modify_position",
                        operation="order_send_modify",
                        logger=logging.getLogger(__name__),
                        recoverable=True,
                        extra={"ticket": position_ticket},
                    )
                    last_ret = {'success': False, 'error': str(e)}
                    attempts += 1
                    time.sleep(1)
                    continue

                try:
                    ret = {
                        'retcode': int(getattr(res, 'retcode', -1)),
                        'comment': getattr(res, 'comment', ''),
                        'order': getattr(res, 'order', None),
                    }
                except Exception:
                    return {'success': False, 'error': 'unexpected_mt5_response'}

                success = False
                try:
                    if int(ret.get('retcode')) in (int(mt5.TRADE_RETCODE_DONE), int(mt5.TRADE_RETCODE_PLACED)):
                        success = True
                except Exception:
                    success = (int(ret.get('retcode', -1)) == 0)

                ret['success'] = success
                if not success:
                    try:
                        ret['mt5_last_error'] = mt5.last_error()
                    except Exception:
                        record_exception(
                            "core.data_engine.MetaTraderEngine.modify_position",
                            operation="mt5_last_error_modify",
                            logger=logging.getLogger(__name__),
                            recoverable=True,
                            extra={"ticket": position_ticket},
                        )
                    last_ret = ret
                    attempts += 1
                    time.sleep(1)
                    continue
                return ret

            # exhausted retries
            return last_ret if last_ret is not None else {'success': False, 'error': 'modify_failed'}
        except Exception as e:
            record_exception(
                "core.data_engine.MetaTraderEngine.modify_position",
                operation="modify_position_outer",
                logger=logging.getLogger(__name__),
                recoverable=True,
                extra={"ticket": position_ticket},
            )
            return {'success': False, 'error': str(e)}

    def close_position(self, position_ticket: int, symbol: str, volume: Optional[float] = None, position_type: Optional[str] = None, deviation: int = 20) -> Dict[str, Any]:
        """Close an open position by sending opposite market order. Fetches vol/type from MT5 if not provided."""
        try:
            if position_ticket is None or not self.connected:
                return {'success': False, 'error': 'no_ticket_or_not_connected'}
            pos_list = mt5.positions_get(ticket=position_ticket)
            if pos_list and len(pos_list) > 0:
                p = pos_list[0]
                volume = float(getattr(p, 'volume', 0)) if volume is None else volume
                pos_type = 'BUY' if getattr(p, 'type', 0) == 0 else 'SELL'
                position_type = position_type or pos_type
            if volume is None or volume <= 0:
                return {'success': False, 'error': 'no_volume'}
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                return {'success': False, 'error': 'no_tick_info'}
            if position_type.upper() == 'BUY':
                close_type = mt5.ORDER_TYPE_SELL
                price = float(getattr(tick, 'bid', None) or getattr(tick, 'last', None))
            else:
                close_type = mt5.ORDER_TYPE_BUY
                price = float(getattr(tick, 'ask', None) or getattr(tick, 'last', None))
            req = {
                'action': mt5.TRADE_ACTION_DEAL,
                'symbol': symbol,
                'volume': float(volume),
                'type': close_type,
                'position': int(position_ticket),
                'price': price,
                'deviation': int(deviation),
                'magic': 123456,
                'comment': 'close_position'
            }
            res = mt5.order_send(req)
            retcode = int(getattr(res, 'retcode', -1))
            success = retcode in (0, int(getattr(mt5, 'TRADE_RETCODE_DONE', 10009)), int(getattr(mt5, 'TRADE_RETCODE_PLACED', 10008)))
            return {'success': success, 'retcode': retcode, 'deal': getattr(res, 'deal', None)}
        except Exception as e:
            logging.exception('close_position failed for ticket %s: %s', position_ticket, e)
            return {'success': False, 'error': str(e)}

    # --- Economic calendar / news helpers ---
    def fetch_news_calendar(self, start: datetime, end: datetime) -> list:
        """Fetch economic calendar events between `start` and `end`.

        Expects an API endpoint returning JSON list of events with at least:
        - 'timestamp' (ISO8601), 'impact' (e.g., 'High'), 'currencies' (list or comma string), 'title'

        The endpoint URL may be provided via env `ECONOMY_CALENDAR_URL`.
        If not configured or the fetch fails, returns an empty list.
        """
        url = os.getenv('ECONOMY_CALENDAR_URL')
        if not url:
            return []
        params = {
            'from': start.isoformat(),
            'to': end.isoformat()
        }
        try:
            r = requests.get(url, params=params, timeout=10)
            r.raise_for_status()
            data = r.json()
            # normalise to list of events
            events = []
            for ev in data:
                try:
                    ts = ev.get('timestamp') or ev.get('time')
                    if ts:
                        ev_time = datetime.fromisoformat(ts)
                    else:
                        continue
                    impact = ev.get('impact') or ev.get('importance') or ev.get('impact_level')
                    currencies = ev.get('currencies') or ev.get('currency') or ev.get('curr')
                    if isinstance(currencies, str):
                        currencies = [c.strip().upper() for c in currencies.replace('/', ',').split(',') if c.strip()]
                    events.append({'time': ev_time, 'impact': impact, 'currencies': currencies, 'title': ev.get('title')})
                except Exception:
                    record_exception(
                        "core.data_engine.MetaTraderEngine.fetch_news_calendar",
                        operation="normalize_news_event",
                        logger=logging.getLogger(__name__),
                        recoverable=True,
                    )
                    continue
            return events
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.fetch_news_calendar",
                operation="fetch_news_calendar_http",
                logger=logging.getLogger(__name__),
                recoverable=True,
                extra={"url": url},
            )
            return []

    def get_recent_high_impact_events(self, window_minutes: int = 30) -> list:
        """Return high-impact events within +/- window_minutes of now.

        The returned events are normalized dicts with keys: time, impact, currencies, title.
        """
        now = datetime.now(timezone.utc)
        start = now - timedelta(minutes=window_minutes)
        end = now + timedelta(minutes=window_minutes)
        events = self.fetch_news_calendar(start, end)
        high = []
        for ev in events:
            imp = str(ev.get('impact') or '').lower()
            if 'high' in imp or 'red' in imp:
                high.append(ev)
        return high

    def is_news_blocking(self, symbol: str, window_minutes: int = 30) -> bool:
        """Return True if there is a high-impact event for `symbol` or USD within +/- window_minutes."""
        try:
            events = self.get_recent_high_impact_events(window_minutes=window_minutes)
            if not events:
                return False
            # derive currencies from symbol like EURUSD -> ['EUR','USD']
            symbol = (symbol or '').upper()
            sym_currencies = []
            if len(symbol) >= 6:
                sym_currencies = [symbol[0:3], symbol[3:6]]

            for ev in events:
                ev_currencies = ev.get('currencies') or []
                # if any overlap or USD involved, block
                if any(c in ev_currencies for c in sym_currencies) or 'USD' in ev_currencies:
                    return True
            return False
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.is_news_blocking",
                operation="is_news_blocking",
                logger=logging.getLogger(__name__),
                symbol=symbol,
                recoverable=True,
            )
            return False
