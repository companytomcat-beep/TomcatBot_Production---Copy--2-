from typing import List, Dict, Any, Optional
import logging
import math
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


def _bar_key_token(df: pd.DataFrame) -> Optional[str]:
    try:
        if df is None or df.empty:
            return None
        if "time" in df.columns:
            t = df["time"].iat[-1]
            if hasattr(t, "isoformat"):
                return str(t.isoformat())
            return str(t)
        idx_val = df.index[-1]
        if hasattr(idx_val, "isoformat"):
            return str(idx_val.isoformat())
        return str(idx_val)
    except Exception:
        return None


def _resolve_initial_risk(pos: Dict[str, Any], side: str, entry: float, sl: Optional[float]) -> Optional[float]:
    try:
        existing = pos.get("_tm_initial_risk")
        if existing is not None and float(existing) > 0:
            return float(existing)
    except Exception:
        pass
    try:
        initial_sl = pos.get("initial_sl")
        if initial_sl is not None:
            initial_sl_f = float(initial_sl)
            if side == "buy" and entry > initial_sl_f:
                return float(entry - initial_sl_f)
            if side == "sell" and initial_sl_f > entry:
                return float(initial_sl_f - entry)
    except Exception:
        pass
    try:
        if sl is not None:
            sl_f = float(sl)
            if side == "buy" and entry > sl_f:
                return float(entry - sl_f)
            if side == "sell" and sl_f > entry:
                return float(sl_f - entry)
    except Exception:
        pass
    return None


def manage_open_positions(
    positions: List[Dict[str, Any]],
    current_df: pd.DataFrame,
    trail_atr_multiplier: float = 0.2,
    atr_window: int = 14,
    engine: Any = None,
    partial_tp_pct: float = 0.5,
    partial_rr: float = 2.0,
    be_enabled: bool = True,
    be_trigger_rr: float = 1.0,
    be_offset_ticks: int = 0,
    trailing_enabled: bool = True,
    trailing_start_rr: float = 0.0,
    trailing_step_rr: float = 0.0,
    tick_size: Optional[float] = None,
) -> List[Dict[str, Any]]:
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
    try:
        last_high = float(current_df['high'].iat[-1])
    except Exception:
        last_high = last_price
    try:
        last_low = float(current_df['low'].iat[-1])
    except Exception:
        last_low = last_price
    swings = identify_swings(current_df)
    atr = _compute_atr(current_df, period=atr_window) or 0.0
    buffer = float(atr) * float(trail_atr_multiplier)

    # find most recent confirmed swing low/high
    recent_lows = [s for s in swings if s.get('type') == 'low' and s.get('idx') < len(current_df)]
    recent_highs = [s for s in swings if s.get('type') == 'high' and s.get('idx') < len(current_df)]
    recent_low = max(recent_lows, key=lambda x: x['idx']) if recent_lows else None
    recent_high = max(recent_highs, key=lambda x: x['idx']) if recent_highs else None
    bar_token = _bar_key_token(current_df)
    tick = None
    try:
        if tick_size is not None and float(tick_size) > 0:
            tick = float(tick_size)
    except Exception:
        tick = None
    offset = float(tick * int(be_offset_ticks)) if tick is not None else 0.0
    legacy_trailing_mode = (
        float(be_trigger_rr) >= 1.0
        and int(be_offset_ticks) == 0
        and float(trailing_start_rr) <= 0.0
        and float(trailing_step_rr) <= 0.0
    )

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
            initial_risk = _resolve_initial_risk(p, typ, entry, sl)
            if initial_risk is not None and initial_risk > 0:
                p["_tm_initial_risk"] = float(initial_risk)
            last_sl_update_bar = p.get("_tm_last_sl_update_bar")
            can_update_sl = not (bar_token is not None and str(last_sl_update_bar) == str(bar_token))
            sl_updated_this_bar = False

            # compute current RR for buy and sell
            if typ == 'buy':
                if legacy_trailing_mode:
                    if sl is None or entry <= sl:
                        rr = None
                        rr_trigger = None
                    else:
                        denom = (entry - sl)
                        rr = (last_price - entry) / denom if denom != 0 else None
                        rr_trigger = (last_high - entry) / denom if denom != 0 else rr
                else:
                    if initial_risk is None or initial_risk <= 0:
                        rr = None
                        rr_trigger = None
                    else:
                        rr = (last_price - entry) / initial_risk
                        rr_trigger = (last_high - entry) / initial_risk
                # Break-even: move SL to entry + offset only after configured RR trigger.
                if (
                    can_update_sl
                    and bool(be_enabled)
                    and rr_trigger is not None
                    and rr_trigger >= float(be_trigger_rr)
                ):
                    be_sl = float(entry + offset)
                    if be_sl > last_price:
                        if last_price > entry:
                            be_sl = max(float(entry), float(last_price - (tick or 0.0)))
                        else:
                            be_sl = None
                    if be_sl is not None and (sl is None or be_sl > float(sl)):
                        logger.info(
                            'Moving SL to break-even+offset for position %s (entry=%s -> sl=%s, rr=%.3f trigger=%.3f)',
                            p.get('position_ticket'),
                            entry,
                            be_sl,
                            rr,
                            rr_trigger,
                        )
                        p['sl'] = be_sl
                        sl = be_sl
                        sl_updated_this_bar = True
                        p["_tm_last_sl_update_reason"] = "BE"
                        if bar_token is not None:
                            p["_tm_last_sl_update_bar"] = bar_token

                # Trailing: move SL behind recent swing low with ATR buffer after RR threshold.
                if (
                    can_update_sl
                    and (not sl_updated_this_bar)
                    and bool(trailing_enabled)
                    and rr is not None
                    and rr_trigger is not None
                    and rr_trigger >= float(trailing_start_rr)
                    and ((legacy_trailing_mode and recent_low is not None) or (not legacy_trailing_mode))
                ):
                    desired_sl = None
                    step_lock_sl = None
                    if recent_low is not None:
                        swing_price = float(recent_low.get('price'))
                        desired_sl = swing_price - buffer
                    if not legacy_trailing_mode:
                        rr_cap = rr - max(0.0, float(trailing_step_rr))
                        if rr_cap < 0:
                            rr_cap = 0.0
                        max_lock_sl = float(entry + (rr_cap * initial_risk)) if initial_risk else float(entry)
                        step_lock_sl = max_lock_sl
                        if desired_sl is not None:
                            desired_sl = min(desired_sl, max_lock_sl)
                        else:
                            desired_sl = max_lock_sl
                        step = max(0.0, float(trailing_step_rr))
                        if step > 0:
                            last_step = int(p.get("_tm_last_trailing_step", -1) or -1)
                            this_step = int(math.floor((rr_trigger - float(trailing_start_rr)) / step))
                            if this_step <= last_step:
                                desired_sl = None
                            else:
                                p["_tm_candidate_trailing_step"] = this_step
                    # Buy SL must only move forward.
                    if desired_sl is not None:
                        if sl is None or desired_sl > float(sl):
                            if legacy_trailing_mode and desired_sl >= entry:
                                desired_sl = None
                        else:
                            if (not legacy_trailing_mode) and step_lock_sl is not None and (sl is None or step_lock_sl > float(sl)):
                                desired_sl = step_lock_sl
                            else:
                                desired_sl = None
                    if desired_sl is not None:
                        logger.info(
                            'Trailing SL for position %s to %s (buffer=%.6f, rr=%.3f)',
                            p.get('position_ticket'),
                            desired_sl,
                            buffer,
                            rr,
                        )
                        p['sl'] = float(desired_sl)
                        sl = float(desired_sl)
                        sl_updated_this_bar = True
                        p["_tm_last_sl_update_reason"] = "TRAILING"
                        if bar_token is not None:
                            p["_tm_last_sl_update_bar"] = bar_token
                        if "_tm_candidate_trailing_step" in p:
                            p["_tm_last_trailing_step"] = int(p.pop("_tm_candidate_trailing_step"))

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
                if legacy_trailing_mode:
                    if sl is None or entry >= sl:
                        rr = None
                        rr_trigger = None
                    else:
                        denom = (sl - entry)
                        rr = (entry - last_price) / denom if denom != 0 else None
                        rr_trigger = (entry - last_low) / denom if denom != 0 else rr
                else:
                    if initial_risk is None or initial_risk <= 0:
                        rr = None
                        rr_trigger = None
                    else:
                        rr = (entry - last_price) / initial_risk
                        rr_trigger = (entry - last_low) / initial_risk
                # Break-even for sell: move SL to entry - offset only after configured RR trigger.
                if (
                    can_update_sl
                    and bool(be_enabled)
                    and rr_trigger is not None
                    and rr_trigger >= float(be_trigger_rr)
                ):
                    be_sl = float(entry - offset)
                    if be_sl < last_price:
                        if last_price < entry:
                            be_sl = min(float(entry), float(last_price + (tick or 0.0)))
                        else:
                            be_sl = None
                    if be_sl is not None and (sl is None or be_sl < float(sl)):
                        logger.info(
                            'Moving SL to break-even+offset for position %s (entry=%s -> sl=%s, rr=%.3f trigger=%.3f)',
                            p.get('position_ticket'),
                            entry,
                            be_sl,
                            rr,
                            rr_trigger,
                        )
                        p['sl'] = be_sl
                        sl = be_sl
                        sl_updated_this_bar = True
                        p["_tm_last_sl_update_reason"] = "BE"
                        if bar_token is not None:
                            p["_tm_last_sl_update_bar"] = bar_token

                # Trailing for sell: move SL behind recent swing high with ATR buffer after RR threshold.
                if (
                    can_update_sl
                    and (not sl_updated_this_bar)
                    and bool(trailing_enabled)
                    and rr is not None
                    and rr_trigger is not None
                    and rr_trigger >= float(trailing_start_rr)
                    and ((legacy_trailing_mode and recent_high is not None) or (not legacy_trailing_mode))
                ):
                    desired_sl = None
                    step_lock_sl = None
                    if recent_high is not None:
                        swing_price = float(recent_high.get('price'))
                        desired_sl = swing_price + buffer
                    if not legacy_trailing_mode:
                        rr_cap = rr - max(0.0, float(trailing_step_rr))
                        if rr_cap < 0:
                            rr_cap = 0.0
                        min_lock_sl = float(entry - (rr_cap * initial_risk)) if initial_risk else float(entry)
                        step_lock_sl = min_lock_sl
                        if desired_sl is not None:
                            desired_sl = max(desired_sl, min_lock_sl)
                        else:
                            desired_sl = min_lock_sl
                        step = max(0.0, float(trailing_step_rr))
                        if step > 0:
                            last_step = int(p.get("_tm_last_trailing_step", -1) or -1)
                            this_step = int(math.floor((rr_trigger - float(trailing_start_rr)) / step))
                            if this_step <= last_step:
                                desired_sl = None
                            else:
                                p["_tm_candidate_trailing_step"] = this_step
                    # Sell SL must only move forward (down in price).
                    if desired_sl is not None:
                        if sl is None or desired_sl < float(sl):
                            if legacy_trailing_mode and desired_sl <= entry:
                                desired_sl = None
                        else:
                            if (not legacy_trailing_mode) and step_lock_sl is not None and (sl is None or step_lock_sl < float(sl)):
                                desired_sl = step_lock_sl
                            else:
                                desired_sl = None
                    if desired_sl is not None:
                        logger.info(
                            'Trailing SL for position %s to %s (buffer=%.6f, rr=%.3f)',
                            p.get('position_ticket'),
                            desired_sl,
                            buffer,
                            rr,
                        )
                        p['sl'] = float(desired_sl)
                        sl = float(desired_sl)
                        sl_updated_this_bar = True
                        p["_tm_last_sl_update_reason"] = "TRAILING"
                        if bar_token is not None:
                            p["_tm_last_sl_update_bar"] = bar_token
                        if "_tm_candidate_trailing_step" in p:
                            p["_tm_last_trailing_step"] = int(p.pop("_tm_candidate_trailing_step"))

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
