"""Indicator helpers for AVANDRA v9.1."""

from __future__ import annotations

from typing import Iterable, Sequence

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
            "delta": None if c.delta is None else float(c.delta),
        }
        for c in candles
    ]
    if not rows:
        return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume", "delta"])
    df = pd.DataFrame(rows).sort_values("timestamp").reset_index(drop=True)
    return df


def sma(values: Iterable[float], window: int) -> pd.Series:
    s = pd.Series(list(values), dtype="float64")
    return s.rolling(window=max(1, int(window)), min_periods=1).mean()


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
        for col in ("tr", "atr14", "sma_vol20", "std_delta20", "vol_mult"):
            df[col] = pd.Series(dtype="float64")
        return df

    high = pd.to_numeric(df["high"], errors="coerce")
    low = pd.to_numeric(df["low"], errors="coerce")
    close = pd.to_numeric(df["close"], errors="coerce")
    volume = pd.to_numeric(df["volume"], errors="coerce")
    delta = pd.to_numeric(df["delta"], errors="coerce")

    prev_close = close.shift(1).fillna(close)
    tr = true_range(high, low, prev_close)
    atr14 = tr.rolling(window=14, min_periods=1).mean()
    sma_vol20 = volume.rolling(window=20, min_periods=1).mean()
    std_delta20 = delta.rolling(window=20, min_periods=1).std(ddof=0)

    vol_mult = volume / sma_vol20.replace(0.0, pd.NA)
    out = df.copy()
    out["tr"] = tr
    out["atr14"] = atr14
    out["sma_vol20"] = sma_vol20
    out["std_delta20"] = std_delta20
    out["vol_mult"] = vol_mult.fillna(0.0)
    return out

