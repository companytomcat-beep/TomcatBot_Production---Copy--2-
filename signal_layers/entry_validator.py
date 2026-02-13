from typing import Optional, Dict, Any
import pandas as pd
import logging


def calculate_displacement_velocity(df: pd.DataFrame, sweep_idx: int, return_idx: Optional[int] = None, lookback: int = 10) -> Dict[str, Any]:
    """Calculate displacement velocity of the return candle(s).

    Logic:
      - Compute average absolute body size over previous `lookback` candles before the sweep.
      - Measure body size of the return candle (if provided) or the candle immediately after the sweep.
      - Displacement confirmed if return_body >= 1.5 * avg_body.

    Returns {'avg_body': float, 'return_body': float, 'ratio': float, 'displacement': bool}
    """
    out = {'avg_body': 0.0, 'return_body': 0.0, 'ratio': 0.0, 'displacement': False}
    if df is None or len(df) == 0 or sweep_idx < 0 or sweep_idx >= len(df):
        return out

    try:
        # compute average body size of previous lookback candles ending before sweep_idx
        start = max(0, sweep_idx - lookback)
        priors = df.iloc[start:sweep_idx]
        if priors is None or len(priors) == 0:
            return out
        bodies = (priors['close'].astype(float) - priors['open'].astype(float)).abs()
        avg_body = float(bodies.mean()) if len(bodies) > 0 else 0.0

        # determine return index
        ridx = return_idx if (return_idx is not None and 0 <= return_idx < len(df)) else (sweep_idx + 1 if sweep_idx + 1 < len(df) else None)
        if ridx is None:
            out['avg_body'] = avg_body
            return out

        ret_body = abs(float(df['close'].iat[ridx]) - float(df['open'].iat[ridx]))
        ratio = (ret_body / avg_body) if avg_body and avg_body > 0 else float('inf') if ret_body > 0 else 0.0
        displacement = True if ratio >= 1.5 else False
        out.update({'avg_body': avg_body, 'return_body': ret_body, 'ratio': ratio, 'displacement': displacement})
        return out
    except Exception:
        logging.exception('calculate_displacement_velocity failed')
        return out
