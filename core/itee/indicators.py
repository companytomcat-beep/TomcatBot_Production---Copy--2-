"""Indicator calculations for ITEE."""

from __future__ import annotations

from typing import Iterable, List, Sequence

import pandas as pd

from .models import Candle


def candles_to_frame(candles: Sequence[Candle]) -> pd.DataFrame:
    rows = [
        {
            "timestamp": int(c.timestamp),
            "open": float(c.open),
            "high": float(c.high),
            "low": float(c.low),
            "close": float(c.close),
            "volume": float(c.volume),
            "synthetic": bool(getattr(c, "synthetic", False)),
        }
        for c in candles
    ]
    if not rows:
        return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])
    df = pd.DataFrame(rows)
    df = df.sort_values("timestamp").reset_index(drop=True)
    return df


def sma(values: Iterable[float], window: int) -> pd.Series:
    s = pd.Series(list(values), dtype="float64")
    return s.rolling(window=max(1, int(window)), min_periods=1).mean()


def ema(values: Iterable[float], span: int) -> pd.Series:
    s = pd.Series(list(values), dtype="float64")
    return s.ewm(span=max(1, int(span)), adjust=False, min_periods=1).mean()


def rolling_std(values: Iterable[float], window: int) -> pd.Series:
    s = pd.Series(list(values), dtype="float64")
    return s.rolling(window=max(1, int(window)), min_periods=1).std(ddof=0)


def true_range(high: pd.Series, low: pd.Series, prev_close: pd.Series) -> pd.Series:
    a = (high - low).abs()
    b = (high - prev_close).abs()
    c = (low - prev_close).abs()
    return pd.concat([a, b, c], axis=1).max(axis=1)


def compute_indicator_frame(candles: Sequence[Candle]) -> pd.DataFrame:
    df = candles_to_frame(candles)
    if df.empty:
        for col in ["ema20", "atr14", "sma_close50", "sma_atr50", "sma_vol20", "std_vol20", "z_vol"]:
            df[col] = pd.Series(dtype="float64")
        return df

    close = pd.to_numeric(df["close"], errors="coerce")
    high = pd.to_numeric(df["high"], errors="coerce")
    low = pd.to_numeric(df["low"], errors="coerce")
    volume = pd.to_numeric(df["volume"], errors="coerce")

    prev_close = close.shift(1).fillna(close)
    tr = true_range(high, low, prev_close)
    atr14 = tr.rolling(window=14, min_periods=1).mean()
    ema20 = close.ewm(span=20, adjust=False, min_periods=1).mean()
    sma_close50 = close.rolling(window=50, min_periods=1).mean()
    sma_atr50 = atr14.rolling(window=50, min_periods=1).mean()
    sma_vol20 = volume.rolling(window=20, min_periods=1).mean()
    std_vol20 = volume.rolling(window=20, min_periods=1).std(ddof=0)
    z_vol = (volume - sma_vol20) / std_vol20.replace(0.0, pd.NA)
    z_vol = z_vol.fillna(0.0)

    out = df.copy()
    out["tr"] = tr
    out["ema20"] = ema20
    out["atr14"] = atr14
    out["sma_close50"] = sma_close50
    out["sma_atr50"] = sma_atr50
    out["sma_vol20"] = sma_vol20
    out["std_vol20"] = std_vol20.fillna(0.0)
    out["z_vol"] = z_vol
    return out


def last_value(series: Sequence[float]) -> float:
    if isinstance(series, pd.Series):
        if len(series) == 0:
            return 0.0
        return float(series.iloc[-1])
    vals: List[float] = list(series)
    if not vals:
        return 0.0
    return float(vals[-1])
