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
import threading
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


def compute_incremental_fetch_count(
    *,
    req_count: int,
    probe_bars: int,
    tf_seconds: int,
    cache_max_time: Optional[pd.Timestamp],
    now_utc: Optional[pd.Timestamp] = None,
    backfill_max_bars: int = 80,
    gap_buffer_bars: int = 2,
) -> int:
    """Compute bounded incremental fetch size.

    Behavior:
    - No cache or invalid cache timestamp -> full warmup fetch (`req_count + 2`)
    - Healthy cache -> probe-sized fetch
    - Stale cache -> bounded backfill based on missing bar count
    """
    req = max(10, int(req_count or 100))
    probe = max(3, int(probe_bars or 6))
    full_fetch = max(req + 2, probe)

    if cache_max_time is None:
        return full_fetch
    if int(tf_seconds or 0) <= 0:
        return full_fetch

    try:
        cache_t = pd.to_datetime(cache_max_time, utc=True, errors="coerce")
    except Exception:
        cache_t = pd.NaT
    if pd.isna(cache_t):
        return full_fetch

    now_ts = now_utc if now_utc is not None else pd.Timestamp.now(tz="UTC")
    try:
        now_ts = pd.to_datetime(now_ts, utc=True, errors="coerce")
    except Exception:
        now_ts = pd.Timestamp.now(tz="UTC")
    if pd.isna(now_ts) or now_ts <= cache_t:
        return probe

    stale_seconds = max(0.0, float((now_ts - cache_t).total_seconds()))
    missed_bars = int(stale_seconds // max(1, int(tf_seconds)))
    if missed_bars <= 0:
        return probe

    cap = max(probe, min(int(backfill_max_bars or 80), full_fetch))
    gap_extra = max(0, int(gap_buffer_bars or 0))
    wanted = probe + missed_bars + gap_extra
    return int(min(cap, max(probe, wanted)))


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
        self.root_dir = root_dir
        self.data_history_dir = os.path.join(self.root_dir, "data_history")
        # in-memory cache: { symbol: { timeframe: deque_of_rows_or_df } }
        # we will store full DataFrames but keep only last N rows per timeframe
        self.cache: Dict[str, Dict[str, pd.DataFrame]] = {}
        self._cache_lock = threading.RLock()
        self._history_write_lock = threading.RLock()
        self._history_last_written: Dict[Tuple[str, str], pd.Timestamp] = {}
        self._tick_lock = threading.RLock()
        self._tick_cache: Dict[str, Dict[str, Any]] = {}
        self._tick_thread: Optional[threading.Thread] = None
        self._tick_stop_event = threading.Event()
        self._tick_symbols: List[str] = []
        self._tick_poll_interval_sec: float = 0.5
        self.tick_feed_enabled: bool = False
        self.management_events: List[Dict[str, Any]] = []

        # Incremental data controls (safe defaults preserve legacy behavior unless enabled).
        self.incremental_data_enabled = False
        self.incremental_probe_bars = 6
        self.incremental_backfill_max_bars = 80
        self.incremental_gap_buffer_bars = 2
        self.incremental_closed_bars_only = False
        self.incremental_persist_history = True
        self.incremental_cache_rows = 500

        try:
            from core import config_loader

            cfg = config_loader.config.load() or {}
            execution_cfg = cfg.get("execution", {}) if isinstance(cfg, dict) else {}
            self.incremental_data_enabled = bool(execution_cfg.get("incremental_data_enabled", False))
            self.incremental_probe_bars = max(3, int(execution_cfg.get("incremental_probe_bars", 6)))
            self.incremental_backfill_max_bars = max(10, int(execution_cfg.get("incremental_backfill_max_bars", 80)))
            self.incremental_gap_buffer_bars = max(0, int(execution_cfg.get("incremental_gap_buffer_bars", 2)))
            self.incremental_closed_bars_only = bool(execution_cfg.get("signal_use_closed_bars_only", False))
            self.incremental_persist_history = bool(execution_cfg.get("incremental_persist_history", True))
            self.incremental_cache_rows = max(100, int(execution_cfg.get("incremental_cache_rows", 500)))
            self.tick_feed_enabled = bool(execution_cfg.get("tick_feed_enabled", False))
            self._tick_poll_interval_sec = max(0.2, float(execution_cfg.get("tick_poll_interval_sec", 0.5)))
        except Exception:
            self.incremental_data_enabled = False
            self.incremental_probe_bars = 6
            self.incremental_backfill_max_bars = 80
            self.incremental_gap_buffer_bars = 2
            self.incremental_closed_bars_only = False
            self.incremental_persist_history = True
            self.incremental_cache_rows = 500
            self.tick_feed_enabled = False
            self._tick_poll_interval_sec = 0.5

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

    def _update_cache(self, symbol: str, timeframe: str, df: pd.DataFrame, max_rows: Optional[int] = None):
        try:
            rows_limit = int(max_rows if max_rows is not None else self.incremental_cache_rows)
            rows_limit = max(50, rows_limit)
            with self._cache_lock:
                if symbol not in self.cache:
                    self.cache[symbol] = {}
                trimmed = df.tail(rows_limit).copy()
                self.cache[symbol][timeframe] = trimmed
        except Exception:
            logging.exception('Failed to update in-memory cache for %s %s', symbol, timeframe)

    def get_cached(self, symbol: str, timeframe: str) -> Optional[pd.DataFrame]:
        with self._cache_lock:
            df = self.cache.get(symbol, {}).get(timeframe)
            return df.copy() if isinstance(df, pd.DataFrame) else None

    def _timeframe_map(self) -> Dict[str, Any]:
        return {
            'D1': getattr(mt5, 'TIMEFRAME_D1', None),
            'H4': getattr(mt5, 'TIMEFRAME_H4', None),
            'H1': getattr(mt5, 'TIMEFRAME_H1', None),
            'M15': getattr(mt5, 'TIMEFRAME_M15', None),
            'M5': getattr(mt5, 'TIMEFRAME_M5', None),
            'M1': getattr(mt5, 'TIMEFRAME_M1', None),
        }

    def _timeframe_seconds(self, tf_name: str) -> int:
        mapping = {
            "M1": 60,
            "M5": 300,
            "M15": 900,
            "H1": 3600,
            "H4": 14400,
            "D1": 86400,
        }
        return int(mapping.get(str(tf_name).upper(), 0))

    def _resolve_timeframe(self, timeframe: Any) -> Tuple[Optional[Any], str]:
        tf_map = self._timeframe_map()
        if isinstance(timeframe, str):
            tf_name = str(timeframe).upper()
            return tf_map.get(tf_name), tf_name
        for name, const_val in tf_map.items():
            if const_val is not None and timeframe == const_val:
                return const_val, name
        return timeframe, str(timeframe)

    def _normalize_rates_frame(self, rates: Any) -> pd.DataFrame:
        expected = ['time', 'open', 'high', 'low', 'close', 'tick_volume']
        if rates is None:
            return pd.DataFrame(columns=expected)
        try:
            df = pd.DataFrame(rates)
        except Exception:
            return pd.DataFrame(columns=expected)
        available = [c for c in expected if c in df.columns]
        df = df[available]
        if 'time' in df.columns:
            try:
                df['time'] = pd.to_datetime(df['time'], unit='s', utc=True)
            except Exception:
                try:
                    df['time'] = pd.to_datetime(df['time'], unit='s')
                    if df['time'].dt.tz is None:
                        df['time'] = df['time'].dt.tz_localize('UTC')
                except Exception:
                    pass
        if 'time' in df.columns:
            df = df.dropna(subset=['time'])
            df = df.sort_values('time').drop_duplicates(subset=['time']).reset_index(drop=True)
        return df

    def _fetch_rates_once(self, symbol: str, tf_const: Any, count: int, timeframe_label: str) -> Any:
        rates = None
        try:
            rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, int(count))
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.fetch_symbol_data",
                operation="copy_rates_from_pos",
                logger=logging.getLogger(__name__),
                symbol=symbol,
                timeframe=str(timeframe_label),
                recoverable=True,
            )
            rates = None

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
                timeframe=str(timeframe_label),
                recoverable=True,
            )
        return rates

    def _drop_open_bar(self, df: pd.DataFrame, tf_name: str) -> pd.DataFrame:
        if df is None or df.empty or "time" not in df.columns:
            return df
        tf_sec = self._timeframe_seconds(tf_name)
        if tf_sec <= 0:
            return df.iloc[:-1].copy().reset_index(drop=True) if len(df) > 1 else df
        try:
            last_t = pd.to_datetime(df["time"].iat[-1], utc=True, errors="coerce")
            if pd.isna(last_t):
                return df
            now_utc = pd.Timestamp.now(tz="UTC")
            if now_utc < (last_t + pd.Timedelta(seconds=tf_sec)):
                return df.iloc[:-1].copy().reset_index(drop=True) if len(df) > 1 else df.iloc[0:0].copy()
            return df
        except Exception:
            return df.iloc[:-1].copy().reset_index(drop=True) if len(df) > 1 else df

    def _history_path(self, symbol: str, tf_name: str) -> str:
        return os.path.join(self.data_history_dir, f"{symbol}_{tf_name}.csv")

    def _get_history_last_ts(self, key: Tuple[str, str], path: str) -> Optional[pd.Timestamp]:
        last_ts = self._history_last_written.get(key)
        if last_ts is not None:
            return last_ts
        if not os.path.exists(path):
            return None
        try:
            tail = pd.read_csv(path, usecols=["time"]).tail(1)
            if tail.empty:
                return None
            t = pd.to_datetime(tail["time"].iloc[-1], utc=True, errors="coerce")
            if pd.notna(t):
                self._history_last_written[key] = t
                return t
        except Exception:
            return None
        return None

    def _append_history_rows(self, symbol: str, tf_name: str, rows: pd.DataFrame) -> None:
        if not self.incremental_persist_history:
            return
        if rows is None or rows.empty or "time" not in rows.columns:
            return
        key = (str(symbol).upper(), str(tf_name).upper())
        path = self._history_path(symbol, tf_name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with self._history_write_lock:
            last_ts = self._get_history_last_ts(key, path)
            out = rows.copy()
            out["time"] = pd.to_datetime(out["time"], utc=True, errors="coerce")
            out = out.dropna(subset=["time"]).sort_values("time").drop_duplicates(subset=["time"])
            if last_ts is not None:
                out = out[out["time"] > last_ts]
            if out.empty:
                return
            out_write = out.copy()
            out_write["time"] = out_write["time"].astype(str)
            write_header = not os.path.exists(path)
            out_write.to_csv(path, mode="a", index=False, header=write_header)
            self._history_last_written[key] = pd.to_datetime(out["time"].iloc[-1], utc=True, errors="coerce")

    def fetch_symbol_data(
        self,
        symbol: str,
        timeframe,
        count: int = 100,
        *,
        closed_only: bool = False,
        incremental: Optional[bool] = None,
    ) -> pd.DataFrame:
        """Fetch candles for a single `symbol` and `timeframe`.

        Supports incremental mode with sliding in-memory window and optional
        historical CSV append for newly closed bars.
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

        tf_const, tf_name = self._resolve_timeframe(timeframe)
        if tf_const is None:
            logging.warning('fetch_symbol_data: unknown timeframe %s', timeframe)
            return pd.DataFrame(columns=expected)

        req_count = max(10, int(count or 100))
        use_incremental = self.incremental_data_enabled if incremental is None else bool(incremental)
        close_only = bool(closed_only or self.incremental_closed_bars_only)

        if not use_incremental:
            rates = self._fetch_rates_once(symbol, tf_const, req_count, tf_name)
            df = self._normalize_rates_frame(rates)
            if close_only:
                df = self._drop_open_bar(df, tf_name)
            if len(df) < int(req_count):
                logging.warning('fetch_symbol_data: %s %s got %s/%s candles', symbol, str(tf_name), len(df), req_count)
            try:
                self._update_cache(symbol, str(tf_name), df, max_rows=max(self.incremental_cache_rows, req_count))
            except Exception:
                record_exception(
                    "core.data_engine.MetaTraderEngine.fetch_symbol_data",
                    operation="update_cache",
                    logger=logging.getLogger(__name__),
                    symbol=symbol,
                    timeframe=str(tf_name),
                    recoverable=True,
                )
            return df.tail(req_count).reset_index(drop=True).copy()

        cache_df = self.get_cached(symbol, str(tf_name))
        probe = max(3, int(self.incremental_probe_bars))
        cache_max_t = None
        if cache_df is not None and not cache_df.empty and "time" in cache_df.columns:
            try:
                cache_max_t = pd.to_datetime(cache_df["time"].max(), utc=True, errors="coerce")
            except Exception:
                cache_max_t = None
        fetch_count = compute_incremental_fetch_count(
            req_count=req_count,
            probe_bars=probe,
            tf_seconds=self._timeframe_seconds(tf_name),
            cache_max_time=cache_max_t,
            backfill_max_bars=self.incremental_backfill_max_bars,
            gap_buffer_bars=self.incremental_gap_buffer_bars,
        )
        if fetch_count > probe:
            logging.debug(
                "incremental fetch backfill %s %s: probe=%s fetch_count=%s req_count=%s",
                symbol,
                str(tf_name),
                probe,
                fetch_count,
                req_count,
            )
        rates = self._fetch_rates_once(symbol, tf_const, fetch_count, tf_name)
        recent_df = self._normalize_rates_frame(rates)
        if close_only:
            recent_df = self._drop_open_bar(recent_df, tf_name)

        if cache_df is None or cache_df.empty:
            df = recent_df.copy()
            if df.empty:
                mt5_err = None
                try:
                    mt5_err = mt5.last_error()
                except Exception:
                    mt5_err = None
                logging.warning('fetch_symbol_data: no data for %s %s -> %s', symbol, str(tf_name), mt5_err)
                return pd.DataFrame(columns=expected)
            self._append_history_rows(symbol, tf_name, df)
            self._update_cache(symbol, str(tf_name), df, max_rows=max(self.incremental_cache_rows, req_count))
            return df.tail(req_count).reset_index(drop=True).copy()

        # Merge recent probe with cached window; this gives incremental updates while
        # protecting against short disconnect gaps.
        combined = cache_df.copy()
        if not recent_df.empty:
            try:
                cached_max_t = pd.to_datetime(combined["time"].max(), utc=True, errors="coerce")
            except Exception:
                cached_max_t = pd.NaT
            combined = pd.concat([combined, recent_df], ignore_index=True)
            combined["time"] = pd.to_datetime(combined["time"], utc=True, errors="coerce")
            combined = combined.dropna(subset=["time"]).sort_values("time").drop_duplicates(subset=["time"]).reset_index(drop=True)
            if pd.notna(cached_max_t):
                new_rows = combined[combined["time"] > cached_max_t]
            else:
                new_rows = combined.copy()
            if not new_rows.empty:
                self._append_history_rows(symbol, tf_name, new_rows)
        combined_limit = max(self.incremental_cache_rows, req_count)
        if len(combined) > combined_limit:
            overflow = combined.iloc[: len(combined) - combined_limit].copy()
            if not overflow.empty:
                self._append_history_rows(symbol, tf_name, overflow)
            combined = combined.tail(combined_limit).reset_index(drop=True)

        self._update_cache(symbol, str(tf_name), combined, max_rows=combined_limit)
        return combined.tail(req_count).reset_index(drop=True).copy()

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

    def _update_tick_cache(self, symbol: str, tick: Any, *, source: str = "direct") -> None:
        if tick is None:
            return
        try:
            ask = getattr(tick, "ask", None)
            bid = getattr(tick, "bid", None)
            last = getattr(tick, "last", None)
            tick_time = getattr(tick, "time", None)
            tick_time_msc = getattr(tick, "time_msc", None)
            if ask is None and bid is None and last is None:
                return
            rec = {
                "symbol": str(symbol),
                "ask": float(ask) if ask is not None else None,
                "bid": float(bid) if bid is not None else None,
                "last": float(last) if last is not None else None,
                "time": int(tick_time) if tick_time is not None else None,
                "time_msc": int(tick_time_msc) if tick_time_msc is not None else None,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "source": str(source),
            }
            with self._tick_lock:
                self._tick_cache[str(symbol)] = rec
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine._update_tick_cache",
                operation="update_tick_cache",
                logger=logging.getLogger(__name__),
                symbol=str(symbol),
                recoverable=True,
            )

    def _tick_feed_loop(self) -> None:
        while not self._tick_stop_event.is_set():
            with self._tick_lock:
                symbols = list(self._tick_symbols)
                poll_interval = float(self._tick_poll_interval_sec)
            if not symbols:
                self._tick_stop_event.wait(max(0.2, poll_interval))
                continue
            for symbol in symbols:
                if self._tick_stop_event.is_set():
                    break
                try:
                    tick = mt5.symbol_info_tick(symbol)
                    if tick is not None:
                        self._update_tick_cache(symbol, tick, source="thread")
                except Exception:
                    record_exception(
                        "core.data_engine.MetaTraderEngine._tick_feed_loop",
                        operation="symbol_info_tick",
                        logger=logging.getLogger(__name__),
                        symbol=str(symbol),
                        recoverable=True,
                    )
            self._tick_stop_event.wait(max(0.2, poll_interval))

    def start_tick_feed(self, symbols: Optional[List[str]] = None, interval_sec: Optional[float] = None) -> bool:
        """Start background tick polling for realtime price cache."""
        try:
            with self._tick_lock:
                if interval_sec is not None:
                    self._tick_poll_interval_sec = max(0.2, float(interval_sec))
                if symbols:
                    uniq: List[str] = []
                    for raw in symbols:
                        s = str(raw or "").strip()
                        if not s:
                            continue
                        if s not in uniq:
                            uniq.append(s)
                    if uniq:
                        self._tick_symbols = uniq
                if not self._tick_symbols:
                    return False
                if self._tick_thread is not None and self._tick_thread.is_alive():
                    return True
                self._tick_stop_event.clear()
                self._tick_thread = threading.Thread(
                    target=self._tick_feed_loop,
                    name="mt5_tick_feed",
                    daemon=True,
                )
                self._tick_thread.start()
            logging.info(
                "Tick feed started: symbols=%d interval=%.3fs",
                len(self._tick_symbols),
                float(self._tick_poll_interval_sec),
            )
            return True
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.start_tick_feed",
                operation="start_tick_feed",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
            return False

    def stop_tick_feed(self, timeout_sec: float = 2.0) -> None:
        try:
            self._tick_stop_event.set()
            th = None
            with self._tick_lock:
                th = self._tick_thread
            if th is not None and th.is_alive():
                th.join(timeout=max(0.1, float(timeout_sec)))
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.stop_tick_feed",
                operation="stop_tick_feed",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        finally:
            with self._tick_lock:
                self._tick_thread = None

    def get_latest_tick(self, symbol: str) -> Optional[Dict[str, Any]]:
        with self._tick_lock:
            rec = self._tick_cache.get(str(symbol))
            return dict(rec) if isinstance(rec, dict) else None

    def get_latest_price(self, symbol: str, side: Optional[str] = None) -> Optional[float]:
        tick = self.get_latest_tick(symbol)
        if not tick:
            try:
                raw_tick = mt5.symbol_info_tick(symbol)
                if raw_tick is not None:
                    self._update_tick_cache(symbol, raw_tick, source="direct")
                    tick = self.get_latest_tick(symbol)
            except Exception:
                tick = None
        if not tick:
            return None
        side_norm = str(side or "").strip().upper()
        ask = tick.get("ask")
        bid = tick.get("bid")
        last = tick.get("last")
        try:
            if side_norm == "BUY":
                if ask is not None:
                    return float(ask)
                if last is not None:
                    return float(last)
                if bid is not None:
                    return float(bid)
            elif side_norm == "SELL":
                if bid is not None:
                    return float(bid)
                if last is not None:
                    return float(last)
                if ask is not None:
                    return float(ask)
            else:
                if ask is not None and bid is not None:
                    return float((float(ask) + float(bid)) / 2.0)
                if last is not None:
                    return float(last)
                if ask is not None:
                    return float(ask)
                if bid is not None:
                    return float(bid)
        except Exception:
            return None
        return None

    def get_market_context(self, symbol: str) -> Dict[str, Optional[float]]:
        """Return current spread and ATR (H1) for given symbol.

        Returns: {'spread': float_or_None, 'atr': float_or_None}
        """
        spread = None
        atr = None
        tick_cached = self.get_latest_tick(symbol)
        if tick_cached is not None:
            try:
                ask = tick_cached.get("ask")
                bid = tick_cached.get("bid")
                if ask is not None and bid is not None:
                    spread = float(abs(float(ask) - float(bid)))
            except Exception:
                spread = None
        try:
            if spread is None:
                tick = mt5.symbol_info_tick(symbol)
                if tick is not None:
                    # prefer ask-bid when available
                    ask = getattr(tick, 'ask', None)
                    bid = getattr(tick, 'bid', None)
                    if ask is not None and bid is not None:
                        spread = float(abs(ask - bid))
                    self._update_tick_cache(symbol, tick, source="direct")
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
        self.stop_tick_feed()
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

    def get_open_positions_full(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return full broker position rows using original MT5 field names."""
        try:
            raw_positions = mt5.positions_get(symbol=symbol) if symbol else mt5.positions_get()
            if raw_positions is None:
                return []
            out: List[Dict[str, Any]] = []
            for row in raw_positions:
                rec = self._mt5_row_to_dict(row)
                if rec:
                    out.append(rec)
            return out
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.get_open_positions_full",
                operation="positions_get_full",
                logger=logging.getLogger(__name__),
                symbol=symbol,
                recoverable=True,
            )
            return []

    def ensure_symbols_selected(self, symbols: List[str]) -> Dict[str, bool]:
        """Request all provided symbols to be selected/visible in the terminal."""
        out: Dict[str, bool] = {}
        for raw_symbol in list(symbols or []):
            symbol = str(raw_symbol or "").strip()
            if not symbol:
                continue
            try:
                out[symbol] = bool(mt5.symbol_select(symbol, True))
            except Exception:
                record_exception(
                    "core.data_engine.MetaTraderEngine.ensure_symbols_selected",
                    operation="symbol_select",
                    logger=logging.getLogger(__name__),
                    symbol=symbol,
                    recoverable=True,
                )
                out[symbol] = False
        return out

    def _mt5_row_to_dict(self, row: Any) -> Dict[str, Any]:
        """Convert MT5 namedtuple-like rows to plain dicts without losing fields."""
        try:
            if row is None:
                return {}
            if hasattr(row, "_asdict"):
                raw = row._asdict()
            else:
                fields = list(getattr(row, "_fields", []) or [])
                raw = {str(name): getattr(row, name, None) for name in fields}
            out: Dict[str, Any] = {}
            for key, value in dict(raw or {}).items():
                name = str(key)
                if isinstance(value, datetime):
                    try:
                        if value.tzinfo is None:
                            out[name] = value.replace(tzinfo=timezone.utc).isoformat()
                        else:
                            out[name] = value.astimezone(timezone.utc).isoformat()
                    except Exception:
                        out[name] = str(value)
                else:
                    out[name] = value
            return out
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine._mt5_row_to_dict",
                operation="coerce_mt5_row",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
            return {}

    def get_history_deals(
        self,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """Return MT5 deal history rows with original field names preserved."""
        try:
            if not self.connected:
                self.connect(max_retries=2)
            start = date_from or datetime(2000, 1, 1, tzinfo=timezone.utc)
            end = date_to or datetime.now(timezone.utc)
            raw_rows = mt5.history_deals_get(start, end)
            if raw_rows is None:
                return []
            out: List[Dict[str, Any]] = []
            for row in raw_rows:
                rec = self._mt5_row_to_dict(row)
                if rec:
                    out.append(rec)
            return out
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.get_history_deals",
                operation="history_deals_get",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
            return []

    def get_history_orders(
        self,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """Return MT5 order history rows with original field names preserved."""
        try:
            if not self.connected:
                self.connect(max_retries=2)
            start = date_from or datetime(2000, 1, 1, tzinfo=timezone.utc)
            end = date_to or datetime.now(timezone.utc)
            raw_rows = mt5.history_orders_get(start, end)
            if raw_rows is None:
                return []
            out: List[Dict[str, Any]] = []
            for row in raw_rows:
                rec = self._mt5_row_to_dict(row)
                if rec:
                    out.append(rec)
            return out
        except Exception:
            record_exception(
                "core.data_engine.MetaTraderEngine.get_history_orders",
                operation="history_orders_get",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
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
