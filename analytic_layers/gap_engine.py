from typing import List, Dict, Any
import pandas as pd
import logging


def detect_fvg(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """Detect Fair Value Gaps (FVG) using 3-candle imbalance rule.

    For each triple (i-2, i-1, i):
      - Bullish FVG if high[i-2] < low[i]
      - Bearish FVG if low[i-2] > high[i]

    Returns list of {'type':'bullish'|'bearish','top':float,'bottom':float,'mid':float,'from_idx':int,'to_idx':int}
    """
    res = []
    if df is None or len(df) < 3:
        return res
    h = df['high'].astype(float).values
    l = df['low'].astype(float).values
    for i in range(2, len(df)):
        if h[i - 2] < l[i]:
            top = float(h[i - 2])
            bottom = float(l[i])
            mid = (top + bottom) / 2.0
            res.append({
                'type': 'bullish',
                'top': top,
                'bottom': bottom,
                'mid': mid,
                'size': abs(bottom - top),
                'from_idx': i - 2,
                'to_idx': i
            })
        if l[i - 2] > h[i]:
            top = float(l[i - 2])
            bottom = float(h[i])
            mid = (top + bottom) / 2.0
            res.append({
                'type': 'bearish',
                'top': top,
                'bottom': bottom,
                'mid': mid,
                'size': abs(top - bottom),
                'from_idx': i - 2,
                'to_idx': i
            })
    logging.info('Detected %s FVG(s)', len(res))
    return res


def rank_fvgs(fvgs: List[Dict[str, Any]], liquidity_levels: List[float] = None, overlap_tolerance: float = 0.0005) -> List[Dict[str, Any]]:
    """Rank FVG zones by size and overlap with provided liquidity levels."""
    if not fvgs:
        return []
    liquidity_levels = liquidity_levels or []
    max_size = max(abs(float(f.get('size', 0.0) or 0.0)) for f in fvgs) or 1.0
    ranked: List[Dict[str, Any]] = []
    for f in fvgs:
        size = abs(float(f.get('size', 0.0) or 0.0))
        size_score = size / max_size
        mid = float(f.get('mid', 0.0) or 0.0)
        overlap = any(abs(mid - float(lvl)) <= float(overlap_tolerance) for lvl in liquidity_levels if lvl is not None)
        overlap_score = 1.0 if overlap else 0.0
        rank_score = (0.7 * size_score) + (0.3 * overlap_score)
        item = dict(f)
        item['overlap_liquidity'] = overlap
        item['rank_score'] = rank_score
        ranked.append(item)
    ranked.sort(key=lambda x: float(x.get('rank_score', 0.0)), reverse=True)
    for idx, item in enumerate(ranked, start=1):
        item['rank'] = idx
    return ranked
