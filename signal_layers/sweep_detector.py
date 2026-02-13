from typing import Optional, Dict, Any
import pandas as pd
import logging
from signal_layers.entry_validator import calculate_displacement_velocity as _calculate_displacement_velocity


def volume_confirmation(df: pd.DataFrame, idx: int, window: int = 20, multiplier: float = 1.2) -> bool:
    """Return True if volume at idx (or the next candle) >= multiplier * MA(volume, window).

    Uses the larger of the sweep or return candle volumes when available.
    """
    if df is None or len(df) == 0:
        return False
    vol = df.get('volume')
    if vol is None:
        return False
    vol = vol.astype(float)
    ma = vol.rolling(window, min_periods=1).mean()
    try:
        base = float(ma.iat[idx])
    except Exception:
        base = float(ma.iloc[-1]) if len(ma) > 0 else 0.0
    try:
        v0 = float(vol.iat[idx])
    except Exception:
        v0 = 0.0
    v1 = 0.0
    if idx + 1 < len(vol):
        try:
            v1 = float(vol.iat[idx + 1])
        except Exception:
            v1 = 0.0
    peak = max(v0, v1)
    logging.debug('Volume confirmation: idx=%s v0=%s v1=%s ma=%s peak=%s thr=%s', idx, v0, v1, base, peak, multiplier * base)
    if base <= 0:
        return False
    return peak >= (multiplier * base)


def analyze_volume_price_divergence(df: pd.DataFrame, sweep_idx: int, return_idx: Optional[int] = None, window: int = 20) -> Dict[str, Any]:
    """Analyze divergence between price expansion and volume expansion around a sweep.

    Returns:
      {'divergence': bool, 'price_ratio': float, 'volume_ratio': float, 'divergence_score': float}
    """
    out = {'divergence': False, 'price_ratio': 0.0, 'volume_ratio': 0.0, 'divergence_score': 0.0}
    if df is None or len(df) == 0 or sweep_idx < 0 or sweep_idx >= len(df):
        return out
    try:
        if 'volume' not in df.columns:
            return out

        vol = df['volume'].astype(float)
        hi = df['high'].astype(float)
        lo = df['low'].astype(float)
        rng = (hi - lo).abs()
        avg_rng = float(rng.rolling(window, min_periods=1).mean().iat[sweep_idx])
        avg_vol = float(vol.rolling(window, min_periods=1).mean().iat[sweep_idx])
        if avg_rng <= 0 or avg_vol <= 0:
            return out

        ridx = sweep_idx if return_idx is None else int(return_idx)
        ridx = max(0, min(ridx, len(df) - 1))

        event_rng = max(float(rng.iat[sweep_idx]), float(rng.iat[ridx]))
        event_vol = max(float(vol.iat[sweep_idx]), float(vol.iat[ridx]))
        price_ratio = event_rng / avg_rng
        volume_ratio = event_vol / avg_vol
        divergence_score = abs(price_ratio - volume_ratio)
        out.update({
            'price_ratio': price_ratio,
            'volume_ratio': volume_ratio,
            'divergence_score': divergence_score,
            'divergence': divergence_score >= 0.75
        })
        return out
    except Exception:
        logging.exception('analyze_volume_price_divergence failed')
        return out


def check_liquidity_sweep(df: pd.DataFrame, level_price: float, direction: str, sweep_idx: int) -> Dict[str, Any]:
    """Detect a 'snatch' liquidity sweep.

    direction: 'bullish' when level is an EQH/swing high (price breaks above then returns),
               'bearish' when level is an EQ L / swing low (price breaks below then returns).

    Requirements:
      - The candle at `sweep_idx` must have price wick that exceeds `level_price` in the expected direction.
      - The same candle or the next candle must close back inside the level (body close <= level for bullish return, >= level for bearish return).
      - Volume confirmation: sweep or return candle volume >= 1.2 * MA20(volume).

    Returns {'swept': bool, 'volume_confirmed': bool, 'return_idx': Optional[int]}
    """
    res = {
        'swept': False,
        'volume_confirmed': False,
        'return_idx': None,
        'divergence': False,
        'price_ratio': 0.0,
        'volume_ratio': 0.0,
        'divergence_score': 0.0,
    }
    if df is None or sweep_idx < 0 or sweep_idx >= len(df):
        return res

    try:
        h = float(df['high'].iat[sweep_idx])
        l = float(df['low'].iat[sweep_idx])
        c = float(df['close'].iat[sweep_idx])
    except Exception:
        return res

    if direction == 'bullish':
        # must exceed level by wick
        if h <= level_price:
            return res
        # check if same candle closed back inside
        if c <= level_price:
            ret_idx = sweep_idx
        else:
            # check next candle close
            if sweep_idx + 1 < len(df) and float(df['close'].iat[sweep_idx + 1]) <= level_price:
                ret_idx = sweep_idx + 1
            else:
                return res
    else:
        # bearish: wick breaks below level
        if l >= level_price:
            return res
        if c >= level_price:
            ret_idx = sweep_idx
        else:
            if sweep_idx + 1 < len(df) and float(df['close'].iat[sweep_idx + 1]) >= level_price:
                ret_idx = sweep_idx + 1
            else:
                return res

    res['swept'] = True
    res['return_idx'] = int(ret_idx)
    # volume confirmation
    try:
        vol_ok = volume_confirmation(df, sweep_idx)
    except Exception:
        vol_ok = False
    # also consider return candle if different
    if not vol_ok and res['return_idx'] is not None and res['return_idx'] != sweep_idx:
        try:
            vol_ok = volume_confirmation(df, res['return_idx'])
        except Exception:
            vol_ok = False

    res['volume_confirmed'] = bool(vol_ok)
    div = analyze_volume_price_divergence(df, sweep_idx, return_idx=res.get('return_idx'))
    res.update(div)
    return res


def calculate_displacement_velocity(df: pd.DataFrame, sweep_idx: int, return_idx: Optional[int] = None, lookback: int = 10) -> Dict[str, Any]:
    """Compatibility wrapper around entry_validator.calculate_displacement_velocity."""
    return _calculate_displacement_velocity(df, sweep_idx, return_idx=return_idx, lookback=lookback)
