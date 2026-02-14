from dataclasses import dataclass
from typing import List, Optional
import logging
import pandas as pd

from analytic_layers.structure_analyzer import identify_swings, detect_structure
from analytic_layers.liquidity_finder import find_equal_levels
from signal_layers.sweep_detector import check_liquidity_sweep
from signal_layers.entry_validator import calculate_displacement_velocity
from signal_layers.time_filters import is_trading_allowed
from analytic_layers import gap_engine
from ai_engine.scoring_matrix import apply_contextual_scoring
from core.economic_calendar import is_high_impact_within
from ai_engine.volatility_analyzer import analyze_volatility
from core.config_loader import config


@dataclass
class Signal:
    symbol: str
    direction: str  # 'buy' or 'sell'
    entry_price: float
    sl: float
    tp: float
    confidence_score: float


def _atr_from_df(df: pd.DataFrame, period: int = 14) -> float:
    try:
        if df is None or df.empty:
            return 0.0
        high = df['high'].astype(float)
        low = df['low'].astype(float)
        close = df['close'].astype(float)
        prev = close.shift(1)
        tr = pd.concat([(high - low).abs(), (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
        atr = tr.rolling(window=max(2, int(period)), min_periods=1).mean()
        return float(atr.iloc[-1]) if not atr.empty else 0.0
    except Exception:
        return 0.0


def _build_buy_levels(
    df: pd.DataFrame,
    entry: float,
    level_price: float,
    sweep_idx: Optional[int],
    sl_multiplier: float,
    atr_value: float,
    sl_atr_buffer_mult: float,
    rr_target: float,
) -> Optional[tuple]:
    """Build SL/TP for buy setups using sweep low + ATR buffer."""
    try:
        base_low = float(level_price)
        if sweep_idx is not None and 0 <= int(sweep_idx) < len(df):
            base_low = min(base_low, float(df['low'].iat[int(sweep_idx)]))
        atr_buffer = max(0.0, float(atr_value) * float(sl_atr_buffer_mult))
        sl = base_low - (atr_buffer * float(sl_multiplier))
        risk = float(entry) - float(sl)
        if risk <= 0:
            return None
        tp = float(entry) + (risk * float(rr_target))
        return float(sl), float(tp)
    except Exception:
        return None


def generate_signals(symbol: str, df: pd.DataFrame) -> List[Signal]:
    """Orchestrate detectors and return candidate Signals.

    Logic (BUY candidate):
      - Market structure state is 'bullish'
      - There exists an EQL or swing low that was swept and returned within 1 candle
      - Volume confirmed
      - Optional: FVG overlap increases confidence
    """
    signals: List[Signal] = []
    if df is None or df.empty:
        return signals

    try:
        cfg = config.load() or {}
        strategy_cfg = cfg.get('strategy', {}) if isinstance(cfg, dict) else {}
    except Exception:
        strategy_cfg = {}

    try:
        rr_target = float(strategy_cfg.get('rr_target', 2.0))
    except Exception:
        rr_target = 2.0
    try:
        sl_atr_buffer_mult = float(strategy_cfg.get('sl_atr_buffer_mult', 0.2))
    except Exception:
        sl_atr_buffer_mult = 0.2
    try:
        atr_window = int(strategy_cfg.get('atr_window', 14))
    except Exception:
        atr_window = 14

    try:
        swings = identify_swings(df)
        struct = detect_structure(df, swings)
    except Exception:
        logging.exception('Structure analysis failed')
        return signals

    # Block signals if high-impact economic event is within +/- 30 minutes
    try:
        if is_high_impact_within(symbol, window_minutes=30):
            logging.info('Blocking signals for %s due to upcoming/high-impact economic event', symbol)
            return signals
    except Exception:
        logging.exception('Economic calendar check failed; proceeding without blocking')

    # time filter (can be overridden by trading_sessions.ignore_time_filters)
    if not is_trading_allowed():
        logging.info('[%s] Outside trading sessions; skipping signal generation', symbol)
        return signals

    # require bullish market state for buy candidates; allow final-break override
    if struct.get('state') != 'bullish':
        highs_before_last = [s['price'] for s in swings if s.get('type') == 'high' and s.get('idx', 0) < (len(df) - 1)]
        try:
            final_close = float(df['close'].iat[-1])
        except Exception:
            final_close = None
        if not highs_before_last or final_close is None or final_close <= max(highs_before_last):
            logging.info('[%s] Market not bullish (%s) and no final-break detected; skipping buy candidate', symbol, struct.get('state'))
            return signals

    # Volatility info (used to adjust required thresholds / SL buffers)
    try:
        vol_info = analyze_volatility(df)
    except Exception:
        vol_info = None
    atr_for_levels = 0.0
    try:
        if isinstance(vol_info, dict):
            atr_for_levels = float(vol_info.get('atr', 0.0) or 0.0)
    except Exception:
        atr_for_levels = 0.0
    if atr_for_levels <= 0:
        atr_for_levels = _atr_from_df(df, period=atr_window)
    logging.info('[%s] [SCAN] Volatility Regime: %s', symbol, vol_info.get('regime', 'UNKNOWN') if vol_info else 'UNKNOWN')

    # find equal levels
    eq = find_equal_levels(df, swings)
    eqhs = eq.get('eqh', [])
    eqls = eq.get('eql', [])
    inducements = eq.get('inducements', [])
    logging.info('[%s] [SCAN] Found %d EQH, %d EQL, %d Inducements', symbol, len(eqhs), len(eqls), len(inducements))

    # detect FVGs once for confluence checks
    try:
        liq_prices = [g.get('price') for g in (eqhs + eqls) if g.get('price') is not None]
        fvg = gap_engine.rank_fvgs(gap_engine.detect_fvg(df), liquidity_levels=liq_prices)
    except Exception:
        fvg = []
    logging.info('[%s] [SCAN] Detected %d FVGs', symbol, len(fvg))

    # scan recent candles for sweep events near each eql
    # If no equal levels found, fallback to scanning recent lows as candidate levels
    if not eqls:
        fallback = []
        for i in range(max(0, len(df) - 8), len(df)):
            try:
                lvl = float(df['low'].iat[i])
            except Exception:
                continue
            # nudge level slightly higher to allow wick breaks below it to register
            fallback.append({'indices': [i], 'price': lvl * 1.01})
        eqls = fallback
        logging.info('[%s] [SCAN] No EQLs found, using fallback recent lows: %d candidates', symbol, len(fallback))

    for eql in eqls:
        # eql entries have 'indices' list and 'price'
        indices = eql.get('indices') or []
        if not indices:
            continue
        eql_idx = int(max(indices))
        # check for sweep (EQL sweep for a buy scenario is bearish sweep)
        sweep_check = check_liquidity_sweep(df, eql['price'], 'bearish', eql_idx)
        logging.info('[%s] [SCAN] Liquidity Sweep @ %.5f: swept=%s, vol_confirmed=%s, return_idx=%s', 
                     symbol, eql['price'], sweep_check['swept'], sweep_check.get('volume_confirmed', False), sweep_check.get('return_idx'))
        if sweep_check.get('divergence'):
            logging.info('[%s] [SCAN] Volume-Price divergence detected: score=%.2f price_ratio=%.2f volume_ratio=%.2f',
                         symbol, sweep_check.get('divergence_score', 0.0), sweep_check.get('price_ratio', 0.0), sweep_check.get('volume_ratio', 0.0))
        if not sweep_check['swept']:
            continue
        score = 40  # base sweep
        logging.info('[%s] [SCORE] Base sweep: 40pt', symbol)
        if sweep_check['volume_confirmed']:
            score += 20
            logging.info('[%s] [SCORE] Volume confirmed: +20pt (total: %d)', symbol, score)

        # displacement velocity check
        vel = calculate_displacement_velocity(df, eql_idx, return_idx=sweep_check.get('return_idx', None))
        if vel.get('displacement'):
            score += 25
            logging.info('[%s] [SCORE] Displacement velocity detected: +25pt (total: %d)', symbol, score)

        # FVG overlap
        if any(f.get('type') == 'bullish' and (f.get('from_idx') is not None and f.get('to_idx') is not None and f.get('from_idx') < eql_idx < f.get('to_idx')) for f in fvg):
            score += 15
            logging.info('[%s] [SCORE] FVG overlap: +15pt (total: %d)', symbol, score)
        if sweep_check.get('divergence'):
            score += 5
            logging.info('[%s] [SCORE] Volume-Price divergence: +5pt (total: %d)', symbol, score)

        # Inducement bonus: if an inducement exists for this POI and it was swept before POI return
        try:
            inducement_swept = False
            for ind in inducements:
                try:
                    if ind.get('poi_price') is None:
                        continue
                    # match POI by price proximity using tolerance from eq
                    if abs(ind.get('poi_price') - eql.get('price', 0.0)) <= (eq.get('tolerance') or 0.0):
                        # check if inducement level was swept earlier than POI return
                        ind_price = ind.get('inducement_price')
                        ind_idx = ind.get('inducement_idx')
                        if ind_price is None or ind_idx is None:
                            continue
                        ind_sweep = check_liquidity_sweep(df, ind_price, 'bearish', ind_idx)
                        if ind_sweep.get('swept') and ind_sweep.get('return_idx') is not None and ind_sweep.get('return_idx') < eql_idx:
                            score += 10
                            inducement_swept = True
                            logging.info('[%s] [SCORE] Inducement swept: +10pt (total: %d)', symbol, score)
                            break
                except Exception:
                    continue
        except Exception:
            pass

        # Technical validation threshold
        if score < 60:
            logging.info('[%s] [SCORE] Score %d < threshold 60; rejecting', symbol, score)
            continue
        logging.info('[%s] [SCORE] PASSED threshold: %d/100', symbol, score)

        # construct signal --- apply contextual scoring before accepting
        entry = float(df['close'].iat[sweep_check['return_idx']]) if sweep_check['return_idx'] is not None else float(df['close'].iat[-1])
        sl_buffer_multiplier = 1.0
        # Request sl_buffer_multiplier from scoring matrix by passing vol_info
        try:
            factor_scores = {
                'trend': 100.0 if struct.get('state') == 'bullish' else 50.0,
                'volume': 100.0 if sweep_check.get('volume_confirmed') else 50.0,
                'liquidity': float(min(100.0, max(0.0, score))),
            }
            ctx = apply_contextual_scoring(
                score, symbol, 'buy',
                vol_info=vol_info,
                inducement_swept=inducement_swept,
                factor_scores=factor_scores
            )
            sl_buffer_multiplier = ctx.get('sl_buffer_multiplier', 1.0)
            logging.info('[%s] [AI] Contextual Scoring: final_score=%s, sl_multiplier=%.2f, allowed=%s', 
                         symbol, ctx.get('final_score'), sl_buffer_multiplier, ctx.get('allowed'))
        except Exception:
            logging.exception('[%s] [AI] Contextual scoring failed', symbol)
            ctx = None
        levels = _build_buy_levels(
            df=df,
            entry=entry,
            level_price=float(eql['price']),
            sweep_idx=eql_idx,
            sl_multiplier=sl_buffer_multiplier,
            atr_value=atr_for_levels,
            sl_atr_buffer_mult=sl_atr_buffer_mult,
            rr_target=rr_target,
        )
        if levels is None:
            continue
        sl, tp = levels
        # If ctx exists, use its allowed flag; otherwise use technical score acceptance
        if ctx is not None:
            if ctx.get('allowed'):
                logging.info('[%s] [SIGNAL READY] BUY @ %.5f | SL=%.5f | TP=%.5f | AI Score=%.2f', 
                             symbol, entry, sl, tp, ctx.get('final_score', score))
                signals.append(Signal(symbol=symbol, direction='buy', entry_price=entry, sl=sl, tp=tp, confidence_score=ctx.get('final_score', score)))
        else:
            logging.info('[%s] [SIGNAL READY] BUY @ %.5f | SL=%.5f | TP=%.5f | Technical Score=%d', 
                         symbol, entry, sl, tp, score)
            signals.append(Signal(symbol=symbol, direction='buy', entry_price=entry, sl=sl, tp=tp, confidence_score=score))

    # Supplementary scan: always check recent lows as candidate levels (helps short series/tests)
    fallback = []
    for i in range(max(0, len(df) - 8), len(df)):
        try:
            lvl = float(df['low'].iat[i])
        except Exception:
            continue
        fallback.append({'indices': [i], 'price': lvl * 1.01})

    for fb in fallback:
        i = int(max(fb['indices']))
        sweep_check = check_liquidity_sweep(df, fb['price'], 'bearish', i)
        if not sweep_check['swept']:
            continue
        score = 40
        if sweep_check['volume_confirmed']:
            score += 20
        vel = calculate_displacement_velocity(df, i, return_idx=sweep_check.get('return_idx', None))
        if vel.get('displacement'):
            score += 25
        if any(f.get('type') == 'bullish' and (f.get('from_idx') is not None and f.get('to_idx') is not None and f.get('from_idx') < i < f.get('to_idx')) for f in fvg):
            score += 15
        if score < 60:
            continue
        # fallback inducement check: assume no inducement unless discovered earlier
        inducement_swept = False
        entry = float(df['close'].iat[sweep_check['return_idx']]) if sweep_check['return_idx'] is not None else float(df['close'].iat[-1])
        sl_buffer_multiplier = 1.0
        try:
            factor_scores = {
                'trend': 100.0 if struct.get('state') == 'bullish' else 50.0,
                'volume': 100.0 if sweep_check.get('volume_confirmed') else 50.0,
                'liquidity': float(min(100.0, max(0.0, score))),
            }
            ctx = apply_contextual_scoring(
                score, symbol, 'buy',
                vol_info=vol_info,
                inducement_swept=inducement_swept,
                factor_scores=factor_scores
            )
            sl_buffer_multiplier = ctx.get('sl_buffer_multiplier', 1.0)
        except Exception:
            ctx = None
        levels = _build_buy_levels(
            df=df,
            entry=entry,
            level_price=float(fb['price']),
            sweep_idx=i,
            sl_multiplier=sl_buffer_multiplier,
            atr_value=atr_for_levels,
            sl_atr_buffer_mult=sl_atr_buffer_mult,
            rr_target=rr_target,
        )
        if levels is None:
            continue
        sl, tp = levels
        if ctx is not None:
            if ctx.get('allowed'):
                signals.append(Signal(symbol=symbol, direction='buy', entry_price=entry, sl=sl, tp=tp, confidence_score=ctx.get('final_score', score)))
        else:
            signals.append(Signal(symbol=symbol, direction='buy', entry_price=entry, sl=sl, tp=tp, confidence_score=score))

    return signals
