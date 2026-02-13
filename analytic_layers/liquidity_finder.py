from typing import List, Dict, Any, Optional
import numpy as np
import pandas as pd
from core.config_loader import config
import logging


def _get_atr(series_high: pd.Series, series_low: pd.Series, series_close: pd.Series, window: int = 14) -> float:
    # classic ATR calculation (last value)
    if series_high is None or series_high.empty:
        return 0.0
    h = series_high.astype(float)
    l = series_low.astype(float)
    c = series_close.astype(float)
    prev_c = c.shift(1).bfill()
    tr1 = h - l
    tr2 = (h - prev_c).abs()
    tr3 = (l - prev_c).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    if len(tr) == 0:
        return 0.0
    if len(tr) < window:
        return float(tr.mean())
    return float(tr.tail(window).mean())


def find_equal_levels(df: pd.DataFrame, swings: List[Dict[str, Any]], atr_multiplier: Optional[float] = None) -> Dict[str, List[Dict[str, Any]]]:
    """Find Equal Highs (EQH) and Equal Lows (EQL) within tolerance derived from ATR.

    Returns {'eqh': [...], 'eql': [...]} where entries are {'indices': [i,j,...], 'price': float}
    """
    try:
        cfg = config.load()
        mult = float(cfg.get('strategy', {}).get('atr_multiplier', atr_multiplier or 0.5))
        atr_window = int(cfg.get('strategy', {}).get('atr_window', 14))
    except Exception:
        mult = float(atr_multiplier or 0.5)
        atr_window = 14

    atr = _get_atr(df['high'], df['low'], df['close'], window=atr_window)
    tol = atr * mult if atr and mult else 0.0
    highs = [(s['idx'], s['price']) for s in swings if s['type'] == 'high']
    lows = [(s['idx'], s['price']) for s in swings if s['type'] == 'low']

    def _group_levels(items):
        items_sorted = sorted(items, key=lambda x: x[0])
        groups = []
        used = set()
        for i, p in items_sorted:
            if i in used:
                continue
            group = [i]
            for j, q in items_sorted:
                if j == i or j in used:
                    continue
                if abs(q - p) <= tol:
                    group.append(j)
            for idx in group:
                used.add(idx)
            prices = [dict(items)[k] for k in group]
            avg_price = float(np.mean(prices)) if prices else float(p)
            groups.append({'indices': group, 'price': avg_price})
        return groups

    eqh = _group_levels(highs) if highs else []
    eql = _group_levels(lows) if lows else []

    # Detect inducements: a minor swing just before a POI (equal level group)
    inducements = []
    lookback_bars = int(max(1, round(atr_window / 4)))

    # helper to find minor swing within lookback before poi
    def _find_inducement_for_group(group, items, opposite_type='low'):
        poi_indices = sorted(group.get('indices', []))
        if not poi_indices:
            return None
        first_poi_idx = poi_indices[0]
        # search swings of opposite type that occur within lookback_bars before first_poi_idx
        candidates = [s for s in swings if s.get('type') == opposite_type and s.get('idx') < first_poi_idx and s.get('idx') >= first_poi_idx - lookback_bars]
        if not candidates:
            return None
        # pick the most recent prior candidate
        cand = max(candidates, key=lambda x: x.get('idx', 0))
        # ensure candidate is minor relative to the poi price (within half tolerance)
        if abs(cand.get('price') - group.get('price')) <= (tol * 0.5 if tol else 0.0) or tol == 0.0:
            return {'poi_indices': poi_indices, 'poi_price': group.get('price'), 'inducement_idx': cand.get('idx'), 'inducement_price': cand.get('price'), 'type': 'inducement_' + opposite_type}
        return None

    # For EQH (major highs) look for prior minor lows as inducement and vice versa
    for g in eqh:
        ind = _find_inducement_for_group(g, highs, opposite_type='low')
        if ind:
            inducements.append(ind)
    for g in eql:
        ind = _find_inducement_for_group(g, lows, opposite_type='high')
        if ind:
            inducements.append(ind)

    logging.info('Found %s EQH and %s EQL (tol=%s atr=%s) and %s inducements', len(eqh), len(eql), tol, atr, len(inducements))
    return {'eqh': eqh, 'eql': eql, 'atr': atr, 'tolerance': tol, 'inducements': inducements}


# FVG moved to analytic_layers.gap_engine.detect_fvg
from analytic_layers import gap_engine


def detect_fvg(df: pd.DataFrame):
    try:
        return gap_engine.detect_fvg(df)
    except Exception:
        return []
