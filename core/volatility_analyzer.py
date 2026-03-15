import pandas as pd
from typing import Dict, Any


def analyze_volatility(df: pd.DataFrame, atr_window: int = 14) -> Dict[str, Any]:
    """Analyze volatility regime using ATR ratio heuristics.

    Returns dict: { 'regime': 'QUIET'|'NORMAL'|'VOLATILE'|'EXTREME', 'atr': float, 'avg_atr': float, 'ratio': float }
    """
    if df is None or df.empty:
        return {"regime": "NORMAL", "atr": 0.0, "avg_atr": 0.0, "ratio": 1.0}

    high = df["high"].astype(float)
    low = df["low"].astype(float)
    close = df["close"].astype(float)
    prev = close.shift(1)
    tr1 = (high - low).abs()
    tr2 = (high - prev).abs()
    tr3 = (low - prev).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr_series = tr.rolling(window=atr_window, min_periods=1).mean()
    last_atr = float(atr_series.iloc[-1]) if not atr_series.empty else 0.0
    avg_atr = float(atr_series.mean()) if not atr_series.empty else 0.0
    ratio = (last_atr / avg_atr) if avg_atr > 0 else 1.0

    # Heuristic thresholds: quiet if <0.7, volatile if >1.3
    # Additionally detect EXTREME regime if TR stddev is far above mean.
    try:
        tr_std = float(tr.std()) if not tr.empty else 0.0
        tr_mean = float(tr.mean()) if not tr.empty else 0.0
        if tr_mean > 0 and tr_std > 3.0 * tr_mean:
            regime = "EXTREME"
            return {
                "regime": regime,
                "atr": last_atr,
                "avg_atr": avg_atr,
                "ratio": ratio,
                "tr_std": tr_std,
                "tr_mean": tr_mean,
            }
    except Exception:
        pass

    if ratio < 0.7:
        regime = "QUIET"
    elif ratio > 1.3:
        regime = "VOLATILE"
    else:
        regime = "NORMAL"

    return {"regime": regime, "atr": last_atr, "avg_atr": avg_atr, "ratio": ratio}
