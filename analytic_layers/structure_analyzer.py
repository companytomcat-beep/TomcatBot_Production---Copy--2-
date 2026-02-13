from typing import List, Dict, Any, Optional
import pandas as pd
from core.config_loader import config


def _estimate_dynamic_window(df: Optional[pd.DataFrame], atr_window: int, min_window: int, max_window: int, fallback: int) -> int:
    """Estimate swing window from ATR-to-price ratio."""
    try:
        if df is None or df.empty:
            return int(fallback)
        high = df['high'].astype(float)
        low = df['low'].astype(float)
        close = df['close'].astype(float)
        prev = close.shift(1)
        tr = pd.concat([(high - low).abs(), (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
        atr = tr.rolling(window=max(2, int(atr_window)), min_periods=1).mean()
        atr_last = float(atr.iloc[-1]) if not atr.empty else 0.0
        close_last = abs(float(close.iloc[-1])) if len(close) > 0 else 0.0
        if atr_last <= 0 or close_last <= 0:
            return int(fallback)
        # Map ATR% to window size: low vol -> smaller window, high vol -> larger.
        atr_pct = atr_last / close_last
        dynamic = int(round(min_window + (atr_pct * 1000.0)))
        return int(max(min_window, min(max_window, dynamic)))
    except Exception:
        return int(fallback)


def _get_swing_window(window: Optional[int], df: Optional[pd.DataFrame] = None) -> int:
    if window is not None:
        return int(window)
    try:
        cfg = config.load()
        strategy_cfg = cfg.get('strategy', {}) if isinstance(cfg, dict) else {}
        fixed_window = int(strategy_cfg.get('swing_window', 5))
        dynamic_enabled = bool(strategy_cfg.get('dynamic_swing_window', False))
        if not dynamic_enabled:
            return fixed_window
        atr_window = int(strategy_cfg.get('atr_window', 14))
        min_window = int(strategy_cfg.get('dynamic_swing_min', 2))
        max_window = int(strategy_cfg.get('dynamic_swing_max', 12))
        return _estimate_dynamic_window(df, atr_window=atr_window, min_window=min_window, max_window=max_window, fallback=fixed_window)
    except Exception:
        return 5


def identify_swings(df: pd.DataFrame, window: Optional[int] = None) -> List[Dict[str, Any]]:
    """Identify local swing highs and lows.

    Returns list of swings sorted by index: {'type': 'high'|'low', 'idx': int, 'price': float}
    Uses a symmetric window: a point is a swing high if its `high` is the max
    within [i-window, i+window], and swing low if `low` is the min.
    """
    w = _get_swing_window(window, df=df)
    swings: List[Dict[str, Any]] = []
    if df is None or df.empty:
        return swings
    highs = df['high'].astype(float).values
    lows = df['low'].astype(float).values
    n = len(df)
    for i in range(n):
        start = max(0, i - w)
        end = min(n, i + w + 1)
        segment_high = highs[start:end]
        segment_low = lows[start:end]
        val_h = float(highs[i])
        val_l = float(lows[i])
        if val_h == max(segment_high) and list(segment_high).count(val_h) == 1:
            swings.append({'type': 'high', 'idx': int(i), 'price': val_h})
        if val_l == min(segment_low) and list(segment_low).count(val_l) == 1:
            swings.append({'type': 'low', 'idx': int(i), 'price': val_l})
    # sort by index
    swings.sort(key=lambda s: s['idx'])
    return swings


def detect_structure(df: pd.DataFrame, swings: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Detect Break of Structure (BOS) and maintain market character state.

    Strict rule: Only a candle whose BODY closes beyond the previous swing level
    confirms BOS/CHoCH. Wick-only breaks (high/low wick exceeding levels) are
    ignored.

    Returns dict with keys: 'state' ('bullish'|'bearish'|'neutral'), 'events' list.
    Each event: {'index': int, 'type': 'BOS', 'direction': 'bullish'|'bearish', 'price': float}
    """
    if df is None or df.empty:
        return {'state': 'neutral', 'events': []}
    # map swings by index for quick lookup
    swing_map: Dict[int, Dict[str, Any]] = {s['idx']: s for s in swings}
    last_high: Optional[float] = None
    last_low: Optional[float] = None
    state = 'neutral'
    events: List[Dict[str, Any]] = []

    # iterate candles chronologically
    for i in range(len(df)):
        try:
            close = float(df['close'].iat[i])
        except Exception:
            # update swings even if close is invalid
            if i in swing_map:
                s = swing_map[i]
                if s['type'] == 'high':
                    last_high = float(s['price'])
                else:
                    last_low = float(s['price'])
            continue

        # FIRST: check for breaks (using prior confirmed swing levels only)
        if last_high is not None and close > last_high:
            # determine whether this is a CHoCH (trend-change) or a BOS (continuation break)
            if state in ('bullish', None, 'neutral'):
                ev_type = 'BOS' if state in ('neutral', None) or state == 'bullish' else 'CHOCH'
            else:
                # previous state was bearish -> this is a CHoCH
                ev_type = 'CHOCH' if state == 'bearish' else 'BOS'
            if ev_type == 'CHOCH' or (ev_type == 'BOS' and state != 'bullish'):
                # update state accordingly
                state = 'bullish'
            events.append({'index': int(i), 'type': ev_type, 'direction': 'bullish', 'price': close})
            last_low = None

        if last_low is not None and close < last_low:
            if state in ('bearish', None, 'neutral'):
                ev_type = 'BOS' if state in ('neutral', None) or state == 'bearish' else 'CHOCH'
            else:
                ev_type = 'CHOCH' if state == 'bullish' else 'BOS'
            if ev_type == 'CHOCH' or (ev_type == 'BOS' and state != 'bearish'):
                state = 'bearish'
            events.append({'index': int(i), 'type': ev_type, 'direction': 'bearish', 'price': close})
            last_high = None

        # THEN update swing reference levels when a swing occurs at this index
        if i in swing_map:
            s = swing_map[i]
            if s['type'] == 'high':
                last_high = float(s['price'])
            else:
                last_low = float(s['price'])

    return {'state': state, 'events': events}
