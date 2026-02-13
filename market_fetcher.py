from datetime import datetime, timezone, timedelta
from typing import Optional, Any
import logging
import pandas as pd
from ai_engine.context_processor import set_safety_block

logger = logging.getLogger(__name__)


def get_server_utc_offset(mt5_module) -> Optional[float]:
    """Compute broker server offset in hours relative to UTC.

    Expects mt5_module.server_time() to return a naive or timezone-aware datetime.
    Returns offset in hours (float), or None if cannot determine.
    """
    try:
        if not hasattr(mt5_module, 'server_time'):
            logger.debug('mt5 module has no server_time()')
            return None
        srv = mt5_module.server_time()
        if srv is None:
            return None
        now_utc = datetime.utcnow().replace(tzinfo=timezone.utc)

        # server_time may be a datetime, pandas.Timestamp, or epoch (int/float)
        if isinstance(srv, (int, float)):
            # treat as epoch seconds
            srv_dt = datetime.fromtimestamp(float(srv), tz=timezone.utc)
        else:
            try:
                srv_dt = srv
                if getattr(srv_dt, 'tzinfo', None) is None:
                    # assume the server_time is UTC if naive (best-effort)
                    srv_dt = srv_dt.replace(tzinfo=timezone.utc)
                else:
                    srv_dt = srv_dt.astimezone(timezone.utc)
            except Exception:
                srv_dt = None

        if srv_dt is None:
            return None

        delta = srv_dt - now_utc
        return delta.total_seconds() / 3600.0
    except Exception:
        logger.exception('Failed to determine server UTC offset')
        return None


def is_data_fresh(df: pd.DataFrame, period_minutes: int) -> bool:
    """Return True if last candle timestamp is within 2 periods of now.

    df may have a datetime index or a 'time' column containing datetimes.
    """
    if df is None or len(df) == 0:
        logger.warning('Empty DataFrame passed to is_data_fresh')
        return False
    try:
        if 'time' in df.columns:
            last = pd.to_datetime(df['time'].iloc[-1])
        else:
            # assume index is datetime-like
            last = pd.to_datetime(df.index[-1])

        # convert to python datetime and ensure timezone-aware UTC
        try:
            # pandas Timestamp handling
            if hasattr(last, 'to_pydatetime'):
                last_dt = last.to_pydatetime()
            else:
                last_dt = last
        except Exception:
            last_dt = last

        if getattr(last_dt, 'tzinfo', None) is None:
            # assume UTC for naive timestamps (data_engine writes UTC in normal operation)
            try:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            except Exception:
                pass

        now = datetime.utcnow().replace(tzinfo=timezone.utc)
        age = now - last_dt.astimezone(timezone.utc) if getattr(last_dt, 'tzinfo', None) is not None else now - last_dt
        max_age = timedelta(minutes=period_minutes * 2)
        fresh = age <= max_age
        if not fresh:
            logger.warning('Stale Data: last candle age %s exceeds %s', age, max_age)
        return fresh
    except Exception:
        logger.exception('Failed to evaluate data freshness')
        return False


def ensure_volume(df: pd.DataFrame, symbol: str = None, engine: Optional[Any] = None) -> pd.DataFrame:
    """Ensure DataFrame has a usable volume column. If 'tick_volume' missing or zero,
    try 'real_volume' or synthesize a volume based on ATR/spread heuristic.

    Returns a dataframe with a 'tick_volume' column populated.
    """
    try:
        if df is None or df.empty:
            return df
        if 'tick_volume' in df.columns:
            # if many zeros, treat as missing
            if (df['tick_volume'].fillna(0) > 0).sum() > 0:
                # ensure a generic 'volume' column exists for downstream consumers
                try:
                    df['volume'] = df.get('volume') if 'volume' in df.columns else df['tick_volume']
                except Exception:
                    df['volume'] = df['tick_volume']
                return df
        # try 'real_volume'
        if 'real_volume' in df.columns and df['real_volume'].notna().sum() > 0:
            df['tick_volume'] = df['real_volume']
            try:
                df['volume'] = df.get('volume') if 'volume' in df.columns else df['tick_volume']
            except Exception:
                df['volume'] = df['tick_volume']
            return df

        # fallback: synthesize based on ATR / spread
        # compute simple ATR
        try:
            high = df['high'].astype(float)
            low = df['low'].astype(float)
            close = df['close'].astype(float)
            prev = close.shift(1)
            tr = pd.concat([(high - low).abs(), (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
            atr = tr.rolling(window=14, min_periods=1).mean()
            atr_val = float(atr.iloc[-1]) if not atr.empty else 0.0
            # detect EXTREME volatility: stddev of TR compared to mean
            try:
                tr_std = float(tr.std()) if not tr.empty else 0.0
                tr_mean = float(tr.mean()) if not tr.empty else 0.0
                if tr_mean > 0 and tr_std > 3.0 * tr_mean:
                    # mark safety block via ContextProcessor
                    try:
                        set_safety_block(True, reason='EXTREME_VOL')
                        logger.warning('EXTREME volatility detected for %s; setting safety block', symbol)
                    except Exception:
                        pass
                else:
                    try:
                        set_safety_block(False, reason=None)
                    except Exception:
                        pass
            except Exception:
                pass
        except Exception:
            atr_val = 0.0

        spread = None
        try:
            if engine is not None and hasattr(engine, 'get_market_context'):
                ctx = engine.get_market_context(symbol) if symbol else None
                if ctx and 'spread' in ctx and ctx.get('spread') is not None:
                    spread = float(ctx.get('spread'))
        except Exception:
            spread = None

        # simple heuristic: volume ~= (atr / max(spread, small)) * scale
        small = 1e-6
        denom = float(spread) if (spread is not None and float(spread) > 0.0) else max(small, atr_val)
        scale = 1000.0
        try:
            synth = max(1.0, (atr_val / denom) * scale)
        except Exception:
            synth = 1.0
        # set tick_volume to a constant series scaled by recent volatility
        df['tick_volume'] = synth
        try:
            df['volume'] = df.get('volume') if 'volume' in df.columns else df['tick_volume']
        except Exception:
            df['volume'] = df['tick_volume']
        return df
    except Exception:
        logger.exception('Failed to ensure volume for df')
        return df
