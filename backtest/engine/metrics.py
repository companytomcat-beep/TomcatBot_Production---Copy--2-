"""Runtime ATR/regime metrics built from OHLC frames."""
from __future__ import annotations

import math
from typing import Any, Dict, Optional

import pandas as pd

def _compute_true_range_series(df: Optional[pd.DataFrame]) -> pd.Series:
    if df is None or df.empty:
        return pd.Series(dtype=float)
    try:
        high = pd.to_numeric(df.get("high"), errors="coerce")
        low = pd.to_numeric(df.get("low"), errors="coerce")
        close = pd.to_numeric(df.get("close"), errors="coerce")
        prev = close.shift(1)
        return pd.concat(
            [
                (high - low).abs(),
                (high - prev).abs(),
                (low - prev).abs(),
            ],
            axis=1,
        ).max(axis=1)
    except Exception:
        return pd.Series(dtype=float)


def _compute_atr_series_from_tr(tr: pd.Series, period: int) -> pd.Series:
    if tr is None or tr.empty:
        return pd.Series(dtype=float)
    return tr.rolling(window=max(2, int(period)), min_periods=1).mean()


def _compute_regime_series_from_tr(tr: pd.Series, atr_series: pd.Series) -> pd.Series:
    if tr is None or tr.empty or atr_series is None or atr_series.empty:
        return pd.Series(dtype=object)
    avg_atr = atr_series.expanding(min_periods=1).mean()
    ratio = (atr_series / avg_atr.replace(0.0, pd.NA)).fillna(1.0)
    tr_mean = tr.expanding(min_periods=1).mean()
    tr_std = tr.expanding(min_periods=2).std(ddof=1).fillna(0.0)
    regime = pd.Series("NORMAL", index=atr_series.index, dtype=object)
    regime.loc[ratio < 0.7] = "QUIET"
    regime.loc[ratio > 1.3] = "VOLATILE"
    regime.loc[(tr_mean > 0) & (tr_std > (3.0 * tr_mean))] = "EXTREME"
    return regime


def _build_entry_runtime_metrics(df: Optional[pd.DataFrame]) -> Dict[str, Any]:
    tr = _compute_true_range_series(df)
    atr_default = _compute_atr_series_from_tr(tr, period=14)
    return {
        "tr": tr,
        "atr_cache": {14: atr_default} if not atr_default.empty else {},
        "regime_cache": {14: _compute_regime_series_from_tr(tr, atr_default)} if not atr_default.empty else {},
    }
