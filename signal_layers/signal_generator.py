from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
import logging
import pandas as pd

from analytic_layers.structure_analyzer import identify_swings, detect_structure
from analytic_layers.liquidity_finder import find_equal_levels
from signal_layers.sweep_detector import check_liquidity_sweep, collect_sweep_candidates
from signal_layers.entry_validator import calculate_displacement_velocity
from signal_layers.time_filters import is_trading_allowed
from analytic_layers import gap_engine
from ai_engine.scoring_matrix import apply_contextual_scoring
from core.economic_calendar import (
    NEWS_FILTER_REASON_DISABLED,
    evaluate_news_filter,
    is_high_impact_within,  # kept for test/backward monkeypatch compatibility
)
from ai_engine.volatility_analyzer import analyze_volatility
from core.config_loader import config
from core.colored_logger import emit_signal_event, install_signal_console_coloring, level_from_name
from core.scoring_v2 import ScoringV2Breakdown, assign_rank_positions, build_scoring_v2_breakdown, safe_process_scoring_v2
from core.exception_hygiene import record_exception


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
    signal_idx: Optional[int] = None
    signal_time: Optional[Any] = None
    scoring_v2: Optional[ScoringV2Breakdown] = None
    rank_position: Optional[int] = None


# Per-call diagnostics snapshot for backtest/reporting aggregation.
LAST_SWEEP_DIAGNOSTICS = {}
LAST_NEWS_FILTER_STATUS = {}
LAST_DXY_CONTEXT_DIAGNOSTICS = {}
LAST_LIQUIDITY_FALLBACK_DIAGNOSTICS = {}
LAST_SIGNAL_LOG_DIAGNOSTICS = {}
LAST_STRATEGY_GATE_DIAGNOSTICS = {}
LAST_SCORING_V2_SELECTION_DIAGNOSTICS = {}
_SCORING_V2_RUNTIME_STATE: Dict[str, Dict[str, Any]] = {}
_SCORING_V2_SELECTION_LAST_BAR: Dict[str, int] = {}
_SCORING_V2_SELECTION_LAST_TIME: Dict[str, Any] = {}

_SIGNAL_DETECT_RATE_CACHE: Dict[Tuple[str, str, int], bool] = {}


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
    formed_idx: Optional[int],
    sweep_idx: Optional[int],
    sl_multiplier: float,
    atr_value: float,
    sl_atr_buffer_mult: float,
    rr_target: float,
    eql_groups: Optional[List[Dict[str, Any]]] = None,
    swings: Optional[List[Dict[str, Any]]] = None,
    liquidity_anchor_enabled: bool = False,
    liquidity_anchor_lookback_bars: int = 80,
    liquidity_cluster_tolerance: float = 0.0,
    max_anchor_distance: float = 0.0,
    min_risk_distance: float = 0.0,
) -> Optional[tuple]:
    """Build SL/TP for buy setups using sweep low + ATR buffer."""
    try:
        base_low = float(level_price)
        if sweep_idx is not None and 0 <= int(sweep_idx) < len(df):
            base_low = min(base_low, float(df['low'].iat[int(sweep_idx)]))

        anchor_low = float(base_low)
        if bool(liquidity_anchor_enabled):
            anchor_candidates: List[float] = [anchor_low]
            tol = max(0.0, float(liquidity_cluster_tolerance))
            max_dist = max(0.0, float(max_anchor_distance))

            def _within_anchor_band(v: float) -> bool:
                if max_dist <= 0:
                    return True
                return float(v) >= (float(base_low) - float(max_dist))

            sweep_i = int(sweep_idx) if sweep_idx is not None else (len(df) - 1)
            start_idx = max(0, sweep_i - max(1, int(liquidity_anchor_lookback_bars)))
            try:
                if formed_idx is not None:
                    start_idx = max(start_idx, int(formed_idx))
            except Exception:
                pass
            end_idx = min(len(df) - 1, sweep_i)

            try:
                window_low = float(df['low'].iloc[start_idx:end_idx + 1].min())
                if window_low <= (base_low + tol) and _within_anchor_band(window_low):
                    anchor_candidates.append(window_low)
            except Exception:
                pass

            for lvl in (eql_groups or []):
                try:
                    lvl_price = float(lvl.get('price'))
                except Exception:
                    continue
                if lvl_price > (base_low + tol):
                    continue
                if not _within_anchor_band(lvl_price):
                    continue
                idxs = lvl.get('indices') if isinstance(lvl, dict) else None
                in_window = False
                if isinstance(idxs, list) and idxs:
                    for idx_raw in idxs:
                        try:
                            idx_i = int(idx_raw)
                        except Exception:
                            continue
                        if start_idx <= idx_i <= end_idx:
                            in_window = True
                            break
                else:
                    in_window = True
                if in_window:
                    anchor_candidates.append(lvl_price)

            for sw in (swings or []):
                if str(sw.get('type', '')).lower() != 'low':
                    continue
                try:
                    sw_idx = int(sw.get('idx'))
                    sw_price = float(sw.get('price'))
                except Exception:
                    continue
                if not (start_idx <= sw_idx <= end_idx):
                    continue
                if sw_price <= (base_low + tol) and _within_anchor_band(sw_price):
                    anchor_candidates.append(sw_price)

            if anchor_candidates:
                anchor_low = float(min(anchor_candidates))

        atr_buffer = max(0.0, float(atr_value) * float(sl_atr_buffer_mult))
        sl = anchor_low - (atr_buffer * float(sl_multiplier))
        risk = float(entry) - float(sl)
        min_risk = max(0.0, float(min_risk_distance))
        if min_risk > 0 and risk < min_risk:
            sl = float(entry) - float(min_risk)
            risk = float(min_risk)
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
    formed_idx: Optional[int],
    sweep_idx: Optional[int],
    sl_multiplier: float,
    atr_value: float,
    sl_atr_buffer_mult: float,
    rr_target: float,
    eqh_groups: Optional[List[Dict[str, Any]]] = None,
    swings: Optional[List[Dict[str, Any]]] = None,
    liquidity_anchor_enabled: bool = False,
    liquidity_anchor_lookback_bars: int = 80,
    liquidity_cluster_tolerance: float = 0.0,
    max_anchor_distance: float = 0.0,
    min_risk_distance: float = 0.0,
) -> Optional[tuple]:
    """Build SL/TP for sell setups using sweep high + ATR buffer."""
    try:
        base_high = float(level_price)
        if sweep_idx is not None and 0 <= int(sweep_idx) < len(df):
            base_high = max(base_high, float(df['high'].iat[int(sweep_idx)]))

        anchor_high = float(base_high)
        if bool(liquidity_anchor_enabled):
            anchor_candidates: List[float] = [anchor_high]
            tol = max(0.0, float(liquidity_cluster_tolerance))
            max_dist = max(0.0, float(max_anchor_distance))

            def _within_anchor_band(v: float) -> bool:
                if max_dist <= 0:
                    return True
                return float(v) <= (float(base_high) + float(max_dist))

            sweep_i = int(sweep_idx) if sweep_idx is not None else (len(df) - 1)
            start_idx = max(0, sweep_i - max(1, int(liquidity_anchor_lookback_bars)))
            try:
                if formed_idx is not None:
                    start_idx = max(start_idx, int(formed_idx))
            except Exception:
                pass
            end_idx = min(len(df) - 1, sweep_i)

            try:
                window_high = float(df['high'].iloc[start_idx:end_idx + 1].max())
                if window_high >= (base_high - tol) and _within_anchor_band(window_high):
                    anchor_candidates.append(window_high)
            except Exception:
                pass

            for lvl in (eqh_groups or []):
                try:
                    lvl_price = float(lvl.get('price'))
                except Exception:
                    continue
                if lvl_price < (base_high - tol):
                    continue
                if not _within_anchor_band(lvl_price):
                    continue
                idxs = lvl.get('indices') if isinstance(lvl, dict) else None
                in_window = False
                if isinstance(idxs, list) and idxs:
                    for idx_raw in idxs:
                        try:
                            idx_i = int(idx_raw)
                        except Exception:
                            continue
                        if start_idx <= idx_i <= end_idx:
                            in_window = True
                            break
                else:
                    in_window = True
                if in_window:
                    anchor_candidates.append(lvl_price)

            for sw in (swings or []):
                if str(sw.get('type', '')).lower() != 'high':
                    continue
                try:
                    sw_idx = int(sw.get('idx'))
                    sw_price = float(sw.get('price'))
                except Exception:
                    continue
                if not (start_idx <= sw_idx <= end_idx):
                    continue
                if sw_price >= (base_high - tol) and _within_anchor_band(sw_price):
                    anchor_candidates.append(sw_price)

            if anchor_candidates:
                anchor_high = float(max(anchor_candidates))

        atr_buffer = max(0.0, float(atr_value) * float(sl_atr_buffer_mult))
        sl = anchor_high + (atr_buffer * float(sl_multiplier))
        risk = float(sl) - float(entry)
        min_risk = max(0.0, float(min_risk_distance))
        if min_risk > 0 and risk < min_risk:
            sl = float(entry) + float(min_risk)
            risk = float(min_risk)
        if risk <= 0:
            return None
        tp = float(entry) - (risk * float(rr_target))
        return float(sl), float(tp)
    except Exception:
        return None


def _levels_directionally_valid(direction: str, entry: float, sl: float, tp: float) -> bool:
    """Basic directional sanity check for generated SL/TP levels."""
    try:
        d = str(direction or "").strip().upper()
        e = float(entry)
        s = float(sl)
        t = float(tp)
    except (TypeError, ValueError):
        return False
    if d.startswith("B"):
        return bool(s < e < t)
    if d.startswith("S"):
        return bool(t < e < s)
    return False


def _resolve_signal_logging_settings(cfg: Dict[str, Any]) -> Dict[str, Any]:
    logging_cfg = cfg.get('logging', {}) if isinstance(cfg, dict) else {}
    return {
        'enabled': bool(logging_cfg.get('signal_detect_log_enabled', False)),
        'level': level_from_name(logging_cfg.get('signal_detect_log_min_level', 'DEBUG'), default=logging.DEBUG),
        'rate_limit_per_bar': bool(logging_cfg.get('signal_detect_rate_limit_per_bar', True)),
        'include_features': bool(logging_cfg.get('signal_detect_include_features', True)),
        'log_even_if_rejected': bool(logging_cfg.get('signal_detect_log_even_if_rejected', True)),
    }


def _row_state(df: pd.DataFrame, idx: Optional[int], col: str, default: str = "NA") -> str:
    if idx is None or idx < 0 or idx >= len(df):
        return str(default)
    if col not in df.columns:
        return str(default)
    try:
        raw = str(df[col].iat[int(idx)]).strip().upper()
        return raw if raw else str(default)
    except Exception:
        return str(default)


def _row_time(df: pd.DataFrame, idx: Optional[int]) -> str:
    if idx is None or idx < 0 or idx >= len(df):
        return ""
    if 'time' not in df.columns:
        return ""
    try:
        return str(df['time'].iat[int(idx)])
    except Exception:
        return ""


def _row_timestamp(df: pd.DataFrame, idx: Optional[int]) -> Optional[Any]:
    if idx is None or idx < 0 or idx >= len(df):
        return None
    if 'time' not in df.columns:
        return None
    try:
        ts = pd.to_datetime(df['time'].iat[int(idx)], utc=True, errors='coerce')
    except Exception:
        return None
    return ts if pd.notna(ts) else None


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
    global LAST_SCORING_V2_SELECTION_DIAGNOSTICS
    LAST_SCORING_V2_SELECTION_DIAGNOSTICS = {
        'symbol': symbol,
        'enabled': False,
        'scope': 'PER_SYMBOL',
        'top_n': 1,
        'shadow_mode': False,
        'production_enabled_effective': False,
        'fallback_triggered': False,
        'v2_error_count': 0,
        'monitoring_enabled': True,
        'rollout_guard_enabled': False,
        'rollout_guard_forced_shadow': False,
        'rollout_guard_reason': 'OFF',
        'rollout_cycles': 0,
        'rollout_v2_selected': 0,
        'rollout_fallback_count': 0,
        'candidate_count': 0,
        'post_min_filter_count': 0,
        'selected_count': 0,
        'execution_selected_count': 0,
        'legacy_accept_count': 0,
        'v2_selected_count': 0,
        'monitoring': {
            'total_candidates': 0,
            'legacy_accept_count': 0,
            'v2_selected_count': 0,
            'shadow_mode': False,
            'production_enabled_effective': False,
            'fallback_triggered': False,
            'v2_error_count': 0,
            'rollout_guard_enabled': False,
            'rollout_guard_forced_shadow': False,
            'rollout_guard_reason': 'OFF',
            'rollout_cycles': 0,
            'rollout_v2_selected': 0,
            'rollout_fallback_count': 0,
        },
        'rows': [],
    }
    global LAST_STRATEGY_GATE_DIAGNOSTICS
    LAST_STRATEGY_GATE_DIAGNOSTICS = {
        'symbol': symbol,
        'local_structure_gate_enabled': True,
        'local_structure_gate_skip_when_mtf_enabled': False,
        'local_structure_gate_applied': True,
        'local_structure_gate_bypassed_due_to_mtf': False,
        'local_score_gate_skip_when_context_available': False,
        'local_score_soft_pass_max_gap': 100.0,
        'local_score_soft_pass_min_context_final_score': 0.0,
        'local_score_soft_pass_require_context_allowed': True,
        'local_score_dynamic_threshold_enabled': False,
        'local_score_threshold_base': 70,
        'local_score_threshold_effective': 70,
        'local_score_threshold_adjust': 0,
        'local_score_threshold_regime': 'NORMAL',
        'local_score_gate_soft_pass_count': 0,
        'local_score_gate_reject_count': 0,
        'local_score_gate_soft_gap_block_count': 0,
        'local_score_gate_soft_context_block_count': 0,
        'buy_rehab_enabled': False,
        'buy_rehab_reject_count': 0,
        'buy_rehab_reasons': {},
    }
    if df is None or df.empty:
        return signals

    try:
        cfg = config.load() or {}
        strategy_cfg = cfg.get('strategy', {}) if isinstance(cfg, dict) else {}
    except Exception as exc:
        record_exception(
            "signal_layers.signal_generator.generate_signals",
            operation="config.load",
            logger=logging.getLogger(__name__),
            symbol=str(symbol or ""),
            recoverable=True,
            exc=exc,
        )
        return signals

    # SELL gate is explicit and independent from mtf_enabled.
    sell_enabled = bool(strategy_cfg.get('sell_signals_enabled', False))
    local_structure_gate_enabled = bool(strategy_cfg.get('local_structure_gate_enabled', True))
    local_structure_gate_skip_when_mtf_enabled = bool(
        strategy_cfg.get('local_structure_gate_skip_when_mtf_enabled', False)
    )
    local_score_gate_skip_when_context_available = bool(
        strategy_cfg.get('local_score_gate_skip_when_context_available', False)
    )
    try:
        local_score_soft_pass_max_gap = max(0.0, float(strategy_cfg.get('local_score_soft_pass_max_gap', 100.0)))
    except (TypeError, ValueError):
        local_score_soft_pass_max_gap = 100.0
    try:
        local_score_soft_pass_min_context_final_score = max(
            0.0,
            min(100.0, float(strategy_cfg.get('local_score_soft_pass_min_context_final_score', 0.0))),
        )
    except (TypeError, ValueError):
        local_score_soft_pass_min_context_final_score = 0.0
    local_score_soft_pass_require_context_allowed = bool(
        strategy_cfg.get('local_score_soft_pass_require_context_allowed', True)
    )
    local_score_dynamic_threshold_enabled = bool(
        strategy_cfg.get('local_score_dynamic_threshold_enabled', False)
    )
    try:
        local_score_threshold_adjust_quiet = int(strategy_cfg.get('local_score_threshold_adjust_quiet', 0))
    except (TypeError, ValueError):
        local_score_threshold_adjust_quiet = 0
    try:
        local_score_threshold_adjust_normal = int(strategy_cfg.get('local_score_threshold_adjust_normal', 0))
    except (TypeError, ValueError):
        local_score_threshold_adjust_normal = 0
    try:
        local_score_threshold_adjust_volatile = int(strategy_cfg.get('local_score_threshold_adjust_volatile', 0))
    except (TypeError, ValueError):
        local_score_threshold_adjust_volatile = 0
    try:
        local_score_threshold_adjust_extreme = int(strategy_cfg.get('local_score_threshold_adjust_extreme', 0))
    except (TypeError, ValueError):
        local_score_threshold_adjust_extreme = 0
    buy_rehab_enabled = bool(strategy_cfg.get('buy_rehab_enabled', False))
    buy_rehab_require_local_bullish_state = bool(
        strategy_cfg.get('buy_rehab_require_local_bullish_state', True)
    )
    buy_rehab_require_volume_confirmation = bool(
        strategy_cfg.get('buy_rehab_require_volume_confirmation', False)
    )
    buy_rehab_require_displacement = bool(
        strategy_cfg.get('buy_rehab_require_displacement', False)
    )
    try:
        buy_rehab_min_displacement_ratio = max(
            0.0,
            float(strategy_cfg.get('buy_rehab_min_displacement_ratio', 0.0)),
        )
    except (TypeError, ValueError):
        buy_rehab_min_displacement_ratio = 0.0
    try:
        buy_rehab_min_context_score = max(
            0.0,
            min(100.0, float(strategy_cfg.get('buy_rehab_min_context_score', 0.0))),
        )
    except (TypeError, ValueError):
        buy_rehab_min_context_score = 0.0
    mtf_enabled_cfg = bool(strategy_cfg.get('mtf_enabled', False))
    local_structure_gate_applied = bool(
        local_structure_gate_enabled and not (local_structure_gate_skip_when_mtf_enabled and mtf_enabled_cfg)
    )
    local_structure_gate_bypassed_due_to_mtf = bool(
        local_structure_gate_enabled and local_structure_gate_skip_when_mtf_enabled and mtf_enabled_cfg
    )
    LAST_STRATEGY_GATE_DIAGNOSTICS = {
        'symbol': symbol,
        'time_filter_enabled': bool(strategy_cfg.get('time_filter_enabled', True)),
        'sweep_freshness_enforced': bool(strategy_cfg.get('sweep_freshness_enforced', True)),
        'volume_confirmation_scoring_enabled': bool(strategy_cfg.get('volume_confirmation_scoring_enabled', True)),
        'displacement_scoring_enabled': bool(strategy_cfg.get('displacement_scoring_enabled', True)),
        'divergence_scoring_enabled': bool(strategy_cfg.get('divergence_scoring_enabled', True)),
        'inducement_scoring_enabled': bool(strategy_cfg.get('inducement_scoring_enabled', True)),
        'fvg_confluence_enabled': bool(strategy_cfg.get('fvg_confluence_enabled', True)),
        'context_scoring_enabled': bool(strategy_cfg.get('context_scoring_enabled', True)),
        'local_structure_gate_enabled': bool(local_structure_gate_enabled),
        'local_structure_gate_skip_when_mtf_enabled': bool(local_structure_gate_skip_when_mtf_enabled),
        'local_structure_gate_applied': bool(local_structure_gate_applied),
        'local_structure_gate_bypassed_due_to_mtf': bool(local_structure_gate_bypassed_due_to_mtf),
        'local_score_gate_skip_when_context_available': bool(local_score_gate_skip_when_context_available),
        'local_score_soft_pass_max_gap': float(local_score_soft_pass_max_gap),
        'local_score_soft_pass_min_context_final_score': float(local_score_soft_pass_min_context_final_score),
        'local_score_soft_pass_require_context_allowed': bool(local_score_soft_pass_require_context_allowed),
        'local_score_dynamic_threshold_enabled': bool(local_score_dynamic_threshold_enabled),
        'local_score_threshold_base': 70,
        'local_score_threshold_effective': 70,
        'local_score_threshold_adjust': 0,
        'local_score_threshold_regime': 'NORMAL',
        'local_score_gate_soft_pass_count': 0,
        'local_score_gate_reject_count': 0,
        'local_score_gate_soft_gap_block_count': 0,
        'local_score_gate_soft_context_block_count': 0,
        'buy_rehab_enabled': bool(buy_rehab_enabled),
        'buy_rehab_reject_count': 0,
        'buy_rehab_reasons': {},
    }

    def _bump_buy_rehab_reason(reason_code: str) -> None:
        LAST_STRATEGY_GATE_DIAGNOSTICS['buy_rehab_reject_count'] = int(
            LAST_STRATEGY_GATE_DIAGNOSTICS.get('buy_rehab_reject_count', 0)
        ) + 1
        hist = LAST_STRATEGY_GATE_DIAGNOSTICS.get('buy_rehab_reasons', {})
        r = str(reason_code or 'BUY_REHAB_UNKNOWN')
        hist[r] = int(hist.get(r, 0)) + 1
        LAST_STRATEGY_GATE_DIAGNOSTICS['buy_rehab_reasons'] = hist
    signal_log_cfg = _resolve_signal_logging_settings(cfg if isinstance(cfg, dict) else {})
    signal_log_diag = {
        'symbol': symbol,
        'detected_count': 0,
        'accepted_count': 0,
        'rejected_count': 0,
        'rate_limited_count': 0,
        'reject_reasons': {},
    }
    if bool(signal_log_cfg.get('enabled', False)):
        install_signal_console_coloring()

    entry_tf_label = str(strategy_cfg.get('entry_tf', strategy_cfg.get('trend_tf', 'H4'))).upper()
    log_level = int(signal_log_cfg.get('level', logging.DEBUG))

    def _bump_log_reject_reason(reason: str) -> None:
        rkey = str(reason or 'UNKNOWN')
        hist = signal_log_diag.get('reject_reasons', {})
        hist[rkey] = int(hist.get(rkey, 0)) + 1
        signal_log_diag['reject_reasons'] = hist

    def _emit_signal_log(
        event: str,
        direction: str,
        *,
        bar_idx: Optional[int],
        raw_score: Optional[float] = None,
        entry: Optional[float] = None,
        sl: Optional[float] = None,
        tp: Optional[float] = None,
        reason: Optional[str] = None,
        rejected_candidate: bool = False,
        sweep_candidate: Optional[Dict[str, Any]] = None,
    ) -> None:
        if not bool(signal_log_cfg.get('enabled', False)):
            return

        event_key = str(event or '').upper()
        dir_key = 'BUY' if str(direction).upper().startswith('B') else 'SELL'
        idx_i = int(bar_idx) if bar_idx is not None else -1

        if event_key == 'SIGNAL_DETECTED' and rejected_candidate and not bool(signal_log_cfg.get('log_even_if_rejected', True)):
            return
        if event_key == 'SIGNAL_DETECTED' and bool(signal_log_cfg.get('rate_limit_per_bar', True)) and idx_i >= 0:
            key = (str(symbol).upper(), dir_key, idx_i)
            if key in _SIGNAL_DETECT_RATE_CACHE:
                signal_log_diag['rate_limited_count'] = int(signal_log_diag.get('rate_limited_count', 0)) + 1
                return
            _SIGNAL_DETECT_RATE_CACHE[key] = True
            if len(_SIGNAL_DETECT_RATE_CACHE) > 200000:
                _SIGNAL_DETECT_RATE_CACHE.clear()

        trend_state = _row_state(df, idx_i if idx_i >= 0 else None, 'trend_state', default='NA')
        confirm_state = _row_state(df, idx_i if idx_i >= 0 else None, 'confirm_state', default='NA')
        ts = _row_time(df, idx_i if idx_i >= 0 else None)

        fields = [
            f'event={event_key}',
            f'symbol={symbol}',
            f'direction={dir_key}',
            f'tf={entry_tf_label}',
            f'bar_idx={idx_i if idx_i >= 0 else "NA"}',
            f'time={ts or "NA"}',
            f'trend_state={trend_state}',
            f'confirm_state={confirm_state}',
        ]
        if entry is not None:
            fields.append(f'entry={float(entry):.5f}')
        if sl is not None:
            fields.append(f'sl={float(sl):.5f}')
        if tp is not None:
            fields.append(f'tp={float(tp):.5f}')
        if raw_score is not None:
            fields.append(f'raw_score={float(raw_score):.2f}')
        if reason:
            fields.append(f'reason={str(reason)}')

        if bool(signal_log_cfg.get('include_features', True)) and isinstance(sweep_candidate, dict):
            src = sweep_candidate.get('source', 'NA')
            fields.append(f'sweep_src={src}')
            fields.append(f'sweep_idx={sweep_candidate.get("sweep_idx", "NA")}')
            fields.append(f'return_idx={sweep_candidate.get("return_idx", "NA")}')
            fields.append(f'dist={float(sweep_candidate.get("distance_to_level", 0.0) or 0.0):.6f}')
            fields.append(f'vol_ok={bool(sweep_candidate.get("volume_confirmed", False))}')
            fields.append(f'div={bool(sweep_candidate.get("divergence", False))}')

        emit_signal_event(
            logging.getLogger(__name__),
            level=log_level,
            event=event_key,
            symbol=symbol,
            direction=dir_key,
            message=' | '.join(fields),
            extra={
                'signal_bar_index': idx_i,
                'signal_reason': str(reason or ''),
                'signal_tf': entry_tf_label,
            },
        )

        if event_key == 'SIGNAL_DETECTED':
            signal_log_diag['detected_count'] = int(signal_log_diag.get('detected_count', 0)) + 1
        elif event_key == 'SIGNAL_ACCEPTED':
            signal_log_diag['accepted_count'] = int(signal_log_diag.get('accepted_count', 0)) + 1
        elif event_key == 'SIGNAL_REJECTED':
            signal_log_diag['rejected_count'] = int(signal_log_diag.get('rejected_count', 0)) + 1
            _bump_log_reject_reason(str(reason or 'UNKNOWN'))

    def _compute_scoring_v2(
        direction: str,
        decision_idx: int,
        feature_inputs: Dict[str, Any],
    ) -> Optional[ScoringV2Breakdown]:
        try:
            state_raw = str(struct.get('state', 'neutral')).strip().upper()
        except Exception:
            state_raw = "NEUTRAL"
        if state_raw == "BULLISH":
            structure_state = "BULLISH"
        elif state_raw == "BEARISH":
            structure_state = "BEARISH"
        else:
            structure_state = "NEUTRAL"
        payload = dict(feature_inputs or {})
        payload["structure_state"] = structure_state
        payload["trend_state"] = _row_state(df, decision_idx, "trend_state", default="NA")
        payload["confirm_state"] = _row_state(df, decision_idx, "confirm_state", default="NA")
        try:
            return build_scoring_v2_breakdown(
                symbol=symbol,
                direction=direction,
                feature_inputs=payload,
                df_entry=df,
                decision_idx=decision_idx,
                cfg=cfg if isinstance(cfg, dict) else {},
            )
        except Exception:
            logging.exception('[%s] [SCORING_V2] failed to build breakdown', symbol)
            return None

    def _safe_float(value: Any, default: float) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return float(default)

    def _safe_int(value: Any, default: int) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return int(default)

    rr_target = _safe_float(strategy_cfg.get('rr_target', 2.0), 2.0)
    sl_atr_buffer_mult = _safe_float(strategy_cfg.get('sl_atr_buffer_mult', 0.2), 0.2)
    sl_liquidity_anchor_enabled = bool(strategy_cfg.get('sl_liquidity_anchor_enabled', True))
    sl_liquidity_anchor_lookback_bars = max(10, _safe_int(strategy_cfg.get('sl_liquidity_anchor_lookback_bars', 80), 80))
    sl_liquidity_cluster_atr_mult = max(0.0, _safe_float(strategy_cfg.get('sl_liquidity_cluster_atr_mult', 0.15), 0.15))
    sl_liquidity_anchor_max_atr_distance = max(
        0.0,
        _safe_float(strategy_cfg.get('sl_liquidity_anchor_max_atr_distance', 0.0), 0.0),
    )
    sl_min_distance_atr_mult = max(0.0, _safe_float(strategy_cfg.get('sl_min_distance_atr_mult', 0.0), 0.0))
    atr_window = _safe_int(strategy_cfg.get('atr_window', 14), 14)
    sweep_anchor_lookback = max(20, _safe_int(strategy_cfg.get('sweep_anchor_lookback_bars', 60), 60))
    sweep_max_candidates = max(1, _safe_int(strategy_cfg.get('sweep_max_candidates', 8), 8))
    sweep_signal_max_age = max(1, _safe_int(strategy_cfg.get('sweep_signal_max_age_bars', 3), 3))
    time_filter_enabled = bool(strategy_cfg.get('time_filter_enabled', True))
    volume_scoring_enabled = bool(strategy_cfg.get('volume_confirmation_scoring_enabled', True))
    displacement_scoring_enabled = bool(strategy_cfg.get('displacement_scoring_enabled', True))
    divergence_scoring_enabled = bool(strategy_cfg.get('divergence_scoring_enabled', True))
    inducement_scoring_enabled = bool(strategy_cfg.get('inducement_scoring_enabled', True))
    fvg_confluence_enabled = bool(strategy_cfg.get('fvg_confluence_enabled', True))
    context_scoring_enabled = bool(strategy_cfg.get('context_scoring_enabled', True))
    sweep_freshness_enforced = bool(strategy_cfg.get('sweep_freshness_enforced', True))
    liquidity_fallback_mode = str(strategy_cfg.get('liquidity_fallback_mode', 'CONSERVATIVE')).strip().upper()
    if liquidity_fallback_mode not in ('LEGACY', 'OFF', 'CONSERVATIVE'):
        liquidity_fallback_mode = 'CONSERVATIVE'
    score_threshold_source = strategy_cfg.get('score_threshold_runtime_override', None)
    if score_threshold_source is None:
        score_threshold_source = strategy_cfg.get('score_threshold', 70)
    score_threshold_base = _safe_int(score_threshold_source, 70)
    score_threshold_base = max(0, min(100, score_threshold_base))
    score_threshold_effective = int(score_threshold_base)
    news_filter_enabled = bool(strategy_cfg.get('news_filter_enabled', True))
    news_filter_fail_mode = str(strategy_cfg.get('news_filter_fail_mode', 'ALLOW')).strip().upper()
    if news_filter_fail_mode not in ('ALLOW', 'BLOCK'):
        news_filter_fail_mode = 'ALLOW'
    news_window_minutes = max(1, _safe_int(strategy_cfg.get('news_filter_window_minutes', 30), 30))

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
        has_inducement = bool(inducements) if bool(inducement_scoring_enabled) else True
        if bool(fvg_confluence_enabled):
            if side_norm == 'BUY':
                has_directional_fvg = any(str(f.get('type', '')).lower() == 'bullish' for f in fvg)
            else:
                has_directional_fvg = any(str(f.get('type', '')).lower() == 'bearish' for f in fvg)
        else:
            has_directional_fvg = True
        return bool(has_inducement and has_directional_fvg)

    def _compute_context(
        side: str,
        technical_score: float,
        inducement_swept: bool,
        factor_scores: Dict[str, float],
        *,
        op_name: str,
    ) -> Tuple[Optional[dict], float]:
        if not bool(context_scoring_enabled):
            return None, 1.0
        sl_buffer_multiplier = 1.0
        try:
            ctx = apply_contextual_scoring(
                technical_score,
                symbol,
                str(side).lower(),
                vol_info=vol_info,
                inducement_swept=inducement_swept,
                factor_scores=factor_scores,
            )
            _capture_dxy_context(ctx)
            sl_buffer_multiplier = float(ctx.get('sl_buffer_multiplier', 1.0) or 1.0)
            logging.info(
                '[%s] [AI] Contextual Scoring: final_score=%s, sl_multiplier=%.2f, allowed=%s',
                symbol,
                ctx.get('final_score'),
                sl_buffer_multiplier,
                ctx.get('allowed'),
            )
            return ctx, sl_buffer_multiplier
        except Exception as exc:
            record_exception(
                "signal_layers.signal_generator.generate_signals",
                operation=op_name,
                logger=logging.getLogger(__name__),
                symbol=str(symbol or ""),
                recoverable=True,
                exc=exc,
            )
            return None, 1.0

    def _build_buy_fallback_levels() -> List[dict]:
        out: List[dict] = []
        for i in range(max(0, len(df) - 8), len(df)):
            try:
                lvl = float(df['low'].iat[i])
            except (TypeError, ValueError, KeyError, IndexError):
                continue
            out.append({'indices': [i], 'price': lvl * 1.01})
        return out

    def _build_sell_fallback_levels() -> List[dict]:
        out: List[dict] = []
        for i in range(max(0, len(df) - 8), len(df)):
            try:
                lvl = float(df['high'].iat[i])
            except (TypeError, ValueError, KeyError, IndexError):
                continue
            out.append({'indices': [i], 'price': lvl * 0.99})
        return out

    # News filter with explicit fail-mode behavior.
    if not bool(news_filter_enabled):
        news_status = {
            'blocked': False,
            'unavailable': False,
            'reason': NEWS_FILTER_REASON_DISABLED,
            'fail_mode': news_filter_fail_mode,
            'enabled': False,
            'window_minutes': news_window_minutes,
            'cache_hit': False,
            'cache_miss': False,
            'fetch_failure': False,
            'cache_age_seconds': None,
            'cache_ttl_seconds': None,
            'disabled': True,
        }
    else:
        try:
            news_status = evaluate_news_filter(
                symbol=symbol,
                window_minutes=news_window_minutes,
                enabled=True,
                fail_mode=news_filter_fail_mode,
            )
        except Exception as exc:
            record_exception(
                "signal_layers.signal_generator.generate_signals",
                operation="evaluate_news_filter",
                logger=logging.getLogger(__name__),
                symbol=str(symbol or ""),
                recoverable=True,
                exc=exc,
            )
            news_status = {
                'blocked': bool(news_filter_fail_mode == 'BLOCK'),
                'unavailable': True,
                'reason': 'NEWS_FILTER_EXCEPTION',
                'fail_mode': news_filter_fail_mode,
                'enabled': True,
                'window_minutes': news_window_minutes,
                'cache_hit': False,
                'cache_miss': True,
                'fetch_failure': True,
                'cache_age_seconds': None,
                'cache_ttl_seconds': None,
            }
    LAST_NEWS_FILTER_STATUS = {'symbol': symbol, **dict(news_status or {})}
    if bool(news_status.get('enabled', True)) and bool(news_status.get('unavailable', False)):
        logging.warning(
            '[%s] News filter unavailable: fail_mode=%s reason=%s',
            symbol,
            news_status.get('fail_mode'),
            news_status.get('reason'),
        )
    if bool(news_status.get('enabled', True)) and bool(news_status.get('blocked', False)):
        logging.info(
            '[%s] Blocking signals due to news filter (reason=%s, fail_mode=%s)',
            symbol,
            news_status.get('reason'),
            news_status.get('fail_mode'),
        )
        return signals

    # time filter (can be overridden by trading_sessions.ignore_time_filters)
    if bool(time_filter_enabled):
        decision_now = _row_timestamp(df, len(df) - 1)
        try:
            allowed_now = is_trading_allowed(
                now=(decision_now.to_pydatetime() if decision_now is not None else None),
                symbol=symbol,
                cfg=cfg,
            )
        except TypeError:
            # Backward-compatible fallback for tests/patches that monkeypatch without kwargs.
            try:
                allowed_now = is_trading_allowed(now=(decision_now.to_pydatetime() if decision_now is not None else None))
            except TypeError:
                allowed_now = is_trading_allowed()
        except Exception as exc:
            record_exception(
                "signal_layers.signal_generator.generate_signals",
                operation="time_filter_check",
                logger=logging.getLogger(__name__),
                symbol=str(symbol or ""),
                recoverable=True,
                exc=exc,
            )
            return signals
        if not allowed_now:
            logging.info('[%s] Outside trading sessions; skipping signal generation', symbol)
            return signals
    else:
        logging.info('[%s] Time filter disabled by config; continuing signal scan', symbol)

    trend_state_available = bool('trend_state' in df.columns)
    latest_trend_state = _row_state(df, len(df) - 1, 'trend_state', default='NEUTRAL')
    buy_allowed_by_mtf = True
    sell_allowed_by_mtf = bool(sell_enabled)
    mtf_pre_gate_active = bool(mtf_enabled_cfg and trend_state_available)
    if mtf_pre_gate_active:
        if latest_trend_state == 'BULLISH':
            sell_allowed_by_mtf = False
        elif latest_trend_state == 'BEARISH':
            buy_allowed_by_mtf = False
        else:
            buy_allowed_by_mtf = False
            sell_allowed_by_mtf = False
        logging.info(
            '[%s] [MTF PRE-GATE] trend_state=%s buy_allowed=%s sell_allowed=%s',
            symbol,
            latest_trend_state,
            buy_allowed_by_mtf,
            sell_allowed_by_mtf,
        )
        if not buy_allowed_by_mtf and not sell_allowed_by_mtf:
            logging.info('[%s] [MTF PRE-GATE] No allowed direction on current entry bar; skipping analysis', symbol)
            return signals
    elif bool(mtf_enabled_cfg):
        logging.info('[%s] [MTF PRE-GATE] trend_state column missing; skipping pre-gate and using downstream MTF filter', symbol)

    try:
        swings = identify_swings(df)
        struct = detect_structure(df, swings)
    except Exception as exc:
        record_exception(
            "signal_layers.signal_generator.generate_signals",
            operation="structure_analysis",
            logger=logging.getLogger(__name__),
            symbol=str(symbol or ""),
            recoverable=True,
            exc=exc,
        )
        return signals

    # BUY gating only; do not early-return so SELL path can run when enabled.
    buy_state_ok = bool(buy_allowed_by_mtf)
    if not buy_state_ok and mtf_pre_gate_active:
        logging.info('[%s] [MTF PRE-GATE] BUY path skipped on current entry bar', symbol)
    if local_structure_gate_applied:
        if struct.get('state') != 'bullish':
            highs_before_last = [s['price'] for s in swings if s.get('type') == 'high' and s.get('idx', 0) < (len(df) - 1)]
            try:
                final_close = float(df['close'].iat[-1])
            except (TypeError, ValueError, KeyError, IndexError):
                final_close = None
            if not highs_before_last or final_close is None or final_close <= max(highs_before_last):
                logging.info('[%s] Market not bullish (%s) and no final-break detected; skipping buy candidate', symbol, struct.get('state'))
                buy_state_ok = False
    elif struct.get('state') != 'bullish':
        logging.info(
            '[%s] Local structure gate bypassed (mtf=%s); continuing BUY scan despite local state=%s',
            symbol,
            str(mtf_enabled_cfg),
            struct.get('state'),
        )

    # Volatility info (used to adjust required thresholds / SL buffers)
    try:
        vol_info = analyze_volatility(df)
    except Exception as exc:
        record_exception(
            "signal_layers.signal_generator.generate_signals",
            operation="analyze_volatility",
            logger=logging.getLogger(__name__),
            symbol=str(symbol or ""),
            recoverable=True,
            exc=exc,
        )
        vol_info = None
    atr_for_levels = 0.0
    try:
        if isinstance(vol_info, dict):
            atr_for_levels = float(vol_info.get('atr', 0.0) or 0.0)
    except (TypeError, ValueError):
        atr_for_levels = 0.0
    if atr_for_levels <= 0:
        atr_for_levels = _atr_from_df(df, period=atr_window)
    liquidity_cluster_tolerance = float(atr_for_levels * sl_liquidity_cluster_atr_mult) if atr_for_levels > 0 else 0.0
    liquidity_anchor_max_distance = (
        float(atr_for_levels * sl_liquidity_anchor_max_atr_distance)
        if atr_for_levels > 0 and sl_liquidity_anchor_max_atr_distance > 0
        else 0.0
    )
    min_risk_distance = float(atr_for_levels * sl_min_distance_atr_mult) if atr_for_levels > 0 else 0.0
    logging.info('[%s] [SCAN] Volatility Regime: %s', symbol, vol_info.get('regime', 'UNKNOWN') if vol_info else 'UNKNOWN')
    regime_for_threshold = str((vol_info or {}).get('regime', 'NORMAL')).strip().upper() if isinstance(vol_info, dict) else 'NORMAL'
    threshold_adjust_map = {
        'QUIET': int(local_score_threshold_adjust_quiet),
        'NORMAL': int(local_score_threshold_adjust_normal),
        'VOLATILE': int(local_score_threshold_adjust_volatile),
        'EXTREME': int(local_score_threshold_adjust_extreme),
    }
    threshold_adjust = int(threshold_adjust_map.get(regime_for_threshold, local_score_threshold_adjust_normal))
    if local_score_dynamic_threshold_enabled:
        score_threshold_effective = int(max(0, min(100, int(score_threshold_base) + int(threshold_adjust))))
    else:
        score_threshold_effective = int(score_threshold_base)
        threshold_adjust = 0
    LAST_STRATEGY_GATE_DIAGNOSTICS['local_score_dynamic_threshold_enabled'] = bool(local_score_dynamic_threshold_enabled)
    LAST_STRATEGY_GATE_DIAGNOSTICS['local_score_threshold_base'] = int(score_threshold_base)
    LAST_STRATEGY_GATE_DIAGNOSTICS['local_score_threshold_effective'] = int(score_threshold_effective)
    LAST_STRATEGY_GATE_DIAGNOSTICS['local_score_threshold_adjust'] = int(threshold_adjust)
    LAST_STRATEGY_GATE_DIAGNOSTICS['local_score_threshold_regime'] = str(regime_for_threshold)
    logging.info(
        '[%s] [SCORE] Local threshold base=%d effective=%d regime=%s adjust=%+d dynamic=%s',
        symbol,
        int(score_threshold_base),
        int(score_threshold_effective),
        str(regime_for_threshold),
        int(threshold_adjust),
        str(local_score_dynamic_threshold_enabled),
    )

    # find equal levels
    try:
        eq = find_equal_levels(df, swings)
    except Exception as exc:
        record_exception(
            "signal_layers.signal_generator.generate_signals",
            operation="find_equal_levels",
            logger=logging.getLogger(__name__),
            symbol=str(symbol or ""),
            recoverable=True,
            exc=exc,
        )
        return signals
    eqhs = eq.get('eqh', [])
    eqls = eq.get('eql', [])
    inducements = eq.get('inducements', [])
    logging.info('[%s] [SCAN] Found %d EQH, %d EQL, %d Inducements', symbol, len(eqhs), len(eqls), len(inducements))

    # detect FVGs once for confluence checks
    if bool(fvg_confluence_enabled):
        try:
            liq_prices = [g.get('price') for g in (eqhs + eqls) if g.get('price') is not None]
            fvg = gap_engine.rank_fvgs(gap_engine.detect_fvg(df), liquidity_levels=liq_prices)
        except Exception as exc:
            record_exception(
                "signal_layers.signal_generator.generate_signals",
                operation="fvg_detection_and_ranking",
                logger=logging.getLogger(__name__),
                symbol=str(symbol or ""),
                recoverable=True,
                exc=exc,
            )
            fvg = []
    else:
        fvg = []
    logging.info('[%s] [SCAN] Detected %d FVGs (enabled=%s)', symbol, len(fvg), str(bool(fvg_confluence_enabled)))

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
    except (TypeError, ValueError, AttributeError):
        sweep_tol = 0.0
    if sweep_tol <= 0:
        sweep_tol = max(1e-8, float(atr_for_levels) * 0.05) if atr_for_levels > 0 else 1e-8

    if buy_state_ok:
        buy_scan = collect_sweep_candidates(
            df,
            direction='bearish',
            level_groups=buy_level_candidates,
            swings=swings,
            tolerance=sweep_tol,
            lookback_bars=sweep_anchor_lookback,
            max_candidates=sweep_max_candidates,
            decision_min_idx=(max(0, len(df) - int(sweep_signal_max_age)) if bool(sweep_freshness_enforced) else None),
            sweep_func=check_liquidity_sweep,
        )
    else:
        buy_scan = {
            'candidates': [],
            'counters': {
                'anchors_total': 0,
                'anchors_from_eq': 0,
                'anchors_from_swings': 0,
                'sweep_candidates_found': 0,
            },
            'rejected_reasons': {'BUY_DISABLED_BY_PRE_GATE': 1},
        }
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
        if bool(sweep_freshness_enforced) and decision_idx < (len(df) - int(sweep_signal_max_age)):
            _emit_signal_log(
                'SIGNAL_DETECTED',
                'BUY',
                bar_idx=decision_idx,
                reason='STALE_SWEEP_CANDIDATE',
                rejected_candidate=True,
                sweep_candidate=cand,
            )
            _emit_signal_log(
                'SIGNAL_REJECTED',
                'BUY',
                bar_idx=decision_idx,
                reason='STALE_SWEEP_CANDIDATE',
                rejected_candidate=True,
                sweep_candidate=cand,
            )
            _bump_side_reason('buy', 'STALE_SWEEP_CANDIDATE')
            continue
        candidate_trend_state = latest_trend_state
        if mtf_pre_gate_active:
            candidate_trend_state = _row_state(df, decision_idx, 'trend_state', default=latest_trend_state)
            if candidate_trend_state != 'BULLISH':
                reject_reason = 'MTF_TREND_NEUTRAL_PRE_GATE' if candidate_trend_state == 'NEUTRAL' else 'MTF_DIRECTION_PRE_GATE_FAIL'
                _emit_signal_log(
                    'SIGNAL_DETECTED',
                    'BUY',
                    bar_idx=decision_idx,
                    reason=reject_reason,
                    rejected_candidate=True,
                    sweep_candidate=cand,
                )
                _emit_signal_log(
                    'SIGNAL_REJECTED',
                    'BUY',
                    bar_idx=decision_idx,
                    reason=reject_reason,
                    rejected_candidate=True,
                    sweep_candidate=cand,
                )
                _bump_side_reason('buy', reject_reason)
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
        volume_confirmed = bool(sweep_check['volume_confirmed'])
        if bool(volume_scoring_enabled) and volume_confirmed:
            score += 20
            logging.info('[%s] [SCORE] Volume confirmed: +20pt (total: %d)', symbol, score)

        vel = calculate_displacement_velocity(df, sweep_idx, return_idx=sweep_check.get('return_idx', None))
        displacement_detected = bool(vel.get('displacement'))
        displacement_ratio = _safe_float(vel.get('ratio', 0.0), 0.0)
        if bool(displacement_scoring_enabled) and displacement_detected:
            score += 25
            logging.info('[%s] [SCORE] Displacement velocity detected: +25pt (total: %d)', symbol, score)

        fvg_overlap = bool(fvg_confluence_enabled) and any(
            f.get('type') == 'bullish'
            and (f.get('from_idx') is not None and f.get('to_idx') is not None and f.get('from_idx') < anchor_idx < f.get('to_idx'))
            for f in fvg
        )
        if fvg_overlap:
            score += 15
            logging.info('[%s] [SCORE] FVG overlap: +15pt (total: %d)', symbol, score)
        divergence = bool(sweep_check.get('divergence'))
        divergence_score = float(sweep_check.get('divergence_score', 0.0) or 0.0)
        if bool(divergence_scoring_enabled) and divergence:
            score += 5
            logging.info('[%s] [SCORE] Volume-Price divergence: +5pt (total: %d)', symbol, score)

        inducement_swept = False
        if bool(inducement_scoring_enabled):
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

        entry_for_log = float(df['close'].iat[sweep_check['return_idx']]) if sweep_check['return_idx'] is not None else float(df['close'].iat[-1])
        entry = float(entry_for_log)
        factor_scores = {
            'trend': 100.0 if struct.get('state') == 'bullish' else 50.0,
            'volume': 100.0 if sweep_check.get('volume_confirmed') else 50.0,
            'liquidity': float(min(100.0, max(0.0, score))),
        }
        score_below_threshold = score < score_threshold_effective
        score_gap = float(score_threshold_effective - score) if score_below_threshold else 0.0
        ctx = None
        sl_buffer_multiplier = 1.0
        local_score_gate_bypass = False
        soft_gap_blocked = False
        soft_context_blocked = False
        if score_below_threshold and local_score_gate_skip_when_context_available and bool(context_scoring_enabled):
            if score_gap > float(local_score_soft_pass_max_gap):
                soft_gap_blocked = True
            else:
                ctx, sl_buffer_multiplier = _compute_context(
                    'buy',
                    float(score),
                    bool(inducement_swept),
                    factor_scores,
                    op_name="apply_contextual_scoring_buy_soft_gate",
                )
                if ctx is not None:
                    ctx_allowed = bool(ctx.get('allowed', False))
                    ctx_final_score = _safe_float(ctx.get('final_score', score), float(score))
                    allow_by_allowed = (not local_score_soft_pass_require_context_allowed) or ctx_allowed
                    allow_by_final = float(ctx_final_score) >= float(local_score_soft_pass_min_context_final_score)
                    local_score_gate_bypass = bool(allow_by_allowed and allow_by_final)
                    if not local_score_gate_bypass:
                        soft_context_blocked = True
                else:
                    soft_context_blocked = True
        detect_reason = None
        if score_below_threshold:
            if local_score_gate_bypass:
                detect_reason = 'SCORE_BELOW_THRESHOLD_SOFT_PASS'
            elif soft_gap_blocked:
                detect_reason = 'SCORE_BELOW_THRESHOLD_SOFT_GAP'
            elif soft_context_blocked:
                detect_reason = 'SCORE_BELOW_THRESHOLD_SOFT_CONTEXT'
            else:
                detect_reason = 'SCORE_BELOW_THRESHOLD'
        score_rejected = bool(score_below_threshold and not local_score_gate_bypass)
        _emit_signal_log(
            'SIGNAL_DETECTED',
            'BUY',
            bar_idx=decision_idx,
            raw_score=float(score),
            entry=entry_for_log,
            reason=detect_reason,
            rejected_candidate=score_rejected,
            sweep_candidate=cand,
        )
        if score_below_threshold and not local_score_gate_bypass:
            if soft_gap_blocked:
                LAST_STRATEGY_GATE_DIAGNOSTICS['local_score_gate_soft_gap_block_count'] = int(
                    LAST_STRATEGY_GATE_DIAGNOSTICS.get('local_score_gate_soft_gap_block_count', 0)
                ) + 1
            if soft_context_blocked:
                LAST_STRATEGY_GATE_DIAGNOSTICS['local_score_gate_soft_context_block_count'] = int(
                    LAST_STRATEGY_GATE_DIAGNOSTICS.get('local_score_gate_soft_context_block_count', 0)
                ) + 1
            LAST_STRATEGY_GATE_DIAGNOSTICS['local_score_gate_reject_count'] = int(
                LAST_STRATEGY_GATE_DIAGNOSTICS.get('local_score_gate_reject_count', 0)
            ) + 1
            logging.info('[%s] [SCORE] Score %d < threshold %d; rejecting', symbol, score, score_threshold_effective)
            _emit_signal_log(
                'SIGNAL_REJECTED',
                'BUY',
                bar_idx=decision_idx,
                raw_score=float(score),
                entry=entry_for_log,
                reason=detect_reason or 'SCORE_BELOW_THRESHOLD',
                rejected_candidate=True,
                sweep_candidate=cand,
            )
            continue
        if score_below_threshold and local_score_gate_bypass:
            LAST_STRATEGY_GATE_DIAGNOSTICS['local_score_gate_soft_pass_count'] = int(
                LAST_STRATEGY_GATE_DIAGNOSTICS.get('local_score_gate_soft_pass_count', 0)
            ) + 1
            logging.info(
                '[%s] [SCORE] Score %d < threshold %d; soft-pass enabled (context available)',
                symbol,
                score,
                score_threshold_effective,
            )
        else:
            logging.info('[%s] [SCORE] PASSED threshold %d: %d/100', symbol, score_threshold_effective, score)

        if buy_rehab_enabled:
            buy_rehab_reason: Optional[str] = None
            if buy_rehab_require_local_bullish_state and str(struct.get('state', '')).lower() != 'bullish':
                buy_rehab_reason = 'BUY_REHAB_LOCAL_STATE_NOT_BULLISH'
            elif buy_rehab_require_volume_confirmation and not volume_confirmed:
                buy_rehab_reason = 'BUY_REHAB_VOLUME_REQUIRED'
            elif buy_rehab_require_displacement and not displacement_detected:
                buy_rehab_reason = 'BUY_REHAB_DISPLACEMENT_REQUIRED'
            elif buy_rehab_min_displacement_ratio > 0 and float(displacement_ratio) < float(buy_rehab_min_displacement_ratio):
                buy_rehab_reason = 'BUY_REHAB_DISPLACEMENT_RATIO_TOO_LOW'

            if buy_rehab_reason is None and buy_rehab_min_context_score > 0 and bool(context_scoring_enabled):
                if ctx is None:
                    ctx, sl_buffer_multiplier = _compute_context(
                        'buy',
                        float(score),
                        bool(inducement_swept),
                        factor_scores,
                        op_name="apply_contextual_scoring_buy_rehab_gate",
                    )
                ctx_final_for_rehab = _safe_float((ctx or {}).get('final_score', score), float(score))
                if float(ctx_final_for_rehab) < float(buy_rehab_min_context_score):
                    buy_rehab_reason = 'BUY_REHAB_CONTEXT_SCORE_TOO_LOW'

            if buy_rehab_reason is not None:
                _bump_buy_rehab_reason(buy_rehab_reason)
                _emit_signal_log(
                    'SIGNAL_REJECTED',
                    'BUY',
                    bar_idx=decision_idx,
                    raw_score=float((ctx or {}).get('final_score', score)),
                    entry=entry_for_log,
                    reason=buy_rehab_reason,
                    rejected_candidate=True,
                    sweep_candidate=cand,
                )
                continue

        if ctx is None and bool(context_scoring_enabled):
            ctx, sl_buffer_multiplier = _compute_context(
                'buy',
                float(score),
                bool(inducement_swept),
                factor_scores,
                op_name="apply_contextual_scoring_buy",
            )
        levels = _build_buy_levels(
            df=df,
            entry=entry,
            level_price=level_price,
            formed_idx=formed_idx,
            sweep_idx=sweep_idx,
            sl_multiplier=sl_buffer_multiplier,
            atr_value=atr_for_levels,
            sl_atr_buffer_mult=sl_atr_buffer_mult,
            rr_target=rr_target,
            eql_groups=eqls,
            swings=swings,
            liquidity_anchor_enabled=sl_liquidity_anchor_enabled,
            liquidity_anchor_lookback_bars=sl_liquidity_anchor_lookback_bars,
            liquidity_cluster_tolerance=liquidity_cluster_tolerance,
            max_anchor_distance=liquidity_anchor_max_distance,
            min_risk_distance=min_risk_distance,
        )
        if levels is None:
            _emit_signal_log(
                'SIGNAL_REJECTED',
                'BUY',
                bar_idx=decision_idx,
                raw_score=float(score),
                entry=entry,
                reason='LEVEL_BUILD_FAILED',
                rejected_candidate=True,
                sweep_candidate=cand,
            )
            continue
        sl, tp = levels
        if not _levels_directionally_valid('BUY', entry, sl, tp):
            _emit_signal_log(
                'SIGNAL_REJECTED',
                'BUY',
                bar_idx=decision_idx,
                raw_score=float(score),
                entry=entry,
                sl=sl,
                tp=tp,
                reason='LEVEL_SIDE_INVALID_BUY',
                rejected_candidate=True,
                sweep_candidate=cand,
            )
            _bump_side_reason('buy', 'LEVEL_SIDE_INVALID_BUY')
            continue
        breakdown_buy = _compute_scoring_v2(
            "BUY",
            decision_idx,
            {
                "base_sweep_score": 40.0,
                "volume_confirmed": volume_confirmed,
                "displacement": displacement_detected,
                "displacement_ratio": float(displacement_ratio),
                "fvg_overlap": fvg_overlap,
                "divergence": divergence,
                "divergence_score": divergence_score,
                "inducement_swept": bool(inducement_swept),
            },
        )
        if ctx is not None:
            if ctx.get('allowed'):
                logging.info('[%s] [SIGNAL READY] BUY @ %.5f | SL=%.5f | TP=%.5f | AI Score=%.2f',
                             symbol, entry, sl, tp, ctx.get('final_score', score))
                _emit_signal_log(
                    'SIGNAL_ACCEPTED',
                    'BUY',
                    bar_idx=decision_idx,
                    raw_score=float(ctx.get('final_score', score)),
                    entry=entry,
                    sl=sl,
                    tp=tp,
                    reason='LOCAL_GATES_PASSED',
                    sweep_candidate=cand,
                )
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
                        signal_idx=int(decision_idx),
                        signal_time=_row_timestamp(df, decision_idx),
                        scoring_v2=breakdown_buy,
                    )
                )
            else:
                _emit_signal_log(
                    'SIGNAL_REJECTED',
                    'BUY',
                    bar_idx=decision_idx,
                    raw_score=float(ctx.get('final_score', score)),
                    entry=entry,
                    reason='AI_CONTEXT_REJECTED',
                    rejected_candidate=True,
                    sweep_candidate=cand,
                )
        else:
            logging.info('[%s] [SIGNAL READY] BUY @ %.5f | SL=%.5f | TP=%.5f | Technical Score=%d',
                         symbol, entry, sl, tp, score)
            _emit_signal_log(
                'SIGNAL_ACCEPTED',
                'BUY',
                bar_idx=decision_idx,
                raw_score=float(score),
                entry=entry,
                sl=sl,
                tp=tp,
                reason='LOCAL_GATES_PASSED',
                sweep_candidate=cand,
            )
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
                        signal_idx=int(decision_idx),
                        signal_time=_row_timestamp(df, decision_idx),
                        scoring_v2=breakdown_buy,
                    )
                )

    # SELL candidate path (symmetric to BUY), controlled by explicit sell_signals_enabled.
    if sell_enabled and sell_allowed_by_mtf:
        sell_state_ok = bool(sell_allowed_by_mtf)
        if local_structure_gate_applied:
            if struct.get('state') != 'bearish':
                lows_before_last = [s['price'] for s in swings if s.get('type') == 'low' and s.get('idx', 0) < (len(df) - 1)]
                try:
                    final_close = float(df['close'].iat[-1])
                except (TypeError, ValueError, KeyError, IndexError):
                    final_close = None
                if not lows_before_last or final_close is None or final_close >= min(lows_before_last):
                    logging.info('[%s] Market not bearish (%s) and no final-break detected; skipping sell candidate', symbol, struct.get('state'))
                    sell_state_ok = False
        elif struct.get('state') != 'bearish':
            logging.info(
                '[%s] Local structure gate bypassed (mtf=%s); continuing SELL scan despite local state=%s',
                symbol,
                str(mtf_enabled_cfg),
                struct.get('state'),
            )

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
                decision_min_idx=(max(0, len(df) - int(sweep_signal_max_age)) if bool(sweep_freshness_enforced) else None),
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
                if bool(sweep_freshness_enforced) and decision_idx < (len(df) - int(sweep_signal_max_age)):
                    _emit_signal_log(
                        'SIGNAL_DETECTED',
                        'SELL',
                        bar_idx=decision_idx,
                        reason='STALE_SWEEP_CANDIDATE',
                        rejected_candidate=True,
                        sweep_candidate=cand,
                    )
                    _emit_signal_log(
                        'SIGNAL_REJECTED',
                        'SELL',
                        bar_idx=decision_idx,
                        reason='STALE_SWEEP_CANDIDATE',
                        rejected_candidate=True,
                        sweep_candidate=cand,
                    )
                    _bump_side_reason('sell', 'STALE_SWEEP_CANDIDATE')
                    continue
                candidate_trend_state = latest_trend_state
                if mtf_pre_gate_active:
                    candidate_trend_state = _row_state(df, decision_idx, 'trend_state', default=latest_trend_state)
                    if candidate_trend_state != 'BEARISH':
                        reject_reason = 'MTF_TREND_NEUTRAL_PRE_GATE' if candidate_trend_state == 'NEUTRAL' else 'MTF_DIRECTION_PRE_GATE_FAIL'
                        _emit_signal_log(
                            'SIGNAL_DETECTED',
                            'SELL',
                            bar_idx=decision_idx,
                            reason=reject_reason,
                            rejected_candidate=True,
                            sweep_candidate=cand,
                        )
                        _emit_signal_log(
                            'SIGNAL_REJECTED',
                            'SELL',
                            bar_idx=decision_idx,
                            reason=reject_reason,
                            rejected_candidate=True,
                            sweep_candidate=cand,
                        )
                        _bump_side_reason('sell', reject_reason)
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
                volume_confirmed = bool(sweep_check['volume_confirmed'])
                if bool(volume_scoring_enabled) and volume_confirmed:
                    score += 20
                    logging.info('[%s] [SCORE] Volume confirmed: +20pt (total: %d)', symbol, score)

                vel = calculate_displacement_velocity(df, sweep_idx, return_idx=sweep_check.get('return_idx', None))
                displacement_detected = bool(vel.get('displacement'))
                if bool(displacement_scoring_enabled) and displacement_detected:
                    score += 25
                    logging.info('[%s] [SCORE] Displacement velocity detected: +25pt (total: %d)', symbol, score)

                fvg_overlap = bool(fvg_confluence_enabled) and any(
                    f.get('type') == 'bearish'
                    and (f.get('from_idx') is not None and f.get('to_idx') is not None and f.get('from_idx') < anchor_idx < f.get('to_idx'))
                    for f in fvg
                )
                if fvg_overlap:
                    score += 15
                    logging.info('[%s] [SCORE] FVG overlap: +15pt (total: %d)', symbol, score)
                divergence = bool(sweep_check.get('divergence'))
                divergence_score = float(sweep_check.get('divergence_score', 0.0) or 0.0)
                if bool(divergence_scoring_enabled) and divergence:
                    score += 5
                    logging.info('[%s] [SCORE] Volume-Price divergence: +5pt (total: %d)', symbol, score)

                inducement_swept = False
                if bool(inducement_scoring_enabled):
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

                entry_for_log = float(df['close'].iat[sweep_check['return_idx']]) if sweep_check['return_idx'] is not None else float(df['close'].iat[-1])
                entry = float(entry_for_log)
                factor_scores = {
                    'trend': 100.0 if struct.get('state') == 'bearish' else 50.0,
                    'volume': 100.0 if sweep_check.get('volume_confirmed') else 50.0,
                    'liquidity': float(min(100.0, max(0.0, score))),
                }
                score_below_threshold = score < score_threshold_effective
                score_gap = float(score_threshold_effective - score) if score_below_threshold else 0.0
                ctx = None
                sl_buffer_multiplier = 1.0
                local_score_gate_bypass = False
                soft_gap_blocked = False
                soft_context_blocked = False
                if score_below_threshold and local_score_gate_skip_when_context_available and bool(context_scoring_enabled):
                    if score_gap > float(local_score_soft_pass_max_gap):
                        soft_gap_blocked = True
                    else:
                        ctx, sl_buffer_multiplier = _compute_context(
                            'sell',
                            float(score),
                            bool(inducement_swept),
                            factor_scores,
                            op_name="apply_contextual_scoring_sell_soft_gate",
                        )
                        if ctx is not None:
                            ctx_allowed = bool(ctx.get('allowed', False))
                            ctx_final_score = _safe_float(ctx.get('final_score', score), float(score))
                            allow_by_allowed = (not local_score_soft_pass_require_context_allowed) or ctx_allowed
                            allow_by_final = float(ctx_final_score) >= float(local_score_soft_pass_min_context_final_score)
                            local_score_gate_bypass = bool(allow_by_allowed and allow_by_final)
                            if not local_score_gate_bypass:
                                soft_context_blocked = True
                        else:
                            soft_context_blocked = True
                detect_reason = None
                if score_below_threshold:
                    if local_score_gate_bypass:
                        detect_reason = 'SCORE_BELOW_THRESHOLD_SOFT_PASS'
                    elif soft_gap_blocked:
                        detect_reason = 'SCORE_BELOW_THRESHOLD_SOFT_GAP'
                    elif soft_context_blocked:
                        detect_reason = 'SCORE_BELOW_THRESHOLD_SOFT_CONTEXT'
                    else:
                        detect_reason = 'SCORE_BELOW_THRESHOLD'
                score_rejected = bool(score_below_threshold and not local_score_gate_bypass)
                _emit_signal_log(
                    'SIGNAL_DETECTED',
                    'SELL',
                    bar_idx=decision_idx,
                    raw_score=float(score),
                    entry=entry_for_log,
                    reason=detect_reason,
                    rejected_candidate=score_rejected,
                    sweep_candidate=cand,
                )
                if score_below_threshold and not local_score_gate_bypass:
                    if soft_gap_blocked:
                        LAST_STRATEGY_GATE_DIAGNOSTICS['local_score_gate_soft_gap_block_count'] = int(
                            LAST_STRATEGY_GATE_DIAGNOSTICS.get('local_score_gate_soft_gap_block_count', 0)
                        ) + 1
                    if soft_context_blocked:
                        LAST_STRATEGY_GATE_DIAGNOSTICS['local_score_gate_soft_context_block_count'] = int(
                            LAST_STRATEGY_GATE_DIAGNOSTICS.get('local_score_gate_soft_context_block_count', 0)
                        ) + 1
                    LAST_STRATEGY_GATE_DIAGNOSTICS['local_score_gate_reject_count'] = int(
                        LAST_STRATEGY_GATE_DIAGNOSTICS.get('local_score_gate_reject_count', 0)
                    ) + 1
                    logging.info('[%s] [SCORE] Score %d < threshold %d; rejecting', symbol, score, score_threshold_effective)
                    _emit_signal_log(
                        'SIGNAL_REJECTED',
                        'SELL',
                        bar_idx=decision_idx,
                        raw_score=float(score),
                        entry=entry_for_log,
                        reason=detect_reason or 'SCORE_BELOW_THRESHOLD',
                        rejected_candidate=True,
                        sweep_candidate=cand,
                    )
                    continue
                if score_below_threshold and local_score_gate_bypass:
                    LAST_STRATEGY_GATE_DIAGNOSTICS['local_score_gate_soft_pass_count'] = int(
                        LAST_STRATEGY_GATE_DIAGNOSTICS.get('local_score_gate_soft_pass_count', 0)
                    ) + 1
                    logging.info(
                        '[%s] [SCORE] Score %d < threshold %d; soft-pass enabled (context available)',
                        symbol,
                        score,
                        score_threshold_effective,
                    )
                else:
                    logging.info('[%s] [SCORE] PASSED threshold %d: %d/100', symbol, score_threshold_effective, score)

                if ctx is None and bool(context_scoring_enabled):
                    ctx, sl_buffer_multiplier = _compute_context(
                        'sell',
                        float(score),
                        bool(inducement_swept),
                        factor_scores,
                        op_name="apply_contextual_scoring_sell",
                    )

                levels = _build_sell_levels(
                    df=df,
                    entry=entry,
                    level_price=level_price,
                    formed_idx=formed_idx,
                    sweep_idx=sweep_idx,
                    sl_multiplier=sl_buffer_multiplier,
                    atr_value=atr_for_levels,
                    sl_atr_buffer_mult=sl_atr_buffer_mult,
                    rr_target=rr_target,
                    eqh_groups=eqhs,
                    swings=swings,
                    liquidity_anchor_enabled=sl_liquidity_anchor_enabled,
                    liquidity_anchor_lookback_bars=sl_liquidity_anchor_lookback_bars,
                    liquidity_cluster_tolerance=liquidity_cluster_tolerance,
                    max_anchor_distance=liquidity_anchor_max_distance,
                    min_risk_distance=min_risk_distance,
                )
                if levels is None:
                    _emit_signal_log(
                        'SIGNAL_REJECTED',
                        'SELL',
                        bar_idx=decision_idx,
                        raw_score=float(score),
                        entry=entry,
                        reason='LEVEL_BUILD_FAILED',
                        rejected_candidate=True,
                        sweep_candidate=cand,
                    )
                    continue
                sl, tp = levels
                if not _levels_directionally_valid('SELL', entry, sl, tp):
                    _emit_signal_log(
                        'SIGNAL_REJECTED',
                        'SELL',
                        bar_idx=decision_idx,
                        raw_score=float(score),
                        entry=entry,
                        sl=sl,
                        tp=tp,
                        reason='LEVEL_SIDE_INVALID_SELL',
                        rejected_candidate=True,
                        sweep_candidate=cand,
                    )
                    _bump_side_reason('sell', 'LEVEL_SIDE_INVALID_SELL')
                    continue
                breakdown_sell = _compute_scoring_v2(
                    "SELL",
                    decision_idx,
                    {
                        "base_sweep_score": 40.0,
                        "volume_confirmed": volume_confirmed,
                        "displacement": displacement_detected,
                        "displacement_ratio": float(vel.get("ratio", 0.0) or 0.0),
                        "fvg_overlap": fvg_overlap,
                        "divergence": divergence,
                        "divergence_score": divergence_score,
                        "inducement_swept": bool(inducement_swept),
                    },
                )
                if ctx is not None:
                    if ctx.get('allowed'):
                        logging.info('[%s] [SIGNAL READY] SELL @ %.5f | SL=%.5f | TP=%.5f | AI Score=%.2f',
                                     symbol, entry, sl, tp, ctx.get('final_score', score))
                        _emit_signal_log(
                            'SIGNAL_ACCEPTED',
                            'SELL',
                            bar_idx=decision_idx,
                            raw_score=float(ctx.get('final_score', score)),
                            entry=entry,
                            sl=sl,
                            tp=tp,
                            reason='LOCAL_GATES_PASSED',
                            sweep_candidate=cand,
                        )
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
                                signal_idx=int(decision_idx),
                                signal_time=_row_timestamp(df, decision_idx),
                                scoring_v2=breakdown_sell,
                            )
                        )
                    else:
                        _emit_signal_log(
                            'SIGNAL_REJECTED',
                            'SELL',
                            bar_idx=decision_idx,
                            raw_score=float(ctx.get('final_score', score)),
                            entry=entry,
                            reason='AI_CONTEXT_REJECTED',
                            rejected_candidate=True,
                            sweep_candidate=cand,
                        )
                else:
                    logging.info('[%s] [SIGNAL READY] SELL @ %.5f | SL=%.5f | TP=%.5f | Technical Score=%d',
                                 symbol, entry, sl, tp, score)
                    _emit_signal_log(
                        'SIGNAL_ACCEPTED',
                        'SELL',
                        bar_idx=decision_idx,
                        raw_score=float(score),
                        entry=entry,
                        sl=sl,
                        tp=tp,
                        reason='LOCAL_GATES_PASSED',
                        sweep_candidate=cand,
                    )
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
                            signal_idx=int(decision_idx),
                            signal_time=_row_timestamp(df, decision_idx),
                            scoring_v2=breakdown_sell,
                        )
                    )
    elif sell_enabled and not sell_allowed_by_mtf:
        logging.info('[%s] [MTF PRE-GATE] SELL path skipped on current entry bar', symbol)

    assign_rank_positions(signals)
    legacy_signals = list(signals)
    current_bar_index = max(0, len(df) - 1)
    current_bar_time: Any = None
    if "time" in df.columns and len(df) > 0:
        try:
            current_bar_time = pd.to_datetime(df["time"].iat[current_bar_index], utc=True, errors="coerce")
        except Exception:
            current_bar_time = None

    symbol_key = str(symbol or "").upper()
    runtime_state = _SCORING_V2_RUNTIME_STATE.setdefault(symbol_key, {})
    selection_state = runtime_state.setdefault("selection_state", {})
    last_bar_idx = _SCORING_V2_SELECTION_LAST_BAR.get(symbol_key)
    last_bar_time = _SCORING_V2_SELECTION_LAST_TIME.get(symbol_key)
    if (last_bar_idx is not None and current_bar_index < last_bar_idx) or (
        last_bar_time is not None and current_bar_time is not None and current_bar_time < last_bar_time
    ):
        runtime_state.clear()
        runtime_state["selection_state"] = {}
        selection_state.clear()
    runtime_state["symbol"] = symbol_key
    runtime_state["current_bar_index"] = int(current_bar_index)
    runtime_state["current_time"] = current_bar_time

    signals_for_execution, v2_meta = safe_process_scoring_v2(
        legacy_signals,
        cfg if isinstance(cfg, dict) else {},
        runtime_state,
    )
    _SCORING_V2_SELECTION_LAST_BAR[symbol_key] = int(current_bar_index)
    _SCORING_V2_SELECTION_LAST_TIME[symbol_key] = current_bar_time

    selection_summary = dict(v2_meta.get("selection_summary") or {})
    dropped_signals = list(v2_meta.get("dropped_signals") or [])
    sel_enabled = bool(selection_summary.get("enabled", False))
    shadow_mode = bool(v2_meta.get("shadow_mode", False))
    production_effective = bool(v2_meta.get("production_enabled_effective", False))
    fallback_triggered = bool(v2_meta.get("fallback_triggered", False))
    v2_error_count = int(v2_meta.get("v2_error_count", 0) or 0)
    monitoring_enabled = bool(v2_meta.get("monitoring_enabled", True))
    rollout_guard_enabled = bool(v2_meta.get("rollout_guard_enabled", False))
    rollout_guard_forced_shadow = bool(v2_meta.get("rollout_guard_forced_shadow", False))
    rollout_guard_reason = str(v2_meta.get("rollout_guard_reason", "OFF"))
    rollout_cycles = int(v2_meta.get("rollout_cycles", 0) or 0)
    rollout_v2_selected = int(v2_meta.get("rollout_v2_selected", 0) or 0)
    rollout_fallback_count = int(v2_meta.get("rollout_fallback_count", 0) or 0)
    sel_scope = str(selection_summary.get("scope", "PER_SYMBOL"))
    sel_top_n = int(selection_summary.get("top_n", 1))
    execution_selected_ids = {id(s) for s in signals_for_execution}
    shadow_selected_raw = v2_meta.get("shadow_selected_ids", set())
    if isinstance(shadow_selected_raw, set):
        shadow_selected_ids = set(shadow_selected_raw)
    elif isinstance(shadow_selected_raw, list):
        shadow_selected_ids = {int(x) for x in shadow_selected_raw}
    else:
        shadow_selected_ids = set()
    dropped_reason_by_id: Dict[int, str] = {}
    decision_reason_by_id: Dict[int, str] = {}
    summary_decision_map = selection_summary.get("decision_reason_by_signal_id", {})
    if isinstance(summary_decision_map, dict):
        for key, val in summary_decision_map.items():
            try:
                decision_reason_by_id[int(key)] = str(val or "")
            except Exception:
                continue
    for d in dropped_signals:
        try:
            dropped_reason_by_id[id(d.get("signal"))] = str(d.get("reason_code") or "")
        except Exception:
            continue

    sel_rows: List[Dict[str, Any]] = []
    for sig in legacy_signals:
        breakdown = getattr(sig, "scoring_v2", None)
        if isinstance(breakdown, ScoringV2Breakdown):
            b = breakdown.to_dict()
        elif isinstance(breakdown, dict):
            b = dict(breakdown)
        else:
            continue
        drop_reason = "" if shadow_mode else dropped_reason_by_id.get(id(sig), "")
        selection_decision_reason = str(decision_reason_by_id.get(id(sig), "") or "")
        sel_rows.append(
            {
                "symbol": symbol,
                "direction": str(getattr(sig, "direction", "")).upper(),
                "quality": float(b.get("quality_score_0_100", 0.0) or 0.0),
                "confidence": float(b.get("confidence_0_1", 0.0) or 0.0),
                "final_rank_score": float(b.get("final_rank_score_0_100", 0.0) or 0.0),
                "rank_position": b.get("rank_position"),
                "selected": bool(id(sig) in execution_selected_ids),
                "drop_reason": str(drop_reason),
                "shadow_selected": bool(shadow_mode and (id(sig) in shadow_selected_ids)),
                "selection_decision_reason": selection_decision_reason,
                "selection_scope": sel_scope,
                "top_n": sel_top_n,
                "reason_codes": list(b.get("reason_codes") or []),
            }
        )

    LAST_SCORING_V2_SELECTION_DIAGNOSTICS = {
        "symbol": symbol,
        "enabled": sel_enabled,
        "scope": sel_scope,
        "top_n": sel_top_n,
        "shadow_mode": shadow_mode,
        "production_enabled_effective": production_effective,
        "fallback_triggered": fallback_triggered,
        "v2_error_count": v2_error_count,
        "monitoring_enabled": monitoring_enabled,
        "rollout_guard_enabled": rollout_guard_enabled,
        "rollout_guard_forced_shadow": rollout_guard_forced_shadow,
        "rollout_guard_reason": rollout_guard_reason,
        "rollout_cycles": rollout_cycles,
        "rollout_v2_selected": rollout_v2_selected,
        "rollout_fallback_count": rollout_fallback_count,
        "window_mode": str(selection_summary.get("window_mode", "NONE")),
        "window_bars": int(selection_summary.get("window_bars", 1)),
        "window_key": selection_summary.get("window_key"),
        "sticky_winner_enabled": bool(selection_summary.get("sticky_winner_enabled", False)),
        "sticky_winner_bars": int(selection_summary.get("sticky_winner_bars", 2)),
        "min_rank_margin": float(selection_summary.get("min_rank_margin", 0.0) or 0.0),
        "candidate_count": int(selection_summary.get("candidate_count", len(legacy_signals))),
        "post_min_filter_count": int(selection_summary.get("post_min_filter_count", len(legacy_signals))),
        "selected_count": int(selection_summary.get("selected_count", len(signals_for_execution))),
        "execution_selected_count": int(len(signals_for_execution)),
        "legacy_accept_count": int(len(legacy_signals)),
        "v2_selected_count": int(v2_meta.get("v2_selected_count", len(signals_for_execution))),
        "monitoring": {
            "total_candidates": int(v2_meta.get("total_candidates", len(legacy_signals))),
            "legacy_accept_count": int(v2_meta.get("legacy_accept_count", len(legacy_signals))),
            "v2_selected_count": int(v2_meta.get("v2_selected_count", len(signals_for_execution))),
            "shadow_mode": bool(shadow_mode),
            "production_enabled_effective": bool(production_effective),
            "fallback_triggered": bool(fallback_triggered),
            "v2_error_count": int(v2_error_count),
            "rollout_guard_enabled": bool(rollout_guard_enabled),
            "rollout_guard_forced_shadow": bool(rollout_guard_forced_shadow),
            "rollout_guard_reason": str(rollout_guard_reason),
            "rollout_cycles": int(rollout_cycles),
            "rollout_v2_selected": int(rollout_v2_selected),
            "rollout_fallback_count": int(rollout_fallback_count),
        },
        "rows": sel_rows,
    }

    if sel_enabled:
        logging.info(
            "[%s] [SCORING_V2_SELECT] candidates=%d post_min=%d selected=%d scope=%s top_n=%d shadow=%s prod_effective=%s",
            symbol,
            int(selection_summary.get("candidate_count", len(legacy_signals))),
            int(selection_summary.get("post_min_filter_count", len(legacy_signals))),
            int(v2_meta.get("v2_selected_count", len(signals_for_execution))),
            sel_scope,
            sel_top_n,
            str(shadow_mode),
            str(production_effective),
        )
        if dropped_signals:
            sample = ", ".join([str(d.get("reason_code")) for d in dropped_signals[:3]])
            logging.info(
                "[%s] [SCORING_V2_SELECT] dropped=%d sample_reasons=%s",
                symbol,
                len(dropped_signals),
                sample,
            )
    if fallback_triggered:
        logging.warning(
            "[%s] [SCORING_V2_SELECT] fallback_triggered=true v2_error_count=%d",
            symbol,
            v2_error_count,
        )

    signals = list(signals_for_execution)
    for sig in signals:
        breakdown = getattr(sig, "scoring_v2", None)
        if not isinstance(breakdown, ScoringV2Breakdown):
            continue
        reasons = ",".join(list(breakdown.reason_codes)[:4]) if breakdown.reason_codes else "OK"
        logging.info(
            "[%s] [SCORING_V2] direction=%s quality=%.2f confidence=%.3f final_rank=%.2f rank_position=%s reasons=%s",
            symbol,
            str(getattr(sig, "direction", "")).upper(),
            float(breakdown.quality_score_0_100),
            float(breakdown.confidence_0_1),
            float(breakdown.final_rank_score_0_100),
            int(breakdown.rank_position) if breakdown.rank_position is not None else "NA",
            reasons,
        )

    global LAST_SWEEP_DIAGNOSTICS
    global LAST_SIGNAL_LOG_DIAGNOSTICS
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
    LAST_STRATEGY_GATE_DIAGNOSTICS = {
        'symbol': symbol,
        'time_filter_enabled': bool(time_filter_enabled),
        'sweep_freshness_enforced': bool(sweep_freshness_enforced),
        'volume_confirmation_scoring_enabled': bool(volume_scoring_enabled),
        'displacement_scoring_enabled': bool(displacement_scoring_enabled),
        'divergence_scoring_enabled': bool(divergence_scoring_enabled),
        'inducement_scoring_enabled': bool(inducement_scoring_enabled),
        'fvg_confluence_enabled': bool(fvg_confluence_enabled),
        'context_scoring_enabled': bool(context_scoring_enabled),
        'local_structure_gate_enabled': bool(local_structure_gate_enabled),
        'local_structure_gate_skip_when_mtf_enabled': bool(local_structure_gate_skip_when_mtf_enabled),
        'local_structure_gate_applied': bool(local_structure_gate_applied),
        'local_structure_gate_bypassed_due_to_mtf': bool(local_structure_gate_bypassed_due_to_mtf),
        'local_score_gate_skip_when_context_available': bool(local_score_gate_skip_when_context_available),
        'local_score_soft_pass_max_gap': float(local_score_soft_pass_max_gap),
        'local_score_soft_pass_min_context_final_score': float(local_score_soft_pass_min_context_final_score),
        'local_score_soft_pass_require_context_allowed': bool(local_score_soft_pass_require_context_allowed),
        'local_score_dynamic_threshold_enabled': bool(local_score_dynamic_threshold_enabled),
        'local_score_threshold_base': int(score_threshold_base),
        'local_score_threshold_effective': int(score_threshold_effective),
        'local_score_threshold_adjust': int(threshold_adjust),
        'local_score_threshold_regime': str(regime_for_threshold),
        'local_score_gate_soft_pass_count': int(
            LAST_STRATEGY_GATE_DIAGNOSTICS.get('local_score_gate_soft_pass_count', 0) or 0
        ),
        'local_score_gate_reject_count': int(
            LAST_STRATEGY_GATE_DIAGNOSTICS.get('local_score_gate_reject_count', 0) or 0
        ),
        'local_score_gate_soft_gap_block_count': int(
            LAST_STRATEGY_GATE_DIAGNOSTICS.get('local_score_gate_soft_gap_block_count', 0) or 0
        ),
        'local_score_gate_soft_context_block_count': int(
            LAST_STRATEGY_GATE_DIAGNOSTICS.get('local_score_gate_soft_context_block_count', 0) or 0
        ),
        'buy_rehab_enabled': bool(buy_rehab_enabled),
        'buy_rehab_reject_count': int(
            LAST_STRATEGY_GATE_DIAGNOSTICS.get('buy_rehab_reject_count', 0) or 0
        ),
        'buy_rehab_reasons': dict(
            LAST_STRATEGY_GATE_DIAGNOSTICS.get('buy_rehab_reasons', {}) or {}
        ),
    }
    LAST_SIGNAL_LOG_DIAGNOSTICS = {
        'symbol': symbol,
        'detected_count': int(signal_log_diag.get('detected_count', 0) or 0),
        'accepted_count': int(signal_log_diag.get('accepted_count', 0) or 0),
        'rejected_count': int(signal_log_diag.get('rejected_count', 0) or 0),
        'rate_limited_count': int(signal_log_diag.get('rate_limited_count', 0) or 0),
        'reject_reasons': dict(signal_log_diag.get('reject_reasons', {}) or {}),
    }
    return signals
