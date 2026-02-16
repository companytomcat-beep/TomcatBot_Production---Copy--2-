from dataclasses import dataclass
from typing import List, Optional
import logging
import pandas as pd

from analytic_layers.structure_analyzer import identify_swings, detect_structure
from analytic_layers.liquidity_finder import find_equal_levels
from signal_layers.sweep_detector import check_liquidity_sweep, collect_sweep_candidates
from signal_layers.entry_validator import calculate_displacement_velocity
from signal_layers.time_filters import is_trading_allowed
from analytic_layers import gap_engine
from ai_engine.scoring_matrix import apply_contextual_scoring
from core.economic_calendar import evaluate_news_filter, is_high_impact_within  # is_high_impact_within kept for test/backward monkeypatch compatibility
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
    setup_type: str = "GENERIC"
    setup_level: Optional[float] = None


# Per-call diagnostics snapshot for backtest/reporting aggregation.
LAST_SWEEP_DIAGNOSTICS = {}
LAST_NEWS_FILTER_STATUS = {}
LAST_DXY_CONTEXT_DIAGNOSTICS = {}
LAST_LIQUIDITY_FALLBACK_DIAGNOSTICS = {}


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


def _build_sell_levels(
    df: pd.DataFrame,
    entry: float,
    level_price: float,
    sweep_idx: Optional[int],
    sl_multiplier: float,
    atr_value: float,
    sl_atr_buffer_mult: float,
    rr_target: float,
) -> Optional[tuple]:
    """Build SL/TP for sell setups using sweep high + ATR buffer."""
    try:
        base_high = float(level_price)
        if sweep_idx is not None and 0 <= int(sweep_idx) < len(df):
            base_high = max(base_high, float(df['high'].iat[int(sweep_idx)]))
        atr_buffer = max(0.0, float(atr_value) * float(sl_atr_buffer_mult))
        sl = base_high + (atr_buffer * float(sl_multiplier))
        risk = float(sl) - float(entry)
        if risk <= 0:
            return None
        tp = float(entry) - (risk * float(rr_target))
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
    global LAST_NEWS_FILTER_STATUS
    LAST_NEWS_FILTER_STATUS = {
        'symbol': symbol,
        'blocked': False,
        'unavailable': False,
        'reason': 'NOT_EVALUATED',
        'fail_mode': 'ALLOW',
        'enabled': True,
        'window_minutes': 30,
        'cache_hit': False,
        'cache_miss': False,
        'fetch_failure': False,
        'cache_age_seconds': None,
        'cache_ttl_seconds': None,
    }
    global LAST_DXY_CONTEXT_DIAGNOSTICS
    LAST_DXY_CONTEXT_DIAGNOSTICS = {
        'symbol': symbol,
        'dxy_unavailable_count': 0,
        'dxy_applied_count': {},
    }
    global LAST_LIQUIDITY_FALLBACK_DIAGNOSTICS
    LAST_LIQUIDITY_FALLBACK_DIAGNOSTICS = {
        'symbol': symbol,
        'liquidity_fallback_used_count': 0,
        'liquidity_fallback_blocked_count': 0,
        'liquidity_fallback_reasons': {},
    }
    if df is None or df.empty:
        return signals

    try:
        cfg = config.load() or {}
        strategy_cfg = cfg.get('strategy', {}) if isinstance(cfg, dict) else {}
    except Exception:
        strategy_cfg = {}

    # SELL gate is explicit and independent from mtf_enabled.
    sell_enabled = bool(strategy_cfg.get('sell_signals_enabled', False))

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
        sweep_anchor_lookback = max(20, int(strategy_cfg.get('sweep_anchor_lookback_bars', 60)))
    except Exception:
        sweep_anchor_lookback = 60
    try:
        sweep_max_candidates = max(1, int(strategy_cfg.get('sweep_max_candidates', 8)))
    except Exception:
        sweep_max_candidates = 8
    try:
        sweep_signal_max_age = max(1, int(strategy_cfg.get('sweep_signal_max_age_bars', 3)))
    except Exception:
        sweep_signal_max_age = 3
    try:
        liquidity_fallback_mode = str(strategy_cfg.get('liquidity_fallback_mode', 'LEGACY')).strip().upper()
    except Exception:
        liquidity_fallback_mode = 'LEGACY'
    if liquidity_fallback_mode not in ('LEGACY', 'OFF', 'CONSERVATIVE'):
        liquidity_fallback_mode = 'LEGACY'
    try:
        score_threshold = int(strategy_cfg.get('score_threshold', 60))
    except Exception:
        score_threshold = 60
    score_threshold = max(0, min(100, score_threshold))
    try:
        news_filter_enabled = bool(strategy_cfg.get('news_filter_enabled', True))
    except Exception:
        news_filter_enabled = True
    try:
        news_filter_fail_mode = str(strategy_cfg.get('news_filter_fail_mode', 'ALLOW')).strip().upper()
    except Exception:
        news_filter_fail_mode = 'ALLOW'
    if news_filter_fail_mode not in ('ALLOW', 'BLOCK'):
        news_filter_fail_mode = 'ALLOW'
    try:
        news_window_minutes = max(1, int(strategy_cfg.get('news_filter_window_minutes', 30)))
    except Exception:
        news_window_minutes = 30

    sweep_diag = {
        'buy': {'counters': {}, 'rejected_reasons': {}},
        'sell': {'counters': {}, 'rejected_reasons': {}},
    }
    dxy_diag = {
        'symbol': symbol,
        'dxy_unavailable_count': 0,
        'dxy_applied_count': {},
    }
    fallback_diag = {
        'symbol': symbol,
        'liquidity_fallback_used_count': 0,
        'liquidity_fallback_blocked_count': 0,
        'liquidity_fallback_reasons': {},
        'mode': liquidity_fallback_mode,
    }

    def _bump_side_reason(side: str, code: str) -> None:
        side_diag = sweep_diag.get(side, {})
        reasons = side_diag.get('rejected_reasons', {})
        reasons[str(code)] = int(reasons.get(str(code), 0)) + 1
        side_diag['rejected_reasons'] = reasons
        sweep_diag[side] = side_diag

    def _capture_dxy_context(ctx_obj: Optional[dict]) -> None:
        if not isinstance(ctx_obj, dict):
            return
        dxy_ctx = ctx_obj.get('dxy_context')
        if not isinstance(dxy_ctx, dict):
            return
        if bool(dxy_ctx.get('unavailable', False)):
            dxy_diag['dxy_unavailable_count'] = int(dxy_diag.get('dxy_unavailable_count', 0)) + 1
        if bool(dxy_ctx.get('applied', False)):
            sym_key = str(dxy_ctx.get('symbol') or symbol).upper()
            hist = dxy_diag.get('dxy_applied_count', {})
            hist[sym_key] = int(hist.get(sym_key, 0)) + 1
            dxy_diag['dxy_applied_count'] = hist

    def _bump_fallback_reason(code: str, *, blocked: bool) -> None:
        reasons = fallback_diag.get('liquidity_fallback_reasons', {})
        reasons[str(code)] = int(reasons.get(str(code), 0)) + 1
        fallback_diag['liquidity_fallback_reasons'] = reasons
        if blocked:
            fallback_diag['liquidity_fallback_blocked_count'] = int(
                fallback_diag.get('liquidity_fallback_blocked_count', 0)
            ) + 1

    def _allow_conservative_fallback(side: str) -> bool:
        side_norm = str(side or '').strip().upper()
        target_state = 'bullish' if side_norm == 'BUY' else 'bearish'
        if str(struct.get('state', '')).lower() != target_state:
            return False
        has_inducement = bool(inducements)
        if side_norm == 'BUY':
            has_directional_fvg = any(str(f.get('type', '')).lower() == 'bullish' for f in fvg)
        else:
            has_directional_fvg = any(str(f.get('type', '')).lower() == 'bearish' for f in fvg)
        return bool(has_inducement and has_directional_fvg)

    def _build_buy_fallback_levels() -> List[dict]:
        out: List[dict] = []
        for i in range(max(0, len(df) - 8), len(df)):
            try:
                lvl = float(df['low'].iat[i])
            except Exception:
                continue
            out.append({'indices': [i], 'price': lvl * 1.01})
        return out

    def _build_sell_fallback_levels() -> List[dict]:
        out: List[dict] = []
        for i in range(max(0, len(df) - 8), len(df)):
            try:
                lvl = float(df['high'].iat[i])
            except Exception:
                continue
            out.append({'indices': [i], 'price': lvl * 0.99})
        return out

    try:
        swings = identify_swings(df)
        struct = detect_structure(df, swings)
    except Exception:
        logging.exception('Structure analysis failed')
        return signals

    # News filter with explicit fail-mode behavior.
    try:
        news_status = evaluate_news_filter(
            symbol=symbol,
            window_minutes=news_window_minutes,
            enabled=news_filter_enabled,
            fail_mode=news_filter_fail_mode,
        )
    except Exception:
        logging.exception('Economic calendar check failed; defaulting to fail_mode behavior')
        news_status = {
            'blocked': bool(news_filter_fail_mode == 'BLOCK' and news_filter_enabled),
            'unavailable': True,
            'reason': 'NEWS_FILTER_EXCEPTION',
            'fail_mode': news_filter_fail_mode,
            'enabled': news_filter_enabled,
            'window_minutes': news_window_minutes,
            'cache_hit': False,
            'cache_miss': True,
            'fetch_failure': True,
            'cache_age_seconds': None,
            'cache_ttl_seconds': None,
        }
    LAST_NEWS_FILTER_STATUS = {'symbol': symbol, **dict(news_status or {})}
    if bool(news_status.get('unavailable', False)):
        logging.warning(
            '[%s] News filter unavailable: fail_mode=%s reason=%s',
            symbol,
            news_status.get('fail_mode'),
            news_status.get('reason'),
        )
    if bool(news_status.get('blocked', False)):
        logging.info(
            '[%s] Blocking signals due to news filter (reason=%s, fail_mode=%s)',
            symbol,
            news_status.get('reason'),
            news_status.get('fail_mode'),
        )
        return signals

    # time filter (can be overridden by trading_sessions.ignore_time_filters)
    if not is_trading_allowed():
        logging.info('[%s] Outside trading sessions; skipping signal generation', symbol)
        return signals

    # BUY gating only; do not early-return so SELL path can run when enabled.
    buy_state_ok = True
    if struct.get('state') != 'bullish':
        highs_before_last = [s['price'] for s in swings if s.get('type') == 'high' and s.get('idx', 0) < (len(df) - 1)]
        try:
            final_close = float(df['close'].iat[-1])
        except Exception:
            final_close = None
        if not highs_before_last or final_close is None or final_close <= max(highs_before_last):
            logging.info('[%s] Market not bullish (%s) and no final-break detected; skipping buy candidate', symbol, struct.get('state'))
            buy_state_ok = False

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

    # Collect sweep candidates from EQL pools + recent swing lows.
    buy_level_candidates = list(eqls) if buy_state_ok else []
    if buy_state_ok:
        fallback = _build_buy_fallback_levels()
        if liquidity_fallback_mode == 'LEGACY':
            if not buy_level_candidates:
                buy_level_candidates = list(fallback)
                _bump_fallback_reason('LEGACY_BUY_NO_LEVELS', blocked=False)
                logging.info('[%s] [SCAN] No EQLs found, using fallback recent lows: %d candidates', symbol, len(fallback))
            else:
                buy_level_candidates.extend(fallback)
                _bump_fallback_reason('LEGACY_BUY_EXTENDED_LEVELS', blocked=False)
            fallback_diag['liquidity_fallback_used_count'] = int(
                fallback_diag.get('liquidity_fallback_used_count', 0)
            ) + int(len(fallback))
        elif liquidity_fallback_mode == 'OFF':
            if not buy_level_candidates:
                _bump_fallback_reason('OFF_NO_LEVELS_BUY', blocked=True)
                logging.info('[%s] [SCAN] No EQLs found and fallback_mode=OFF; blocking BUY fallback', symbol)
        else:  # CONSERVATIVE
            if not buy_level_candidates:
                if _allow_conservative_fallback('BUY'):
                    buy_level_candidates = list(fallback)
                    _bump_fallback_reason('CONSERVATIVE_BUY_APPLIED', blocked=False)
                    fallback_diag['liquidity_fallback_used_count'] = int(
                        fallback_diag.get('liquidity_fallback_used_count', 0)
                    ) + int(len(fallback))
                    logging.info('[%s] [SCAN] No EQLs found; conservative fallback accepted for BUY (%d candidates)', symbol, len(fallback))
                else:
                    _bump_fallback_reason('CONSERVATIVE_BLOCKED_NO_CONFIRMATION_BUY', blocked=True)
                    logging.info('[%s] [SCAN] No EQLs found; conservative fallback blocked for BUY (missing confirmations)', symbol)

    sweep_tol = 0.0
    try:
        sweep_tol = float(eq.get('tolerance') or 0.0)
    except Exception:
        sweep_tol = 0.0
    if sweep_tol <= 0:
        sweep_tol = max(1e-8, float(atr_for_levels) * 0.05) if atr_for_levels > 0 else 1e-8

    buy_scan = collect_sweep_candidates(
        df,
        direction='bearish',
        level_groups=buy_level_candidates,
        swings=swings,
        tolerance=sweep_tol,
        lookback_bars=sweep_anchor_lookback,
        max_candidates=sweep_max_candidates,
        sweep_func=check_liquidity_sweep,
    )
    sweep_diag['buy'] = {
        'counters': dict(buy_scan.get('counters') or {}),
        'rejected_reasons': dict(buy_scan.get('rejected_reasons') or {}),
    }
    buy_sweep_candidates = list(buy_scan.get('candidates') or [])
    for cand in buy_sweep_candidates:
        level_price = float(cand.get('swept_level_price'))
        sweep_idx = int(cand.get('sweep_idx'))
        return_idx = int(cand.get('return_idx')) if cand.get('return_idx') is not None else None
        decision_idx = return_idx if return_idx is not None else sweep_idx
        if decision_idx < (len(df) - int(sweep_signal_max_age)):
            _bump_side_reason('buy', 'STALE_SWEEP_CANDIDATE')
            continue
        formed_idx = cand.get('formed_idx')
        anchor_idx = int(formed_idx) if formed_idx is not None else int(sweep_idx)
        sweep_check = {
            'swept': True,
            'volume_confirmed': bool(cand.get('volume_confirmed', False)),
            'return_idx': return_idx,
            'divergence': bool(cand.get('divergence', False)),
            'divergence_score': float(cand.get('divergence_score', 0.0) or 0.0),
            'price_ratio': float(cand.get('price_ratio', 0.0) or 0.0),
            'volume_ratio': float(cand.get('volume_ratio', 0.0) or 0.0),
        }
        logging.info(
            '[%s] [SWEEP CAND] BUY src=%s level=%.5f sweep_idx=%s return_idx=%s dist=%.6f vol_ok=%s',
            symbol,
            cand.get('source', 'UNKNOWN'),
            level_price,
            sweep_idx,
            sweep_check.get('return_idx'),
            float(cand.get('distance_to_level', 0.0) or 0.0),
            sweep_check.get('volume_confirmed', False),
        )
        score = 40  # base sweep
        logging.info('[%s] [SCORE] Base sweep: 40pt', symbol)
        if sweep_check['volume_confirmed']:
            score += 20
            logging.info('[%s] [SCORE] Volume confirmed: +20pt (total: %d)', symbol, score)

        vel = calculate_displacement_velocity(df, sweep_idx, return_idx=sweep_check.get('return_idx', None))
        if vel.get('displacement'):
            score += 25
            logging.info('[%s] [SCORE] Displacement velocity detected: +25pt (total: %d)', symbol, score)

        if any(f.get('type') == 'bullish' and (f.get('from_idx') is not None and f.get('to_idx') is not None and f.get('from_idx') < anchor_idx < f.get('to_idx')) for f in fvg):
            score += 15
            logging.info('[%s] [SCORE] FVG overlap: +15pt (total: %d)', symbol, score)
        if sweep_check.get('divergence'):
            score += 5
            logging.info('[%s] [SCORE] Volume-Price divergence: +5pt (total: %d)', symbol, score)

        inducement_swept = False
        try:
            for ind in inducements:
                try:
                    if ind.get('poi_price') is None:
                        continue
                    if abs(ind.get('poi_price') - level_price) <= sweep_tol:
                        ind_price = ind.get('inducement_price')
                        ind_idx = ind.get('inducement_idx')
                        if ind_price is None:
                            continue
                        if ind_idx is None:
                            ind_idx = max(0, int(anchor_idx) - 1)
                        ind_sweep = check_liquidity_sweep(df, ind_price, 'bearish', int(ind_idx), tolerance=sweep_tol)
                        if ind_sweep.get('swept') and ind_sweep.get('return_idx') is not None and int(ind_sweep.get('return_idx')) < int(sweep_idx):
                            score += 10
                            inducement_swept = True
                            logging.info('[%s] [SCORE] Inducement swept: +10pt (total: %d)', symbol, score)
                            break
                except Exception:
                    continue
        except Exception:
            pass

        if score < score_threshold:
            logging.info('[%s] [SCORE] Score %d < threshold %d; rejecting', symbol, score, score_threshold)
            continue
        logging.info('[%s] [SCORE] PASSED threshold %d: %d/100', symbol, score_threshold, score)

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
            _capture_dxy_context(ctx)
            sl_buffer_multiplier = ctx.get('sl_buffer_multiplier', 1.0)
            logging.info('[%s] [AI] Contextual Scoring: final_score=%s, sl_multiplier=%.2f, allowed=%s',
                         symbol, ctx.get('final_score'), sl_buffer_multiplier, ctx.get('allowed'))
        except Exception:
            logging.exception('[%s] [AI] Contextual scoring failed', symbol)
            ctx = None
        levels = _build_buy_levels(
            df=df,
            entry=entry,
            level_price=level_price,
            sweep_idx=sweep_idx,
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
                logging.info('[%s] [SIGNAL READY] BUY @ %.5f | SL=%.5f | TP=%.5f | AI Score=%.2f',
                             symbol, entry, sl, tp, ctx.get('final_score', score))
                signals.append(
                    Signal(
                        symbol=symbol,
                        direction='buy',
                        entry_price=entry,
                        sl=sl,
                        tp=tp,
                        confidence_score=ctx.get('final_score', score),
                        setup_type='LIQUIDITY_SWEEP',
                        setup_level=float(level_price),
                    )
                )
        else:
            logging.info('[%s] [SIGNAL READY] BUY @ %.5f | SL=%.5f | TP=%.5f | Technical Score=%d',
                         symbol, entry, sl, tp, score)
            signals.append(
                Signal(
                    symbol=symbol,
                    direction='buy',
                    entry_price=entry,
                    sl=sl,
                    tp=tp,
                    confidence_score=score,
                    setup_type='LIQUIDITY_SWEEP',
                    setup_level=float(level_price),
                )
            )

    # SELL candidate path (symmetric to BUY), controlled by explicit sell_signals_enabled.
    if sell_enabled:
        sell_state_ok = True
        if struct.get('state') != 'bearish':
            lows_before_last = [s['price'] for s in swings if s.get('type') == 'low' and s.get('idx', 0) < (len(df) - 1)]
            try:
                final_close = float(df['close'].iat[-1])
            except Exception:
                final_close = None
            if not lows_before_last or final_close is None or final_close >= min(lows_before_last):
                logging.info('[%s] Market not bearish (%s) and no final-break detected; skipping sell candidate', symbol, struct.get('state'))
                sell_state_ok = False

        if sell_state_ok:
            sell_level_candidates = list(eqhs)
            sell_fallback_levels = _build_sell_fallback_levels()
            if liquidity_fallback_mode == 'LEGACY':
                if not sell_level_candidates:
                    sell_level_candidates = list(sell_fallback_levels)
                    _bump_fallback_reason('LEGACY_SELL_NO_LEVELS', blocked=False)
                    logging.info('[%s] [SCAN] No EQHs found, using fallback recent highs: %d candidates', symbol, len(sell_fallback_levels))
                else:
                    sell_level_candidates.extend(sell_fallback_levels)
                    _bump_fallback_reason('LEGACY_SELL_EXTENDED_LEVELS', blocked=False)
                fallback_diag['liquidity_fallback_used_count'] = int(
                    fallback_diag.get('liquidity_fallback_used_count', 0)
                ) + int(len(sell_fallback_levels))
            elif liquidity_fallback_mode == 'OFF':
                if not sell_level_candidates:
                    _bump_fallback_reason('OFF_NO_LEVELS_SELL', blocked=True)
                    logging.info('[%s] [SCAN] No EQHs found and fallback_mode=OFF; blocking SELL fallback', symbol)
            else:  # CONSERVATIVE
                if not sell_level_candidates:
                    if _allow_conservative_fallback('SELL'):
                        sell_level_candidates = list(sell_fallback_levels)
                        _bump_fallback_reason('CONSERVATIVE_SELL_APPLIED', blocked=False)
                        fallback_diag['liquidity_fallback_used_count'] = int(
                            fallback_diag.get('liquidity_fallback_used_count', 0)
                        ) + int(len(sell_fallback_levels))
                        logging.info('[%s] [SCAN] No EQHs found; conservative fallback accepted for SELL (%d candidates)', symbol, len(sell_fallback_levels))
                    else:
                        _bump_fallback_reason('CONSERVATIVE_BLOCKED_NO_CONFIRMATION_SELL', blocked=True)
                        logging.info('[%s] [SCAN] No EQHs found; conservative fallback blocked for SELL (missing confirmations)', symbol)

            sell_scan = collect_sweep_candidates(
                df,
                direction='bullish',
                level_groups=sell_level_candidates,
                swings=swings,
                tolerance=sweep_tol,
                lookback_bars=sweep_anchor_lookback,
                max_candidates=sweep_max_candidates,
                sweep_func=check_liquidity_sweep,
            )
            sweep_diag['sell'] = {
                'counters': dict(sell_scan.get('counters') or {}),
                'rejected_reasons': dict(sell_scan.get('rejected_reasons') or {}),
            }
            sell_sweep_candidates = list(sell_scan.get('candidates') or [])

            for cand in sell_sweep_candidates:
                level_price = float(cand.get('swept_level_price'))
                sweep_idx = int(cand.get('sweep_idx'))
                return_idx = int(cand.get('return_idx')) if cand.get('return_idx') is not None else None
                decision_idx = return_idx if return_idx is not None else sweep_idx
                if decision_idx < (len(df) - int(sweep_signal_max_age)):
                    _bump_side_reason('sell', 'STALE_SWEEP_CANDIDATE')
                    continue
                formed_idx = cand.get('formed_idx')
                anchor_idx = int(formed_idx) if formed_idx is not None else int(sweep_idx)
                sweep_check = {
                    'swept': True,
                    'volume_confirmed': bool(cand.get('volume_confirmed', False)),
                    'return_idx': return_idx,
                    'divergence': bool(cand.get('divergence', False)),
                    'divergence_score': float(cand.get('divergence_score', 0.0) or 0.0),
                    'price_ratio': float(cand.get('price_ratio', 0.0) or 0.0),
                    'volume_ratio': float(cand.get('volume_ratio', 0.0) or 0.0),
                }
                logging.info(
                    '[%s] [SWEEP CAND] SELL src=%s level=%.5f sweep_idx=%s return_idx=%s dist=%.6f vol_ok=%s',
                    symbol,
                    cand.get('source', 'UNKNOWN'),
                    level_price,
                    sweep_idx,
                    sweep_check.get('return_idx'),
                    float(cand.get('distance_to_level', 0.0) or 0.0),
                    sweep_check.get('volume_confirmed', False),
                )

                score = 40
                logging.info('[%s] [SCORE] Base sweep: 40pt', symbol)
                if sweep_check['volume_confirmed']:
                    score += 20
                    logging.info('[%s] [SCORE] Volume confirmed: +20pt (total: %d)', symbol, score)

                vel = calculate_displacement_velocity(df, sweep_idx, return_idx=sweep_check.get('return_idx', None))
                if vel.get('displacement'):
                    score += 25
                    logging.info('[%s] [SCORE] Displacement velocity detected: +25pt (total: %d)', symbol, score)

                if any(f.get('type') == 'bearish' and (f.get('from_idx') is not None and f.get('to_idx') is not None and f.get('from_idx') < anchor_idx < f.get('to_idx')) for f in fvg):
                    score += 15
                    logging.info('[%s] [SCORE] FVG overlap: +15pt (total: %d)', symbol, score)
                if sweep_check.get('divergence'):
                    score += 5
                    logging.info('[%s] [SCORE] Volume-Price divergence: +5pt (total: %d)', symbol, score)

                inducement_swept = False
                try:
                    for ind in inducements:
                        try:
                            if ind.get('poi_price') is None:
                                continue
                            if abs(ind.get('poi_price') - level_price) <= sweep_tol:
                                ind_price = ind.get('inducement_price')
                                ind_idx = ind.get('inducement_idx')
                                if ind_price is None:
                                    continue
                                if ind_idx is None:
                                    ind_idx = max(0, int(anchor_idx) - 1)
                                ind_sweep = check_liquidity_sweep(df, ind_price, 'bullish', int(ind_idx), tolerance=sweep_tol)
                                if ind_sweep.get('swept') and ind_sweep.get('return_idx') is not None and int(ind_sweep.get('return_idx')) < int(sweep_idx):
                                    score += 10
                                    inducement_swept = True
                                    logging.info('[%s] [SCORE] Inducement swept: +10pt (total: %d)', symbol, score)
                                    break
                        except Exception:
                            continue
                except Exception:
                    pass

                if score < score_threshold:
                    logging.info('[%s] [SCORE] Score %d < threshold %d; rejecting', symbol, score, score_threshold)
                    continue
                logging.info('[%s] [SCORE] PASSED threshold %d: %d/100', symbol, score_threshold, score)

                entry = float(df['close'].iat[sweep_check['return_idx']]) if sweep_check['return_idx'] is not None else float(df['close'].iat[-1])
                sl_buffer_multiplier = 1.0
                try:
                    factor_scores = {
                        'trend': 100.0 if struct.get('state') == 'bearish' else 50.0,
                        'volume': 100.0 if sweep_check.get('volume_confirmed') else 50.0,
                        'liquidity': float(min(100.0, max(0.0, score))),
                    }
                    ctx = apply_contextual_scoring(
                        score, symbol, 'sell',
                        vol_info=vol_info,
                        inducement_swept=inducement_swept,
                        factor_scores=factor_scores
                    )
                    _capture_dxy_context(ctx)
                    sl_buffer_multiplier = ctx.get('sl_buffer_multiplier', 1.0)
                    logging.info('[%s] [AI] Contextual Scoring: final_score=%s, sl_multiplier=%.2f, allowed=%s',
                                 symbol, ctx.get('final_score'), sl_buffer_multiplier, ctx.get('allowed'))
                except Exception:
                    logging.exception('[%s] [AI] Contextual scoring failed', symbol)
                    ctx = None

                levels = _build_sell_levels(
                    df=df,
                    entry=entry,
                    level_price=level_price,
                    sweep_idx=sweep_idx,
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
                        logging.info('[%s] [SIGNAL READY] SELL @ %.5f | SL=%.5f | TP=%.5f | AI Score=%.2f',
                                     symbol, entry, sl, tp, ctx.get('final_score', score))
                        signals.append(
                            Signal(
                                symbol=symbol,
                                direction='sell',
                                entry_price=entry,
                                sl=sl,
                                tp=tp,
                                confidence_score=ctx.get('final_score', score),
                                setup_type='LIQUIDITY_SWEEP',
                                setup_level=float(level_price),
                            )
                        )
                else:
                    logging.info('[%s] [SIGNAL READY] SELL @ %.5f | SL=%.5f | TP=%.5f | Technical Score=%d',
                                 symbol, entry, sl, tp, score)
                    signals.append(
                        Signal(
                            symbol=symbol,
                            direction='sell',
                            entry_price=entry,
                            sl=sl,
                            tp=tp,
                            confidence_score=score,
                            setup_type='LIQUIDITY_SWEEP',
                            setup_level=float(level_price),
                        )
                    )

    global LAST_SWEEP_DIAGNOSTICS
    LAST_SWEEP_DIAGNOSTICS = {
        'symbol': symbol,
        'buy': sweep_diag.get('buy', {}),
        'sell': sweep_diag.get('sell', {}),
    }
    LAST_DXY_CONTEXT_DIAGNOSTICS = {
        'symbol': symbol,
        'dxy_unavailable_count': int(dxy_diag.get('dxy_unavailable_count', 0) or 0),
        'dxy_applied_count': dict(dxy_diag.get('dxy_applied_count', {}) or {}),
    }
    LAST_LIQUIDITY_FALLBACK_DIAGNOSTICS = {
        'symbol': symbol,
        'mode': str(fallback_diag.get('mode') or liquidity_fallback_mode),
        'liquidity_fallback_used_count': int(fallback_diag.get('liquidity_fallback_used_count', 0) or 0),
        'liquidity_fallback_blocked_count': int(fallback_diag.get('liquidity_fallback_blocked_count', 0) or 0),
        'liquidity_fallback_reasons': dict(fallback_diag.get('liquidity_fallback_reasons', {}) or {}),
    }
    return signals
