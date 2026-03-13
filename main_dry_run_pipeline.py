"""Minimal end-to-end dry-run pipeline for TomcatBot.

Runs: config -> engine init (NullEngine allowed) -> data fetch -> analytics -> signals -> scoring -> risk -> dry-order execute

This script NEVER sends real MT5 orders.
"""
import os
import argparse
import logging
from datetime import datetime, timezone

from core import config_loader
from core.mt5_manager import init_engine
from core.order_validation import (
    resolve_max_spread_points,
    spread_price_to_points,
    validate_levels,
    validate_rr_floor,
)
from core.position_sizing import compute_volume
from core.signal_dedup import apply_signal_dedup, atr_from_frame
from core.portfolio_risk import evaluate_portfolio_risk
from core.regime_gate import evaluate_regime_gate
from core.colored_logger import emit_signal_event, install_signal_console_coloring, level_from_name
from core.itee.integration import is_enabled as is_itee_enabled
from core.itee.integration import run_itee_observer
from core.avandra_v9.integration import is_enabled as is_avandra_enabled
from core.avandra_v9.integration import run_avandra_observer
from core.sl_finder_ghost.integration import is_enabled as is_ghost_enabled
from core.sl_finder_ghost.integration import run_ghost_observer
from core.wall_hunter.integration import is_enabled as is_wall_hunter_enabled
from core.wall_hunter.integration import run_wall_hunter_observer
from core.strategy_blueprint.runtime_bridge import (
    generate_runtime_signals,
    is_primary_strategy_enabled,
    signal_effective_risk_percent,
)
from execution_layer.dry_order_executor import execute_dry_order
from core.mtf_utils import (
    compute_unified_timeframe_requirements,
    load_symbol_mtf_data,
    prefetch_symbol_timeframes,
)
from core.symbol_profiles import apply_symbol_profile
from ai_engine.volatility_analyzer import analyze_volatility


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--skip-mt5', action='store_true', help='Skip MT5 connect')
    parser.add_argument('--dry-run-orders', dest='dry_run_orders', action='store_true', default=True, help='Execute orders as dry-run (default true)')
    parser.add_argument('--no-dry-run-orders', dest='dry_run_orders', action='store_false', help='Allow real order execution (NOT RECOMMENDED)')
    args = parser.parse_args()

    base_dir = os.path.dirname(os.path.abspath(__file__))
    log_path = os.path.join(base_dir, 'logs', 'dry_run.log')
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    logging.basicConfig(level=logging.INFO, filename=log_path, format='[%(asctime)s] %(levelname)s: %(message)s')

    # Load config
    cfg = config_loader.config.load() or {}
    mtf_enabled = bool(config_loader.resolve_timeframes(cfg).get('mtf_enabled', False))
    symbols = cfg.get('symbols', [])
    if not symbols:
        logging.warning('No symbols configured; exiting')
        print('No symbols found in config; exiting')
        return
    # Init engine (allow NullEngine fallback)
    engine = init_engine(skip_mt5=args.skip_mt5, base_dir=base_dir)

    total_signals = 0
    total_dry_orders = 0
    failures = []
    timeline = []
    executed_keys = set()
    simulated_open_positions = []
    dedup_state_by_symbol = {}
    strategy_cfg = cfg.get('strategy', {}) if isinstance(cfg, dict) else {}
    dedup_enabled = bool(strategy_cfg.get('signal_dedup_enabled', False))
    dedup_cooldown_bars = max(1, int(strategy_cfg.get('signal_dedup_cooldown_bars', 12)))
    dedup_bucket_atr_mult = float(strategy_cfg.get('signal_dedup_atr_bucket_mult', 0.25))
    execution_cfg = cfg.get('execution', {}) if isinstance(cfg, dict) else {}
    signal_use_closed_bars_only = bool(execution_cfg.get('signal_use_closed_bars_only', False))
    incremental_enabled = bool(execution_cfg.get('incremental_data_enabled', False))
    logging_cfg = cfg.get('logging', {}) if isinstance(cfg, dict) else {}
    signal_log_enabled = bool(logging_cfg.get('signal_detect_log_enabled', False))
    signal_log_level = level_from_name(logging_cfg.get('signal_detect_log_min_level', 'DEBUG'), default=logging.DEBUG)
    if signal_log_enabled:
        install_signal_console_coloring()
    itee_enabled = bool(is_itee_enabled(cfg))
    itee_recommended_candles = max(30, int((cfg.get("itee", {}) if isinstance(cfg, dict) else {}).get("recommended_candles", 500)))
    avandra_enabled = bool(is_avandra_enabled(cfg))
    avandra_recommended_candles = max(
        40,
        int((cfg.get("avandra", {}) if isinstance(cfg, dict) else {}).get("recommended_candles", 500)),
    )
    ghost_enabled = bool(is_ghost_enabled(cfg))
    ghost_recommended_candles = max(
        20,
        int((cfg.get("ghost_sl", {}) if isinstance(cfg, dict) else {}).get("recommended_candles", 120)),
    )
    wall_hunter_enabled = bool(is_wall_hunter_enabled(cfg))
    wall_hunter_recommended_candles = max(
        300,
        int((cfg.get("wall_hunter", {}) if isinstance(cfg, dict) else {}).get("recommended_candles", 320)),
    )
    blueprint_primary = bool(is_primary_strategy_enabled(cfg if isinstance(cfg, dict) else {}))
    unified_tf_requirements = compute_unified_timeframe_requirements(cfg if isinstance(cfg, dict) else {})
    symbol_cfg_map = {
        str(sym).upper(): apply_symbol_profile(cfg if isinstance(cfg, dict) else {}, str(sym))
        for sym in symbols
    }

    for symbol in symbols:
        try:
            cfg_symbol = symbol_cfg_map.get(str(symbol).upper(), cfg if isinstance(cfg, dict) else {})
            strategy_cfg_symbol = cfg_symbol.get('strategy', {}) if isinstance(cfg_symbol, dict) else {}
            risk_cfg_symbol = cfg_symbol.get('risk', {}) if isinstance(cfg_symbol, dict) else {}
            execution_cfg_symbol = cfg_symbol.get('execution', {}) if isinstance(cfg_symbol, dict) else {}
            dedup_enabled_symbol = bool(strategy_cfg_symbol.get('signal_dedup_enabled', dedup_enabled))
            dedup_cooldown_bars_symbol = max(
                1,
                int(strategy_cfg_symbol.get('signal_dedup_cooldown_bars', dedup_cooldown_bars)),
            )
            dedup_bucket_atr_mult_symbol = float(
                strategy_cfg_symbol.get('signal_dedup_atr_bucket_mult', dedup_bucket_atr_mult)
            )
            shared_tf_frames = prefetch_symbol_timeframes(
                base_dir,
                symbol,
                engine,
                cfg_symbol if isinstance(cfg_symbol, dict) else {},
                requirements=unified_tf_requirements,
                closed_only=bool(signal_use_closed_bars_only),
                incremental=bool(incremental_enabled),
            )
            shared_tf_frame_cache = {}

            def _shared_tf_frame(tf_name: str, req_count: int):
                tf_key = str(tf_name).upper()
                cnt = max(1, int(req_count or 1))
                cache_key = (tf_key, cnt)
                if cache_key in shared_tf_frame_cache:
                    return shared_tf_frame_cache[cache_key]
                frame = shared_tf_frames.get(tf_key)
                if frame is None or getattr(frame, "empty", True):
                    shared_tf_frame_cache[cache_key] = None
                    return None
                if len(frame) > cnt:
                    sliced = frame.tail(cnt).reset_index(drop=True).copy()
                else:
                    sliced = frame.copy()
                shared_tf_frame_cache[cache_key] = sliced
                return sliced

            bundle = load_symbol_mtf_data(
                base_dir,
                symbol,
                engine,
                cfg_symbol if isinstance(cfg_symbol, dict) else {},
                preloaded_by_tf=shared_tf_frames,
            )
            df_entry = bundle.get('df_entry')
            df_trend = bundle.get('df_trend')
            df_confirm = bundle.get('df_confirm')
            pipeline_frames = {
                'df_entry': df_entry,
                'df_trend': df_trend,
                'df_confirm': df_confirm,
            }
            _ = pipeline_frames
            if itee_enabled and not blueprint_primary:
                try:
                    run_itee_observer(
                        symbol=symbol,
                        d1_df=_shared_tf_frame("D1", itee_recommended_candles),
                        h4_df=_shared_tf_frame("H4", itee_recommended_candles),
                        h1_df=_shared_tf_frame("H1", itee_recommended_candles),
                        cfg=cfg_symbol if isinstance(cfg_symbol, dict) else {},
                        logger=logging.getLogger(__name__),
                    )
                except Exception:
                    logging.exception('[ITEE] dry-run observer failed for %s', symbol)
            if avandra_enabled and not blueprint_primary:
                try:
                    run_avandra_observer(
                        symbol=symbol,
                        h4_df=_shared_tf_frame("H4", avandra_recommended_candles),
                        h1_df=_shared_tf_frame("H1", avandra_recommended_candles),
                        m15_df=_shared_tf_frame("M15", avandra_recommended_candles),
                        cfg=cfg_symbol if isinstance(cfg_symbol, dict) else {},
                        logger=logging.getLogger(__name__),
                    )
                except Exception:
                    logging.exception('[AVANDRA] dry-run observer failed for %s', symbol)
            if ghost_enabled and not blueprint_primary:
                try:
                    run_ghost_observer(
                        symbol=symbol,
                        h4_df=_shared_tf_frame("H4", ghost_recommended_candles),
                        h1_df=_shared_tf_frame("H1", ghost_recommended_candles),
                        m15_df=_shared_tf_frame("M15", ghost_recommended_candles),
                        cfg=cfg_symbol if isinstance(cfg_symbol, dict) else {},
                        logger=logging.getLogger(__name__),
                    )
                except Exception:
                    logging.exception('[GHOST] dry-run observer failed for %s', symbol)
            if wall_hunter_enabled and not blueprint_primary:
                try:
                    run_wall_hunter_observer(
                        symbol=symbol,
                        h4_df=_shared_tf_frame("H4", wall_hunter_recommended_candles),
                        cfg=cfg_symbol if isinstance(cfg_symbol, dict) else {},
                        logger=logging.getLogger(__name__),
                    )
                except Exception:
                    logging.exception('[WALL_HUNTER] dry-run observer failed for %s', symbol)
            if df_entry is None or df_entry.empty:
                logging.info('No data for %s; skipping', symbol)
                continue
            symbol_info_bp = None
            if hasattr(engine, 'get_symbol_info'):
                try:
                    symbol_info_bp = engine.get_symbol_info(symbol)
                except Exception:
                    symbol_info_bp = None
            sigs, _ = generate_runtime_signals(
                symbol=symbol,
                frames_by_tf=shared_tf_frames,
                cfg=cfg_symbol if isinstance(cfg_symbol, dict) else {},
                symbol_info=symbol_info_bp if isinstance(symbol_info_bp, dict) else None,
                logger=logging.getLogger(__name__),
            )
            try:
                vol_info_now = analyze_volatility(df_entry) if len(df_entry) > 0 else {}
                regime_now = str((vol_info_now or {}).get('regime', 'NORMAL')).upper()
            except Exception:
                regime_now = 'NORMAL'
            entry_tf = str(bundle.get('entry_tf') or bundle.get('primary_tf') or 'H4').upper()
            atr_for_dedup = atr_from_frame(
                df_entry,
                period=int(execution_cfg_symbol.get('atr_window', execution_cfg.get('atr_window', 14))),
            )
            sym_dedup_state = dedup_state_by_symbol.setdefault(symbol, {})
            sigs, dedup_blocked = apply_signal_dedup(
                sigs,
                symbol=symbol,
                entry_tf=entry_tf,
                current_bar_index=max(0, len(df_entry) - 1),
                atr_value=atr_for_dedup,
                state=sym_dedup_state,
                enabled=bool(dedup_enabled_symbol),
                cooldown_bars=dedup_cooldown_bars_symbol,
                bucket_atr_mult=dedup_bucket_atr_mult_symbol,
            )
            if dedup_blocked:
                logging.info('Dedup blocked %d signals for %s', len(dedup_blocked), symbol)
            total_signals += len(sigs)
            for s in sigs:
                try:
                    dedupe_key = (symbol, str(getattr(s, 'direction', '')).lower())
                    if dedupe_key in executed_keys:
                        continue
                    # compute risk distance
                    if getattr(s, 'sl', None) is None:
                        logging.info('Signal %s has no SL; skipping risk/exec', getattr(s, 'symbol', None))
                        continue
                    entry_price = float(getattr(s, 'entry_price', getattr(s, 'entry', None)))
                    sl_val = float(getattr(s, 'sl'))
                    tp_val = float(getattr(s, 'tp', entry_price))
                    direction = 'BUY' if str(getattr(s, 'direction', '')).lower().startswith('b') else 'SELL'
                    rg_ok, rg_reason, rg_ctx = evaluate_regime_gate(
                        regime=regime_now,
                        direction=direction,
                        strategy_cfg=strategy_cfg_symbol,
                    )
                    if not rg_ok:
                        logging.info(
                            'Signal %s blocked by regime gate: regime=%s reason=%s detail=%s',
                            getattr(s, 'symbol', None),
                            regime_now,
                            rg_reason,
                            rg_ctx,
                        )
                        if signal_log_enabled:
                            emit_signal_event(
                                logging.getLogger(__name__),
                                level=signal_log_level,
                                event='SIGNAL_REJECTED',
                                symbol=getattr(s, 'symbol', symbol),
                                direction=direction,
                                message=(
                                    f'event=SIGNAL_REJECTED | symbol={getattr(s, "symbol", symbol)} | '
                                    f'direction={direction} | tf={entry_tf} | reason=REGIME_GATE_{rg_reason} | regime={regime_now}'
                                ),
                                extra={'signal_reason': f'REGIME_GATE_{rg_reason}', 'signal_tf': str(entry_tf)},
                            )
                        continue
                    info = {}
                    try:
                        if engine is not None and hasattr(engine, 'get_symbol_info'):
                            info = engine.get_symbol_info(getattr(s, 'symbol')) or {}
                    except Exception:
                        info = {}
                    risk_cfg = risk_cfg_symbol
                    tick_size = info.get('tick_size') or info.get('point')
                    point = info.get('point')
                    try:
                        min_stop_points = int(risk_cfg.get('min_stop_points', 10))
                    except Exception:
                        min_stop_points = 10
                    try:
                        max_spread_cfg = float(risk_cfg.get('max_spread', 0.0))
                    except Exception:
                        max_spread_cfg = 0.0
                    try:
                        min_sl_spread_ratio_cfg = float(risk_cfg.get('min_sl_spread_ratio', 0.0))
                    except Exception:
                        min_sl_spread_ratio_cfg = 0.0
                    spread_price = info.get('spread_price')
                    spread_points = info.get('spread_points')
                    if spread_points is None:
                        spread_points = spread_price_to_points(
                            spread_price,
                            point=point,
                            tick_size=tick_size,
                        )
                    max_spread_points_cfg = resolve_max_spread_points(
                        str(getattr(s, 'symbol', symbol)),
                        risk_cfg,
                        point=point,
                        tick_size=tick_size,
                    )
                    try:
                        cfg_min_stop_price = (float(point) * float(min_stop_points)) if point is not None else None
                    except Exception:
                        cfg_min_stop_price = None
                    broker_stop_price = info.get('stops_level_price')
                    freeze_level_price = info.get('freeze_level_price')
                    min_stop_distance = None
                    if cfg_min_stop_price is not None and broker_stop_price is not None:
                        min_stop_distance = max(float(cfg_min_stop_price), float(broker_stop_price))
                    elif cfg_min_stop_price is not None:
                        min_stop_distance = float(cfg_min_stop_price)
                    elif broker_stop_price is not None:
                        min_stop_distance = float(broker_stop_price)

                    lv_ok, lv_reason, norm_sl, norm_tp = validate_levels(
                        symbol=getattr(s, 'symbol'),
                        direction=direction,
                        entry_price=entry_price,
                        sl=sl_val,
                        tp=tp_val,
                        spread=spread_price,
                        spread_points=spread_points,
                        tick_size=tick_size,
                        min_stop_distance=min_stop_distance,
                        freeze_level=freeze_level_price,
                        max_spread=max_spread_cfg if (max_spread_cfg > 0 and (max_spread_points_cfg is None or max_spread_points_cfg <= 0)) else None,
                        max_spread_points=max_spread_points_cfg,
                        min_sl_spread_ratio=min_sl_spread_ratio_cfg if min_sl_spread_ratio_cfg > 0 else None,
                    )
                    if not lv_ok:
                        logging.info('Signal %s level validation failed: %s', getattr(s, 'symbol', None), lv_reason)
                        if signal_log_enabled:
                            emit_signal_event(
                                logging.getLogger(__name__),
                                level=signal_log_level,
                                event='SIGNAL_REJECTED',
                                symbol=getattr(s, 'symbol', symbol),
                                direction=direction,
                                message=(
                                    f'event=SIGNAL_REJECTED | symbol={getattr(s, "symbol", symbol)} | '
                                    f'direction={direction} | tf={entry_tf} | reason=INVALID_LEVELS_{lv_reason}'
                                ),
                                extra={'signal_reason': f'INVALID_LEVELS_{lv_reason}', 'signal_tf': str(entry_tf)},
                            )
                        continue
                    sl_val = float(norm_sl) if norm_sl is not None else sl_val
                    tp_val = float(norm_tp) if norm_tp is not None else tp_val
                    rr_guard_enabled = False
                    min_rr_floor = 0.0
                    try:
                        rr_guard_enabled = bool(strategy_cfg_symbol.get('rr_quality_guard_enabled', False))
                        min_rr_floor = float(strategy_cfg_symbol.get('min_rr_quality_floor', 0.0) or 0.0)
                    except Exception:
                        rr_guard_enabled = False
                        min_rr_floor = 0.0
                    if rr_guard_enabled and min_rr_floor > 0:
                        rr_ok, rr_reason, rr_ratio_now = validate_rr_floor(
                            direction=direction,
                            entry_price=entry_price,
                            sl=sl_val,
                            tp=tp_val,
                            min_rr_floor=min_rr_floor,
                        )
                        if not rr_ok:
                            logging.info(
                                'Signal %s RR quality rejected: %s rr=%.4f floor=%.4f',
                                getattr(s, 'symbol', None),
                                rr_reason,
                                float(rr_ratio_now or 0.0),
                                float(min_rr_floor),
                            )
                            if signal_log_enabled:
                                emit_signal_event(
                                    logging.getLogger(__name__),
                                    level=signal_log_level,
                                    event='SIGNAL_REJECTED',
                                    symbol=getattr(s, 'symbol', symbol),
                                    direction=direction,
                                    message=(
                                        f'event=SIGNAL_REJECTED | symbol={getattr(s, "symbol", symbol)} | '
                                        f'direction={direction} | tf={entry_tf} | reason=RR_QUALITY_{rr_reason}'
                                    ),
                                    extra={'signal_reason': f'RR_QUALITY_{rr_reason}', 'signal_tf': str(entry_tf)},
                                )
                            continue
                    risk_distance = abs(entry_price - sl_val)
                    # read risk percent from config; normalize if config uses decimal (e.g., 0.01)
                    risk_cfg = risk_cfg_symbol
                    rpercent = risk_cfg.get('risk_percent', None)
                    if rpercent is None:
                        rpercent = 1.0
                    try:
                        rfloat = float(rpercent)
                    except Exception:
                        rfloat = 1.0
                    # default mode: percentage (1.0 means 1%). Optional mode:
                    # risk_percent_mode='fraction' to treat 0.01 as 1%.
                    try:
                        mode = str(risk_cfg.get('risk_percent_mode', 'percent')).strip().lower()
                    except Exception:
                        mode = 'percent'
                    if mode == 'fraction':
                        logging.info('Converting fractional risk_percent %s -> %s%%', rfloat, rfloat * 100.0)
                        rfloat = rfloat * 100.0

                    try:
                        ts = float(tick_size) if tick_size is not None else None
                        sl_distance = (risk_distance / ts) if ts is not None and ts > 0 else risk_distance
                    except Exception:
                        sl_distance = risk_distance
                    try:
                        acct_balance = float(engine.get_account_balance()) if hasattr(engine, 'get_account_balance') else None
                    except Exception:
                        acct_balance = None
                    try:
                        free_margin = float(engine.get_account_free_margin()) if hasattr(engine, 'get_account_free_margin') else acct_balance
                    except Exception:
                        free_margin = acct_balance
                    try:
                        max_cap = float(risk_cfg_symbol.get('max_lot_cap', 1.0))
                    except Exception:
                        max_cap = 1.0
                    try:
                        min_volume_policy = str(risk_cfg_symbol.get('min_volume_policy', 'REJECT')).strip().upper()
                    except Exception:
                        min_volume_policy = 'REJECT'
                    try:
                        max_risk_mult_round = float(risk_cfg_symbol.get('max_risk_multiplier_when_rounding', 1.2))
                    except Exception:
                        max_risk_mult_round = 1.2
                    max_vol_broker = info.get('volume_max')
                    max_vol_effective = max_cap
                    try:
                        if max_vol_broker is not None and float(max_vol_broker) > 0:
                            max_vol_effective = min(float(max_vol_broker), float(max_cap))
                    except Exception:
                        max_vol_effective = max_cap

                    signal_risk_percent = signal_effective_risk_percent(s, rfloat)
                    vol_ok, vol_reason, vol = compute_volume(
                        symbol=getattr(s, 'symbol'),
                        risk_pct=signal_risk_percent,
                        sl_distance=sl_distance,
                        tick_value=info.get('tick_value'),
                        min_volume=info.get('volume_min'),
                        max_volume=max_vol_effective,
                        volume_step=info.get('volume_step'),
                        free_margin=free_margin,
                        account_balance=acct_balance,
                        min_volume_policy=min_volume_policy,
                        max_risk_multiplier_when_rounding=max_risk_mult_round,
                    )
                    if (not vol_ok) or vol is None or float(vol) <= 0:
                        logging.info('Signal %s risk sizing rejected: %s', getattr(s, 'symbol', None), vol_reason)
                        if signal_log_enabled:
                            emit_signal_event(
                                logging.getLogger(__name__),
                                level=signal_log_level,
                                event='SIGNAL_REJECTED',
                                symbol=getattr(s, 'symbol', symbol),
                                direction=direction,
                                message=(
                                    f'event=SIGNAL_REJECTED | symbol={getattr(s, "symbol", symbol)} | '
                                    f'direction={direction} | tf={entry_tf} | reason=RISK_CALC_{vol_reason}'
                                ),
                                extra={'signal_reason': f'RISK_CALC_{vol_reason}', 'signal_tf': str(entry_tf)},
                            )
                        continue
                    risk_output = {'volume': vol, 'risk_percent': float(signal_risk_percent)}

                    pr_ok, pr_reason, pr_ctx = evaluate_portfolio_risk(
                        candidate_symbol=getattr(s, 'symbol', symbol),
                        candidate_direction=direction,
                        candidate_risk_percent=float(signal_risk_percent),
                        open_positions=simulated_open_positions,
                        pending_orders=None,
                        risk_cfg=risk_cfg_symbol,
                    )
                    if not pr_ok:
                        logging.info(
                            'Signal %s blocked by portfolio risk: %s detail=%s',
                            getattr(s, 'symbol', None),
                            pr_reason,
                            pr_ctx,
                        )
                        if signal_log_enabled:
                            emit_signal_event(
                                logging.getLogger(__name__),
                                level=signal_log_level,
                                event='SIGNAL_REJECTED',
                                symbol=getattr(s, 'symbol', symbol),
                                direction=direction,
                                message=(
                                    f'event=SIGNAL_REJECTED | symbol={getattr(s, "symbol", symbol)} | '
                                    f'direction={direction} | tf={entry_tf} | reason=PORTFOLIO_RISK_{pr_reason}'
                                ),
                                extra={'signal_reason': f'PORTFOLIO_RISK_{pr_reason}', 'signal_tf': str(entry_tf)},
                            )
                        continue

                    if args.dry_run_orders:
                        res = execute_dry_order(s, risk_output, context_score=getattr(s, 'confidence_score', None), db=None, state_mgr=None)
                        total_dry_orders += 1 if res.get('ok') else 0
                        if res.get('ok'):
                            executed_keys.add(dedupe_key)
                            simulated_open_positions.append(
                                {
                                    'symbol': getattr(s, 'symbol', symbol),
                                    'type': direction,
                                    'risk_percent': float(signal_risk_percent),
                                }
                            )
                        timeline.append({'symbol': symbol, 'signal': getattr(s, 'direction', None), 'sim_id': res.get('sim_id'), 'time': datetime.now(timezone.utc).isoformat()})
                    else:
                        logging.warning('Real order execution requested but disabled by policy; skipping')
                except Exception as e:
                    logging.exception('Failed processing signal for %s: %s', symbol, e)
                    failures.append(str(e))
        except Exception as e:
            logging.exception('Failed processing symbol %s: %s', symbol, e)
            failures.append(str(e))

    # Summary
    print('--- Dry Run Summary ---')
    print('Signals processed:', total_signals)
    print('Dry orders generated:', total_dry_orders)
    print('Module failures:', len(failures))
    for f in failures[:10]:
        print('-', f)
    print('Timeline entries:', len(timeline))
    for t in timeline[:10]:
        print('-', t)


if __name__ == '__main__':
    main()
