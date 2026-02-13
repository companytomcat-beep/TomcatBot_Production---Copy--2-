from typing import List, Dict, Any
import logging
import pandas as pd
from analytic_layers.structure_analyzer import identify_swings
from core.state_manager import get_state_manager

logger = logging.getLogger(__name__)


def _last_price(df: pd.DataFrame) -> float:
    try:
        return float(df['close'].iat[-1])
    except Exception:
        try:
            return float(df['close'].iloc[-1])
        except Exception:
            raise


def _compute_atr(df: pd.DataFrame, period: int = 14) -> float:
    """Compute a simple ATR (rolling mean of true range)."""
    try:
        if df is None or df.empty:
            return 0.0
        high = df['high'].astype(float)
        low = df['low'].astype(float)
        close = df['close'].astype(float)
        prev = close.shift(1)
        tr1 = (high - low).abs()
        tr2 = (high - prev).abs()
        tr3 = (low - prev).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(window=period, min_periods=1).mean()
        return float(atr.iloc[-1]) if not atr.empty else 0.0
    except Exception:
        return 0.0


def manage_open_positions(positions: List[Dict[str, Any]], current_df: pd.DataFrame, trail_atr_multiplier: float = 0.2, atr_window: int = 14, engine: Any = None, partial_tp_pct: float = 0.5, partial_rr: float = 2.0) -> List[Dict[str, Any]]:
    """Manage open positions: apply break-even and structure-based trailing stop with ATR buffer.

    - `trail_atr_multiplier`: buffer applied to swing price (0.2 -> 20% of ATR)
    - `atr_window`: ATR period to compute

    Returns updated positions list.
    """
    if positions is None:
        return []
    if current_df is None or current_df.empty:
        logger.debug('No market data provided to manage_open_positions')
        return positions

    last_price = _last_price(current_df)
    swings = identify_swings(current_df)
    atr = _compute_atr(current_df, period=atr_window) or 0.0
    buffer = float(atr) * float(trail_atr_multiplier)

    # find most recent confirmed swing low/high
    recent_lows = [s for s in swings if s.get('type') == 'low' and s.get('idx') < len(current_df)]
    recent_highs = [s for s in swings if s.get('type') == 'high' and s.get('idx') < len(current_df)]
    recent_low = max(recent_lows, key=lambda x: x['idx']) if recent_lows else None
    recent_high = max(recent_highs, key=lambda x: x['idx']) if recent_highs else None

    updated = []
    for pos in positions:
        try:
            p = dict(pos)
            typ = str(p.get('type', '')).lower()
            entry = float(p.get('entry'))
            sl = float(p.get('sl')) if p.get('sl') is not None else None
            tp = float(p.get('tp')) if p.get('tp') is not None else None
            # optional volume for partial close; prefer explicit field
            vol = float(p.get('volume')) if p.get('volume') is not None else None

            # compute current RR for buy and sell
            if typ == 'buy':
                if sl is None or entry <= sl:
                    rr = None
                else:
                    rr = (last_price - entry) / (entry - sl) if (entry - sl) != 0 else None
                # Break-even: if rr >= 1, move sl to entry (but only if sl < entry)
                if rr is not None and rr >= 1.0:
                    if sl < entry:
                        logger.info('Moving SL to break-even for position %s (entry=%s -> sl=%s)', p.get('position_ticket'), entry, entry)
                        p['sl'] = entry

                # Trailing: move SL behind recent swing low with ATR buffer
                if recent_low is not None:
                    swing_price = float(recent_low.get('price'))
                    desired_sl = swing_price - buffer
                    # Only move SL up (for buy) and never above entry
                    if sl is None or (desired_sl > sl and desired_sl < entry):
                        logger.info('Trailing SL for position %s to swing low %s (buffer=%.6f)', p.get('position_ticket'), desired_sl, buffer)
                        p['sl'] = desired_sl

                # Partial TP: if RR >= partial_rr, close a portion if not already taken
                try:
                    if rr is not None and rr >= float(partial_rr) and not p.get('partial_taken'):
                        partial_closed = (engine is None)
                        # attempt to close partial volume (50% by default)
                        if engine is not None and p.get('position_ticket') is not None:
                            ticket = p.get('position_ticket')
                            close_vol = None
                            if vol is not None:
                                close_vol = max(0.0, vol * float(partial_tp_pct))
                            # engine.close_position should attempt to close provided volume; if not available, fallback to marking
                            try:
                                if close_vol and close_vol > 0:
                                    close_res = engine.close_position(ticket, p.get('symbol'), volume=close_vol, position_type='BUY')
                                    logger.info('Partial close executed for %s ticket %s vol=%s result=%s', p.get('symbol'), ticket, close_vol, close_res)
                                else:
                                    # best-effort: close by ticket without volume if API supports
                                    close_res = engine.close_position(ticket, p.get('symbol'))
                                    logger.info('Partial close (best-effort) executed for %s ticket %s result=%s', p.get('symbol'), ticket, close_res)
                                if isinstance(close_res, dict):
                                    partial_closed = bool(close_res.get('success'))
                                else:
                                    partial_closed = bool(close_res)
                            except Exception:
                                logger.exception('Partial close failed for %s ticket %s', p.get('symbol'), ticket)
                        # mark partial as taken only when a close actually succeeded (or no live engine exists)
                        if partial_closed:
                            p['partial_taken'] = True
                            try:
                                ticket = p.get('position_ticket')
                                if ticket:
                                    get_state_manager().update_trade(str(ticket), partial_taken=1)
                                    try:
                                        logger.info('[%s] STATE_PERSIST_PARTIAL: ticket=%s symbol=%s', __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(), str(ticket), p.get('symbol'))
                                    except Exception:
                                        logger.info('STATE_PERSIST_PARTIAL: ticket=%s', str(ticket))
                            except Exception:
                                logger.exception('Failed to persist partial_taken for %s', p.get('position_ticket'))
                except Exception:
                    logger.exception('Partial TP logic failed for position %s', p.get('position_ticket'))

            elif typ == 'sell':
                if sl is None or entry >= sl:
                    rr = None
                else:
                    rr = (entry - last_price) / (sl - entry) if (sl - entry) != 0 else None
                # Break-even for sell: if rr >=1, move SL to entry (but only if sl > entry)
                if rr is not None and rr >= 1.0:
                    if sl > entry:
                        logger.info('Moving SL to break-even for position %s (entry=%s -> sl=%s)', p.get('position_ticket'), entry, entry)
                        p['sl'] = entry

                # Trailing for sell: move SL behind recent swing high with ATR buffer
                if recent_high is not None:
                    swing_price = float(recent_high.get('price'))
                    desired_sl = swing_price + buffer
                    # Only move SL down (for sell) and never below entry
                    if sl is None or (desired_sl < sl and desired_sl > entry):
                        logger.info('Trailing SL for position %s to swing high %s (buffer=%.6f)', p.get('position_ticket'), desired_sl, buffer)
                        p['sl'] = desired_sl

                # Partial TP for sell
                try:
                    if rr is not None and rr >= float(partial_rr) and not p.get('partial_taken'):
                        partial_closed = (engine is None)
                        if engine is not None and p.get('position_ticket') is not None:
                            ticket = p.get('position_ticket')
                            close_vol = None
                            if vol is not None:
                                close_vol = max(0.0, vol * float(partial_tp_pct))
                            try:
                                if close_vol and close_vol > 0:
                                    close_res = engine.close_position(ticket, p.get('symbol'), volume=close_vol, position_type='SELL')
                                    logger.info('Partial close executed for %s ticket %s vol=%s result=%s', p.get('symbol'), ticket, close_vol, close_res)
                                else:
                                    close_res = engine.close_position(ticket, p.get('symbol'))
                                    logger.info('Partial close (best-effort) executed for %s ticket %s result=%s', p.get('symbol'), ticket, close_res)
                                if isinstance(close_res, dict):
                                    partial_closed = bool(close_res.get('success'))
                                else:
                                    partial_closed = bool(close_res)
                            except Exception:
                                logger.exception('Partial close failed for %s ticket %s', p.get('symbol'), ticket)
                        if partial_closed:
                            p['partial_taken'] = True
                            try:
                                ticket = p.get('position_ticket')
                                if ticket:
                                    get_state_manager().update_trade(str(ticket), partial_taken=1)
                                    try:
                                        logger.info('[%s] STATE_PERSIST_PARTIAL: ticket=%s symbol=%s', __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(), str(ticket), p.get('symbol'))
                                    except Exception:
                                        logger.info('STATE_PERSIST_PARTIAL: ticket=%s', str(ticket))
                            except Exception:
                                logger.exception('Failed to persist partial_taken for %s', p.get('position_ticket'))
                except Exception:
                    logger.exception('Partial TP logic failed for position %s', p.get('position_ticket'))

            else:
                logger.debug('Unknown position type %s for pos %s', typ, p.get('position_ticket'))

            updated.append(p)
        except Exception:
            logger.exception('Failed to manage position %s', pos)
            updated.append(pos)

    return updated
