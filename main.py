"""TomcatBot v1.0 Production Entry Point.

Lightweight orchestrator delegating startup/shutdown to core.startup_manager.
All core logic is modularized in:
  - core.orchestrator: async loops (scan_and_signal_loop + trade_management_loop)
  - signal_layers: signal generation + DB persistence
  - execution_layer: trade guardian + risk management
  - analytic_layers: SMC structure + gaps + liquidity
  - ai_engine: volatility + context + scoring
"""
import os
import sys
import threading
import argparse
import logging
import uuid
from contextlib import contextmanager
from typing import Optional, Any, List, Dict, Tuple
from datetime import datetime, timezone

# Production imports
# notifier removed: replaced with logging-only notifications
from core.database_manager import DatabaseManager
from utils import NullEngine, NullDatabase
from core import config_loader
from core.mtf_utils import (
    compute_unified_timeframe_requirements,
    load_symbol_mtf_data,
    prefetch_symbol_timeframes,
)
from core.symbol_profiles import apply_symbol_profile
from core.order_validation import (
    MODIFY_REJECTED_AFTER_FILL,
    SPREAD_FLOOR_ADJUSTED,
    resolve_max_spread_points,
    reanchor_levels_to_fill,
    spread_price_to_points,
    validate_levels,
    validate_levels_relative_to_fill,
    validate_rr_floor,
    widen_levels_for_spread_floor,
)
from core.position_sizing import compute_volume
from core.signal_dedup import apply_signal_dedup, atr_from_frame
from core.portfolio_risk import (
    bump_portfolio_risk_reject_stats,
    evaluate_portfolio_risk,
)
from core.regime_gate import (
    bump_regime_gate_reject_stats,
    evaluate_regime_gate,
)
from core.adaptive_strictness import update_adaptive_strictness
from core.risk_brake import evaluate_risk_brake
from core.execution_drift import update_execution_drift
from core.reject_report import update_reject_report
from core.live_promotion_guard import evaluate_live_promotion_guard
from core.mt5_manager import init_engine
from core.orchestrator import run_orchestrator
from core.colored_logger import emit_signal_event, install_signal_console_coloring, level_from_name
from core.exception_hygiene import record_exception, snapshot_exception_counters
from core.runtime_control import read_control_state, write_control_state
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
    snapshot_blueprint_diagnostics,
)
from execution_layer.trade_guardian import manage_open_positions as tg_manage
from data_layers.market_fetcher import ensure_volume, is_data_fresh
from ai_engine.volatility_analyzer import analyze_volatility

# Dry-run executor and risk manager
from execution_layer.dry_order_executor import execute_dry_order

# ============================================================================
# MODULE-LEVEL GLOBALS (required for graceful shutdown)
# ============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
engine: Optional[Any] = None
db: Optional[DatabaseManager] = None
state_mgr: Optional[Any] = None
active_trades: List[dict] = []
completed_trades: List[dict] = []
shutdown_flag = False
once_mode = False
_ctrlc_count = 0
_last_daily_report_date: Optional[datetime] = None
_signal_dedup_state_by_symbol: Dict[str, Dict[Tuple[str, str, str, str, int], int]] = {}
_last_scanned_bar_marker_by_symbol_tf: Dict[Tuple[str, str], str] = {}
_last_management_tf_logged: Optional[str] = None
_last_control_enabled: Optional[bool] = None
_last_control_mode: Optional[str] = None
_last_control_log_at: Optional[datetime] = None
_last_trade_mgr_log_at: Optional[datetime] = None
_last_trade_mgr_count: Optional[int] = None
_stop_event = threading.Event()
_active_trades_lock = threading.RLock()
_active_trades_stats: Dict[str, int] = {
    'lock_contention_waits': 0,
    'duplicate_ticket_prevented': 0,
    'duplicate_side_prevented': 0,
    'missing_trade_update_skips': 0,
}
_post_fill_stats: Dict[str, int] = {
    'post_fill_reanchor_count': 0,
    'post_fill_invalid_levels_count': 0,
    'post_fill_modify_attempts': 0,
    'post_fill_modify_failures': 0,
    'post_fill_force_close_count': 0,
}
_portfolio_risk_stats: Dict[str, Any] = {
    'portfolio_risk_blocks': 0,
    'portfolio_risk_reasons': {},
    'portfolio_risk_blocks_by_symbol': {},
}
_regime_gate_stats: Dict[str, Any] = {
    'regime_gate_blocks': 0,
    'regime_gate_reasons': {},
    'regime_gate_regime_counts': {},
    'regime_gate_blocks_by_symbol': {},
}
_rr_quality_stats: Dict[str, Any] = {
    'rr_quality_blocks': 0,
    'rr_quality_reasons': {},
    'rr_quality_blocks_by_symbol': {},
}
_adaptive_strictness_state: Dict[str, Any] = {}
_adaptive_strictness_stats: Dict[str, Any] = {
    'cycles': 0,
    'changed_count': 0,
    'last_threshold_before': None,
    'last_threshold_after': None,
    'last_accept_rate': None,
    'last_reason': 'NOT_RUN',
}
_risk_brake_state: Dict[str, Any] = {}
_risk_brake_stats: Dict[str, Any] = {
    'evaluations': 0,
    'active_count': 0,
    'forced_shadow_count': 0,
    'blocked_new_orders_count': 0,
    'last_reason': 'NOT_RUN',
    'last_daily_drawdown_pct': 0.0,
    'last_weekly_drawdown_pct': 0.0,
}
_execution_drift_state: Dict[str, Any] = {}
_execution_drift_stats: Dict[str, Any] = {
    'samples': 0,
    'breach_count': 0,
    'forced_shadow_count': 0,
    'last_reason': 'NOT_RUN',
    'last_slippage_mean_points': 0.0,
    'last_wrong_side_rate': 0.0,
    'last_reanchor_rate': 0.0,
}
_reject_report_state: Dict[str, Any] = {}
_reject_report_stats: Dict[str, Any] = {
    'updates': 0,
    'flush_count': 0,
    'last_path': None,
    'last_reason': 'NOT_RUN',
}


@contextmanager
def _active_trades_guard(context: str):
    acquired = _active_trades_lock.acquire(blocking=False)
    if not acquired:
        _active_trades_stats['lock_contention_waits'] = int(_active_trades_stats.get('lock_contention_waits', 0)) + 1
        logging.debug('[RACE-GUARD] Waiting for active_trades lock (%s)', context)
        _active_trades_lock.acquire()
    try:
        yield
    finally:
        _active_trades_lock.release()


def _active_trades_snapshot() -> List[Dict[str, Any]]:
    with _active_trades_guard('snapshot'):
        return [dict(t) for t in list(active_trades)]


def _active_trades_count() -> int:
    with _active_trades_guard('count'):
        return len(active_trades)


def _append_active_trade_if_absent(trade: Dict[str, Any]) -> bool:
    ticket = trade.get('position_ticket')
    symbol = trade.get('symbol')
    side = str(trade.get('type', '')).upper()
    with _active_trades_guard('append'):
        if ticket is not None and any(str(t.get('position_ticket')) == str(ticket) for t in active_trades):
            _active_trades_stats['duplicate_ticket_prevented'] = int(_active_trades_stats.get('duplicate_ticket_prevented', 0)) + 1
            return False
        if symbol and side and any((t.get('symbol') == symbol) and (str(t.get('type', '')).upper() == side) for t in active_trades):
            _active_trades_stats['duplicate_side_prevented'] = int(_active_trades_stats.get('duplicate_side_prevented', 0)) + 1
            return False
        active_trades.append(dict(trade))
        return True


def _remove_active_trades_by_tickets(ticket_values: List[Any], *, context: str) -> List[Dict[str, Any]]:
    wanted = {str(v) for v in ticket_values if v is not None}
    if not wanted:
        return []
    removed: List[Dict[str, Any]] = []
    with _active_trades_guard(context):
        kept: List[Dict[str, Any]] = []
        for t in active_trades:
            t_ticket = t.get('position_ticket')
            if t_ticket is not None and str(t_ticket) in wanted:
                removed.append(dict(t))
            else:
                kept.append(t)
        active_trades[:] = kept
    return removed


def _update_active_trade_by_ticket(ticket: Any, new_trade: Dict[str, Any]) -> bool:
    if ticket is None:
        return False
    ticket_s = str(ticket)
    with _active_trades_guard('update_by_ticket'):
        for i, t in enumerate(active_trades):
            if str(t.get('position_ticket')) == ticket_s:
                active_trades[i] = dict(new_trade)
                return True
    _active_trades_stats['missing_trade_update_skips'] = int(_active_trades_stats.get('missing_trade_update_skips', 0)) + 1
    return False


def _has_active_trade_side(symbol: str, action: str) -> bool:
    side = str(action).upper()
    with _active_trades_guard('has_side'):
        return any((t.get('symbol') == symbol) and (str(t.get('type', '')).upper() == side) for t in active_trades)


def _resolve_scan_timeframe(cfg: dict) -> str:
    try:
        tf_cfg = config_loader.resolve_timeframes(cfg)
        return str(tf_cfg.get("trend_tf") or "H4").upper()
    except Exception:
        record_exception(
            "main._resolve_scan_timeframe",
            operation="resolve_timeframes",
            logger=logging.getLogger(__name__),
            recoverable=True,
        )
        return "H4"


def _resolve_management_timeframe(cfg: dict) -> str:
    try:
        tf_cfg = config_loader.resolve_timeframes(cfg)
        if bool(tf_cfg.get("mtf_enabled", False)):
            return str(tf_cfg.get("entry_tf") or "M15").upper()
        return str(tf_cfg.get("trend_tf") or "H4").upper()
    except Exception:
        record_exception(
            "main._resolve_management_timeframe",
            operation="resolve_timeframes",
            logger=logging.getLogger(__name__),
            recoverable=True,
        )
        return "H4"


def _timeframe_minutes(tf: str) -> int:
    try:
        key = str(tf).upper()
    except Exception:
        record_exception(
            "main._timeframe_minutes",
            operation="normalize_timeframe",
            logger=logging.getLogger(__name__),
            recoverable=True,
            extra={"timeframe": tf},
        )
        return 240
    mapping = {
        "M1": 1,
        "M5": 5,
        "M15": 15,
        "M30": 30,
        "H1": 60,
        "H4": 240,
        "D1": 1440,
    }
    return int(mapping.get(key, 240))


def trim_log(log_path: str, max_lines: int = 10000) -> None:
    """Trim log file to max_lines, keeping newest entries."""
    if not os.path.exists(log_path):
        return
    try:
        with open(log_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        if len(lines) > max_lines:
            lines = lines[-max_lines:]
            with open(log_path, 'w', encoding='utf-8') as f:
                f.writelines(lines)
    except Exception:
        record_exception(
            "main.trim_log",
            operation="trim_log_file",
            logger=logging.getLogger(__name__),
            recoverable=True,
            extra={"log_path": log_path, "max_lines": max_lines},
        )


def load_bot_state() -> None:
    """Restore bot state (last_daily_report_date) from data_history/bot_state.json."""
    global _last_daily_report_date
    state_file = os.path.join(BASE_DIR, 'data_history', 'bot_state.json')
    if not os.path.exists(state_file):
        return
    try:
        import json
        with open(state_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if 'last_daily_report_date' in data:
            date_raw = data.get('last_daily_report_date')
            if isinstance(date_raw, str) and date_raw.strip():
                _last_daily_report_date = datetime.fromisoformat(date_raw)
            else:
                _last_daily_report_date = None
    except Exception:
        record_exception(
            "main.load_bot_state",
            operation="read_state_file",
            logger=logging.getLogger(__name__),
            recoverable=True,
            extra={"state_file": state_file},
        )


def save_bot_state() -> None:
    """Persist bot state (last_daily_report_date) to data_history/bot_state.json."""
    global _last_daily_report_date
    try:
        import json
        state_file = os.path.join(BASE_DIR, 'data_history', 'bot_state.json')
        os.makedirs(os.path.dirname(state_file), exist_ok=True)
        with open(state_file, 'w', encoding='utf-8') as f:
            json.dump({'last_daily_report_date': _last_daily_report_date.isoformat() if _last_daily_report_date else None}, f)
    except Exception:
        record_exception(
            "main.save_bot_state",
            operation="write_state_file",
            logger=logging.getLogger(__name__),
            recoverable=True,
            extra={"state_file": os.path.join(BASE_DIR, 'data_history', 'bot_state.json')},
        )


def _resolve_risk_percent(cfg: dict) -> float:
    """Resolve risk percent from config.

    Default mode is percent (1.0 means 1%). Optional mode:
      risk.risk_percent_mode = 'fraction'  -> 0.01 means 1%
    """
    try:
        risk_cfg = cfg.get('risk', {}) if isinstance(cfg, dict) else {}
        raw = float(risk_cfg.get('risk_percent', 1.0))
        mode = str(risk_cfg.get('risk_percent_mode', 'percent')).strip().lower()
        if mode == 'fraction':
            raw = raw * 100.0
        if raw <= 0:
            return 1.0
        return raw
    except Exception:
        record_exception(
            "main._resolve_risk_percent",
            operation="parse_risk_percent",
            logger=logging.getLogger(__name__),
            recoverable=True,
        )
        return 1.0


def _resolve_max_open_trades(cfg: dict) -> int:
    try:
        risk_cfg = cfg.get('risk', {}) if isinstance(cfg, dict) else {}
        max_open = int(risk_cfg.get('max_open_trades', 5))
        return max(1, max_open)
    except Exception:
        record_exception(
            "main._resolve_max_open_trades",
            operation="parse_max_open_trades",
            logger=logging.getLogger(__name__),
            recoverable=True,
        )
        return 5


def _safe_float(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _bump_post_fill_stat(key: str, amount: int = 1) -> None:
    try:
        _post_fill_stats[key] = int(_post_fill_stats.get(key, 0)) + int(amount)
    except (TypeError, ValueError, KeyError, AttributeError):
        record_exception(
            "main._bump_post_fill_stat",
            operation="update_post_fill_stats",
            logger=logging.getLogger(__name__),
            recoverable=True,
            extra={"key": str(key), "amount": amount},
        )


def _bump_portfolio_risk_reject(reason_code: str, symbol: str) -> None:
    try:
        bump_portfolio_risk_reject_stats(_portfolio_risk_stats, reason_code, symbol)
    except (TypeError, ValueError, KeyError, AttributeError):
        record_exception(
            "main._bump_portfolio_risk_reject",
            operation="bump_portfolio_risk_reject_stats",
            logger=logging.getLogger(__name__),
            symbol=str(symbol),
            recoverable=True,
            extra={"reason_code": str(reason_code)},
        )


def _bump_regime_gate_reject(reason_code: str, regime: str, symbol: str) -> None:
    try:
        bump_regime_gate_reject_stats(_regime_gate_stats, reason_code, regime, symbol)
    except (TypeError, ValueError, KeyError, AttributeError):
        record_exception(
            "main._bump_regime_gate_reject",
            operation="bump_regime_gate_reject_stats",
            logger=logging.getLogger(__name__),
            symbol=str(symbol),
            recoverable=True,
            extra={"reason_code": str(reason_code), "regime": str(regime)},
        )


def _bump_rr_quality_reject(reason_code: str, symbol: str) -> None:
    try:
        _rr_quality_stats['rr_quality_blocks'] = int(_rr_quality_stats.get('rr_quality_blocks', 0)) + 1
        reason_hist = _rr_quality_stats.get('rr_quality_reasons', {})
        reason_hist[str(reason_code)] = int(reason_hist.get(str(reason_code), 0)) + 1
        _rr_quality_stats['rr_quality_reasons'] = reason_hist
        by_symbol = _rr_quality_stats.get('rr_quality_blocks_by_symbol', {})
        by_symbol[str(symbol)] = int(by_symbol.get(str(symbol), 0)) + 1
        _rr_quality_stats['rr_quality_blocks_by_symbol'] = by_symbol
    except (TypeError, ValueError, KeyError, AttributeError):
        record_exception(
            "main._bump_rr_quality_reject",
            operation="update_rr_quality_stats",
            logger=logging.getLogger(__name__),
            symbol=str(symbol),
            recoverable=True,
            extra={"reason_code": str(reason_code)},
        )


def _extract_fill_position(exec_res: Dict[str, Any], action: str, requested_volume: Optional[float]) -> Optional[Dict[str, Any]]:
    positions = exec_res.get("positions") if isinstance(exec_res, dict) else None
    if not isinstance(positions, list) or not positions:
        return None
    expected_side = str(action or "").upper()
    requested_ticket = exec_res.get("order") or exec_res.get("deal")
    requested_ticket_s = str(requested_ticket) if requested_ticket is not None else None
    req_vol = _safe_float(requested_volume)
    best: Optional[Dict[str, Any]] = None
    best_score = -10_000
    for row in positions:
        if not isinstance(row, dict):
            continue
        score = 0
        side = str(row.get("type") or "").upper()
        if expected_side and side == expected_side:
            score += 5
        elif expected_side and side and side != expected_side:
            score -= 3
        ticket = row.get("ticket")
        if requested_ticket_s and ticket is not None and str(ticket) == requested_ticket_s:
            score += 6
        pos_vol = _safe_float(row.get("volume"))
        if req_vol is not None and req_vol > 0 and pos_vol is not None:
            if abs(pos_vol - req_vol) <= max(0.0001, req_vol * 0.05):
                score += 2
        if _safe_float(row.get("price_open")) is not None:
            score += 1
        if score > best_score:
            best_score = score
            best = dict(row)
    return best


def _append_post_fill_event(
    engine_obj: Any,
    *,
    event_type: str,
    reason_code: str,
    symbol: str,
    direction: str,
    ticket: Any,
    signal_entry: Optional[float],
    fill_price: Optional[float],
    sl: Optional[float],
    tp: Optional[float],
    corrected_sl: Optional[float] = None,
    corrected_tp: Optional[float] = None,
) -> None:
    if engine_obj is None or not hasattr(engine_obj, "management_events"):
        return
    try:
        engine_obj.management_events.append(
            {
                "time": datetime.now(timezone.utc).isoformat(),
                "symbol": symbol,
                "ticket": ticket,
                "event": event_type,
                "event_type": event_type,
                "reason_code": str(reason_code),
                "direction": str(direction or "").upper(),
                "signal_entry": signal_entry,
                "fill_price_open": fill_price,
                "sl": sl,
                "tp": tp,
                "corrected_sl": corrected_sl,
                "corrected_tp": corrected_tp,
            }
        )
    except Exception:
        record_exception(
            "main._append_post_fill_event",
            operation="append_management_event",
            logger=logging.getLogger(__name__),
            symbol=symbol,
            recoverable=True,
            extra={"event_type": event_type, "ticket": ticket},
        )


def _close_position_safe(engine_obj: Any, ticket: Any, symbol: str, action: str, reason: str) -> bool:
    if engine_obj is None or not hasattr(engine_obj, "close_position"):
        return False
    if ticket is None or not symbol:
        return False
    try:
        close_res = engine_obj.close_position(ticket, symbol, position_type=str(action or "").upper(), reason=reason)
    except TypeError:
        try:
            close_res = engine_obj.close_position(ticket, symbol, position_type=str(action or "").upper())
        except TypeError:
            close_res = engine_obj.close_position(ticket, symbol)
        except Exception:
            record_exception(
                "main._close_position_safe",
                operation="close_position_retry_without_reason",
                logger=logging.getLogger(__name__),
                symbol=symbol,
                recoverable=True,
                extra={"ticket": ticket, "reason": reason},
            )
            return False
    except Exception:
        record_exception(
            "main._close_position_safe",
            operation="close_position",
            logger=logging.getLogger(__name__),
            symbol=symbol,
            recoverable=True,
            extra={"ticket": ticket, "reason": reason},
        )
        return False

    if isinstance(close_res, dict):
        return bool(close_res.get("success"))
    return bool(close_res)


def _request_async_shutdown(timeout: float = 2.0) -> None:
    try:
        from core import async_runtime
        try:
            async_runtime.initiate_shutdown_from_signal(timeout=timeout)
        except Exception:
            record_exception(
                "main._request_async_shutdown",
                operation="initiate_shutdown",
                logger=logging.getLogger(__name__),
                recoverable=True,
                extra={"timeout": timeout},
            )
    except Exception:
        record_exception(
            "main._request_async_shutdown",
            operation="import_async_runtime",
            logger=logging.getLogger(__name__),
            recoverable=True,
        )


def _cleanup_process_resources(pidfile: Optional[str] = None) -> None:
    try:
        save_bot_state()
    except Exception:
        logging.exception('Failed to persist bot state during cleanup')
    try:
        logging.info(
            '[RACE-GUARD] lock_waits=%d dup_ticket=%d dup_side=%d missing_updates=%d',
            int(_active_trades_stats.get('lock_contention_waits', 0)),
            int(_active_trades_stats.get('duplicate_ticket_prevented', 0)),
            int(_active_trades_stats.get('duplicate_side_prevented', 0)),
            int(_active_trades_stats.get('missing_trade_update_skips', 0)),
        )
        logging.info(
            '[POST-FILL] reanchor=%d invalid=%d modify_attempts=%d modify_failures=%d force_close=%d',
            int(_post_fill_stats.get('post_fill_reanchor_count', 0)),
            int(_post_fill_stats.get('post_fill_invalid_levels_count', 0)),
            int(_post_fill_stats.get('post_fill_modify_attempts', 0)),
            int(_post_fill_stats.get('post_fill_modify_failures', 0)),
            int(_post_fill_stats.get('post_fill_force_close_count', 0)),
        )
        logging.info(
            '[PORTFOLIO-RISK] blocks=%d reasons=%s by_symbol=%s',
            int(_portfolio_risk_stats.get('portfolio_risk_blocks', 0)),
            _portfolio_risk_stats.get('portfolio_risk_reasons', {}),
            _portfolio_risk_stats.get('portfolio_risk_blocks_by_symbol', {}),
        )
        logging.info(
            '[REGIME-GATE] blocks=%d reasons=%s regimes=%s by_symbol=%s',
            int(_regime_gate_stats.get('regime_gate_blocks', 0)),
            _regime_gate_stats.get('regime_gate_reasons', {}),
            _regime_gate_stats.get('regime_gate_regime_counts', {}),
            _regime_gate_stats.get('regime_gate_blocks_by_symbol', {}),
        )
        logging.info(
            '[RR-QUALITY] blocks=%d reasons=%s by_symbol=%s',
            int(_rr_quality_stats.get('rr_quality_blocks', 0)),
            _rr_quality_stats.get('rr_quality_reasons', {}),
            _rr_quality_stats.get('rr_quality_blocks_by_symbol', {}),
        )
        logging.info(
            '[ADAPTIVE-STRICTNESS] cycles=%d changed=%d before=%s after=%s accept_rate=%s reason=%s',
            int(_adaptive_strictness_stats.get('cycles', 0) or 0),
            int(_adaptive_strictness_stats.get('changed_count', 0) or 0),
            _adaptive_strictness_stats.get('last_threshold_before'),
            _adaptive_strictness_stats.get('last_threshold_after'),
            _adaptive_strictness_stats.get('last_accept_rate'),
            _adaptive_strictness_stats.get('last_reason'),
        )
        logging.info(
            '[RISK-BRAKE] evaluations=%d active=%d forced_shadow=%d blocked_new_orders=%d last_reason=%s daily_dd=%.3f weekly_dd=%.3f',
            int(_risk_brake_stats.get('evaluations', 0) or 0),
            int(_risk_brake_stats.get('active_count', 0) or 0),
            int(_risk_brake_stats.get('forced_shadow_count', 0) or 0),
            int(_risk_brake_stats.get('blocked_new_orders_count', 0) or 0),
            _risk_brake_stats.get('last_reason'),
            float(_risk_brake_stats.get('last_daily_drawdown_pct', 0.0) or 0.0),
            float(_risk_brake_stats.get('last_weekly_drawdown_pct', 0.0) or 0.0),
        )
        logging.info(
            '[EXEC-DRIFT] samples=%d breaches=%d forced_shadow=%d reason=%s mean_slip_pts=%.3f wrong_side_rate=%.3f reanchor_rate=%.3f',
            int(_execution_drift_stats.get('samples', 0) or 0),
            int(_execution_drift_stats.get('breach_count', 0) or 0),
            int(_execution_drift_stats.get('forced_shadow_count', 0) or 0),
            _execution_drift_stats.get('last_reason'),
            float(_execution_drift_stats.get('last_slippage_mean_points', 0.0) or 0.0),
            float(_execution_drift_stats.get('last_wrong_side_rate', 0.0) or 0.0),
            float(_execution_drift_stats.get('last_reanchor_rate', 0.0) or 0.0),
        )
        logging.info(
            '[REJECT-REPORT] updates=%d flushes=%d last_reason=%s last_path=%s',
            int(_reject_report_stats.get('updates', 0) or 0),
            int(_reject_report_stats.get('flush_count', 0) or 0),
            _reject_report_stats.get('last_reason'),
            _reject_report_stats.get('last_path'),
        )
    except Exception:
        record_exception(
            "main._cleanup_process_resources",
            operation="log_active_trade_stats",
            logger=logging.getLogger(__name__),
            recoverable=True,
        )
    try:
        if db:
            db.close()
    except Exception:
        logging.exception('Failed closing DB during cleanup')
    try:
        if engine:
            engine.shutdown()
    except Exception:
        logging.exception('Failed shutting down engine during cleanup')
    try:
        pid_path = pidfile or os.path.join(BASE_DIR, 'bot.pid')
        if os.path.exists(pid_path):
            os.remove(pid_path)
    except Exception:
        logging.exception('Failed removing pidfile during cleanup')
    try:
        exc_stats = snapshot_exception_counters(reset=False)
        logging.info(
            "[EXCEPTION-STATS] count=%s by_location=%s",
            exc_stats.get("exceptions_caught_count", 0),
            exc_stats.get("exceptions_by_location", {}),
        )
    except Exception:
        logging.exception("Failed logging exception counters during cleanup")


def run_cycle(engine_obj: Any, symbols: List[str], verbose: bool = False) -> int:
    """Run a single scan cycle: iterate symbols, detect SMC structures, emit signals.
    
    Returns the number of signals generated in this cycle (for keepalive tracking).
    """
    global _last_control_enabled, _last_control_mode, _last_control_log_at
    signals_count = 0
    try:
        try:
            control_state = read_control_state()
        except Exception:
            control_state = {"enabled": True, "mode": "live", "source": "fallback_on_error"}
        enabled = bool(control_state.get("enabled", True))
        control_mode = str(control_state.get("mode", "live") or "live").strip().lower()
        if control_mode not in ("live", "shadow"):
            control_mode = "live"
        now_utc = datetime.now(timezone.utc)
        should_log_state = False
        if _last_control_enabled is None or _last_control_enabled != enabled or _last_control_mode != control_mode:
            should_log_state = True
        elif _last_control_log_at is None:
            should_log_state = True
        elif (now_utc - _last_control_log_at).total_seconds() >= 60.0:
            should_log_state = True

        if should_log_state:
            if enabled:
                logging.info(
                    "[CONTROL] Robot enabled mode=%s (source=%s updated_by=%s updated_at=%s reason=%s)",
                    str(control_mode).upper(),
                    control_state.get("source"),
                    control_state.get("updated_by"),
                    control_state.get("updated_at"),
                    control_state.get("reason"),
                )
            else:
                logging.warning(
                    "[CONTROL] Robot disabled: scan/execution paused mode=%s (source=%s updated_by=%s updated_at=%s reason=%s)",
                    str(control_mode).upper(),
                    control_state.get("source"),
                    control_state.get("updated_by"),
                    control_state.get("updated_at"),
                    control_state.get("reason"),
                )
            _last_control_log_at = now_utc
        _last_control_enabled = enabled
        _last_control_mode = control_mode

        if not enabled:
            return 0

        logging.info('[HEARTBEAT] Starting scan for %d symbols...', len(symbols))
        if verbose:
            print(f'[SCAN START] {len(symbols)} symbols to analyze')
        
        # execution mode read from config (main module-level config_loader)
        try:
            cfg_local = config_loader.config.load() or {}
            exec_cfg = cfg_local.get('execution', {}) if isinstance(cfg_local, dict) else {}
            dry_mode = bool(exec_cfg.get('dry_run_orders', False))
            enforce_data_freshness = bool(exec_cfg.get('enforce_data_freshness', True))
            signal_use_closed_bars_only = bool(exec_cfg.get('signal_use_closed_bars_only', False))
            incremental_enabled = bool(exec_cfg.get("incremental_data_enabled", False))
            risk_percent_cfg = _resolve_risk_percent(cfg_local)
            max_open_trades = _resolve_max_open_trades(cfg_local)
            scan_tf = _resolve_scan_timeframe(cfg_local)
            mtf_enabled = bool(config_loader.resolve_timeframes(cfg_local).get("mtf_enabled", False))
            strategy_cfg = cfg_local.get('strategy', {}) if isinstance(cfg_local, dict) else {}
            dedup_enabled = bool(strategy_cfg.get('signal_dedup_enabled', False))
            dedup_cooldown_bars = max(1, int(strategy_cfg.get('signal_dedup_cooldown_bars', 12)))
            dedup_bucket_atr_mult = float(strategy_cfg.get('signal_dedup_atr_bucket_mult', 0.25))
            logging_cfg = cfg_local.get('logging', {}) if isinstance(cfg_local, dict) else {}
            signal_log_enabled = bool(logging_cfg.get('signal_detect_log_enabled', False))
            signal_log_level = level_from_name(logging_cfg.get('signal_detect_log_min_level', 'DEBUG'), default=logging.DEBUG)
            if signal_log_enabled:
                install_signal_console_coloring()
            itee_enabled = bool(is_itee_enabled(cfg_local))
            itee_recommended_candles = max(30, int((cfg_local.get("itee", {}) if isinstance(cfg_local, dict) else {}).get("recommended_candles", 500)))
            avandra_enabled = bool(is_avandra_enabled(cfg_local))
            avandra_recommended_candles = max(
                40,
                int((cfg_local.get("avandra", {}) if isinstance(cfg_local, dict) else {}).get("recommended_candles", 500)),
            )
            ghost_enabled = bool(is_ghost_enabled(cfg_local))
            ghost_recommended_candles = max(
                20,
                int((cfg_local.get("ghost_sl", {}) if isinstance(cfg_local, dict) else {}).get("recommended_candles", 120)),
            )
            wall_hunter_enabled = bool(is_wall_hunter_enabled(cfg_local))
            wall_hunter_recommended_candles = max(
                300,
                int((cfg_local.get("wall_hunter", {}) if isinstance(cfg_local, dict) else {}).get("recommended_candles", 320)),
            )
            blueprint_primary = bool(is_primary_strategy_enabled(cfg_local if isinstance(cfg_local, dict) else {}))
            unified_tf_requirements = compute_unified_timeframe_requirements(
                cfg_local if isinstance(cfg_local, dict) else {}
            )
            symbol_cfg_map = {
                str(sym).upper(): apply_symbol_profile(cfg_local if isinstance(cfg_local, dict) else {}, str(sym))
                for sym in symbols
            }
        except Exception:
            record_exception(
                "main.run_cycle",
                operation="load_runtime_config",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
            cfg_local = {}
            dry_mode = False
            enforce_data_freshness = True
            signal_use_closed_bars_only = False
            incremental_enabled = False
            risk_percent_cfg = 1.0
            max_open_trades = 5
            scan_tf = "H4"
            mtf_enabled = False
            dedup_enabled = False
            dedup_cooldown_bars = 12
            dedup_bucket_atr_mult = 0.25
            signal_log_enabled = False
            signal_log_level = logging.DEBUG
            itee_enabled = False
            itee_recommended_candles = 500
            avandra_enabled = False
            avandra_recommended_candles = 500
            ghost_enabled = False
            ghost_recommended_candles = 120
            wall_hunter_enabled = False
            wall_hunter_recommended_candles = 320
            blueprint_primary = False
            unified_tf_requirements = {"H4": 300, "H1": 300, "M15": 300, "D1": 300}
            symbol_cfg_map = {str(sym).upper(): (cfg_local if isinstance(cfg_local, dict) else {}) for sym in symbols}

        if control_mode == "shadow":
            if not dry_mode:
                logging.info("[CONTROL] Shadow mode active -> forcing dry_run_orders=True for this cycle")
            dry_mode = True

        block_new_orders_due_to_brake = False
        try:
            acct_balance_now = None
            if engine_obj is not None and hasattr(engine_obj, "get_account_balance"):
                try:
                    acct_balance_now = float(engine_obj.get_account_balance())
                except Exception:
                    acct_balance_now = None
            risk_brake_summary = evaluate_risk_brake(
                cfg_local if isinstance(cfg_local, dict) else {},
                account_balance=acct_balance_now,
                state=_risk_brake_state,
            )
            _risk_brake_stats["evaluations"] = int(_risk_brake_stats.get("evaluations", 0) or 0) + 1
            _risk_brake_stats["last_reason"] = str(risk_brake_summary.get("reason", "UNKNOWN"))
            _risk_brake_stats["last_daily_drawdown_pct"] = float(
                risk_brake_summary.get("daily_drawdown_pct", 0.0) or 0.0
            )
            _risk_brake_stats["last_weekly_drawdown_pct"] = float(
                risk_brake_summary.get("weekly_drawdown_pct", 0.0) or 0.0
            )
            if bool(risk_brake_summary.get("active", False)):
                _risk_brake_stats["active_count"] = int(_risk_brake_stats.get("active_count", 0) or 0) + 1
                if bool(risk_brake_summary.get("force_shadow", False)):
                    if not dry_mode:
                        logging.warning(
                            "[RISK-BRAKE] active reason=%s mode=SHADOW_ONLY -> forcing dry_run_orders=True",
                            risk_brake_summary.get("reason"),
                        )
                    dry_mode = True
                    _risk_brake_stats["forced_shadow_count"] = int(
                        _risk_brake_stats.get("forced_shadow_count", 0) or 0
                    ) + 1
                if not bool(risk_brake_summary.get("allow_new_orders", True)):
                    block_new_orders_due_to_brake = True
                    _risk_brake_stats["blocked_new_orders_count"] = int(
                        _risk_brake_stats.get("blocked_new_orders_count", 0) or 0
                    ) + 1
                    logging.warning(
                        "[RISK-BRAKE] active reason=%s mode=BLOCK_NEW -> new orders blocked in this cycle",
                        risk_brake_summary.get("reason"),
                    )
        except Exception:
            record_exception(
                "main.run_cycle",
                operation="evaluate_risk_brake",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )

        cycle_detected_signals = 0
        cycle_accepted_signals = 0

        if not dry_mode and engine_obj is not None and hasattr(engine_obj, 'get_open_positions'):
            try:
                broker_positions = engine_obj.get_open_positions()
                open_tickets = {str(p.get('ticket')) for p in broker_positions if p.get('ticket') is not None}
                stale_tickets = [
                    t.get('position_ticket')
                    for t in _active_trades_snapshot()
                    if t.get('position_ticket') is not None and str(t.get('position_ticket')) not in open_tickets
                ]
                removed = _remove_active_trades_by_tickets(stale_tickets, context='run_cycle_pre_scan_prune')
                for t in removed:
                    try:
                        if state_mgr is not None:
                            state_mgr.remove_trade(str(t.get('position_ticket')))
                    except Exception:
                        logging.exception('[EXEC] Failed to remove stale trade %s from state DB', t.get('position_ticket'))
                if removed:
                    logging.info('[EXEC] Pruned %d stale local trade(s) before scanning', len(removed))
            except Exception:
                record_exception(
                    "main.run_cycle",
                    operation="pre_scan_broker_sync",
                    logger=logging.getLogger(__name__),
                    symbol="*",
                    timeframe=scan_tf,
                    recoverable=True,
                )
        for symbol in symbols:
            try:
                if verbose:
                    logging.info('[SCAN] Analyzing %s', symbol)
                cfg_symbol = symbol_cfg_map.get(str(symbol).upper(), cfg_local if isinstance(cfg_local, dict) else {})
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
                risk_percent_cfg_symbol = _resolve_risk_percent(cfg_symbol if isinstance(cfg_symbol, dict) else {})

                shared_tf_frames = prefetch_symbol_timeframes(
                    BASE_DIR,
                    symbol,
                    engine_obj,
                    cfg_symbol if isinstance(cfg_symbol, dict) else {},
                    requirements=unified_tf_requirements,
                    closed_only=bool(signal_use_closed_bars_only),
                    incremental=bool(incremental_enabled),
                )
                shared_tf_frame_cache: Dict[Tuple[str, int], Optional[Any]] = {}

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
                    BASE_DIR,
                    symbol,
                    engine_obj,
                    cfg_symbol if isinstance(cfg_symbol, dict) else {},
                    preloaded_by_tf=shared_tf_frames,
                )
                df_entry = bundle.get('df_entry')
                df_trend = bundle.get('df_trend')
                df_confirm = bundle.get('df_confirm')
                primary_tf = str(bundle.get('primary_tf') or scan_tf).upper()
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
                        record_exception(
                            "main.run_cycle",
                            operation="itee_observer",
                            logger=logging.getLogger(__name__),
                            symbol=symbol,
                            timeframe=primary_tf,
                            recoverable=True,
                        )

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
                        record_exception(
                            "main.run_cycle",
                            operation="avandra_observer",
                            logger=logging.getLogger(__name__),
                            symbol=symbol,
                            timeframe=primary_tf,
                            recoverable=True,
                        )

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
                        record_exception(
                            "main.run_cycle",
                            operation="ghost_observer",
                            logger=logging.getLogger(__name__),
                            symbol=symbol,
                            timeframe=primary_tf,
                            recoverable=True,
                        )
                if wall_hunter_enabled and not blueprint_primary:
                    try:
                        run_wall_hunter_observer(
                            symbol=symbol,
                            h4_df=_shared_tf_frame("H4", wall_hunter_recommended_candles),
                            cfg=cfg_symbol if isinstance(cfg_symbol, dict) else {},
                            logger=logging.getLogger(__name__),
                        )
                    except Exception:
                        record_exception(
                            "main.run_cycle",
                            operation="wall_hunter_observer",
                            logger=logging.getLogger(__name__),
                            symbol=symbol,
                            timeframe=primary_tf,
                            recoverable=True,
                        )

                if df_entry is not None and len(df_entry) > 0:
                    df = df_entry
                    try:
                        df = ensure_volume(df, symbol=symbol, engine=engine_obj)
                    except Exception:
                        record_exception(
                            "main.run_cycle",
                            operation="ensure_volume",
                            logger=logging.getLogger(__name__),
                            symbol=symbol,
                            timeframe=primary_tf,
                            recoverable=True,
                        )

                    if enforce_data_freshness:
                        try:
                            period_minutes = _timeframe_minutes(primary_tf)
                            if not is_data_fresh(df, period_minutes=period_minutes):
                                logging.warning('[SCAN] %s skipped: stale market data', symbol)
                                continue
                        except Exception:
                            record_exception(
                                "main.run_cycle",
                                operation="data_freshness_check",
                                logger=logging.getLogger(__name__),
                                symbol=symbol,
                                timeframe=primary_tf,
                                recoverable=True,
                            )

                    entry_tf_for_symbol = str(bundle.get('entry_tf') or primary_tf).upper()
                    if signal_use_closed_bars_only:
                        try:
                            if 'time' in df.columns and len(df) > 0:
                                bar_marker = str(df['time'].iat[-1])
                            else:
                                bar_marker = f'idx:{max(0, len(df) - 1)}'
                        except Exception:
                            bar_marker = f'idx:{max(0, len(df) - 1)}'
                        marker_key = (str(symbol).upper(), str(entry_tf_for_symbol).upper())
                        prev_marker = _last_scanned_bar_marker_by_symbol_tf.get(marker_key)
                        if prev_marker == bar_marker:
                            logging.debug(
                                '[SCAN] %s skipped: no new closed candle on %s (marker=%s)',
                                symbol,
                                entry_tf_for_symbol,
                                bar_marker,
                            )
                            continue
                        _last_scanned_bar_marker_by_symbol_tf[marker_key] = bar_marker

                    symbol_info_bp = None
                    if engine_obj is not None and hasattr(engine_obj, "get_symbol_info"):
                        try:
                            symbol_info_bp = engine_obj.get_symbol_info(symbol)
                        except Exception:
                            symbol_info_bp = None
                    candidate_signals, _ = generate_runtime_signals(
                        symbol=symbol,
                        frames_by_tf=shared_tf_frames,
                        cfg=cfg_symbol if isinstance(cfg_symbol, dict) else {},
                        symbol_info=symbol_info_bp if isinstance(symbol_info_bp, dict) else None,
                        logger=logging.getLogger(__name__),
                    )
                    try:
                        sdiag = snapshot_blueprint_diagnostics() if blueprint_primary else {}
                        cycle_detected_signals += int(sdiag.get("detected_count", 0) or 0)
                        cycle_accepted_signals += int(sdiag.get("accepted_count", 0) or 0)
                        if not blueprint_primary:
                            rr_summary = update_reject_report(
                                cfg_local if isinstance(cfg_local, dict) else {},
                                state=_reject_report_state,
                                symbol=symbol,
                                signal_log_diag=sdiag,
                            )
                            _reject_report_stats["updates"] = int(_reject_report_stats.get("updates", 0) or 0) + 1
                            _reject_report_stats["last_reason"] = str(rr_summary.get("reason", "UNKNOWN"))
                            if bool(rr_summary.get("flushed", False)):
                                _reject_report_stats["flush_count"] = int(
                                    _reject_report_stats.get("flush_count", 0) or 0
                                ) + 1
                                _reject_report_stats["last_path"] = rr_summary.get("path")
                                logging.info(
                                    "[REJECT-REPORT] flushed path=%s symbol=%s",
                                    rr_summary.get("path"),
                                    symbol,
                                )
                    except Exception:
                        record_exception(
                            "main.run_cycle",
                            operation="collect_signal_log_diagnostics",
                            logger=logging.getLogger(__name__),
                            symbol=symbol,
                            timeframe=primary_tf,
                            recoverable=True,
                        )
                    atr_for_dedup = atr_from_frame(
                        df,
                        period=int(execution_cfg_symbol.get('atr_window', 14)),
                    )
                    dedup_state = _signal_dedup_state_by_symbol.setdefault(symbol, {})
                    candidate_signals, dedup_blocked = apply_signal_dedup(
                        candidate_signals,
                        symbol=symbol,
                        entry_tf=entry_tf_for_symbol,
                        current_bar_index=max(0, len(df) - 1),
                        atr_value=atr_for_dedup,
                        state=dedup_state,
                        enabled=bool(dedup_enabled_symbol),
                        cooldown_bars=dedup_cooldown_bars_symbol,
                        bucket_atr_mult=dedup_bucket_atr_mult_symbol,
                    )
                    if dedup_blocked:
                        logging.info('[SCAN] %s dedup blocked %d overlapping signal(s)', symbol, len(dedup_blocked))
                    
                    if candidate_signals and len(candidate_signals) > 0:
                        try:
                            vol_info_now = analyze_volatility(df) if len(df) > 0 else {}
                            regime_now = str((vol_info_now or {}).get('regime', 'NORMAL')).upper()
                        except Exception:
                            regime_now = 'NORMAL'
                        signals_count += len(candidate_signals)
                        for sig in candidate_signals:
                            if block_new_orders_due_to_brake:
                                logging.info(
                                    '[EXEC] Risk brake blocked new order for %s %s (reason=%s)',
                                    symbol,
                                    str(getattr(sig, 'direction', '')).upper(),
                                    _risk_brake_stats.get('last_reason'),
                                )
                                if signal_log_enabled:
                                    action_tmp = 'BUY' if getattr(sig, 'direction', '').lower().startswith('b') else 'SELL'
                                    brake_reason = str(_risk_brake_stats.get('last_reason'))
                                    emit_signal_event(
                                        logging.getLogger(__name__),
                                        level=signal_log_level,
                                        event='SIGNAL_REJECTED',
                                        symbol=symbol,
                                        direction=action_tmp,
                                        message=(
                                            f'event=SIGNAL_REJECTED | symbol={symbol} | direction={action_tmp} | '
                                            f'tf={primary_tf} | reason=RISK_BRAKE_{brake_reason}'
                                        ),
                                        extra={
                                            'signal_reason': f'RISK_BRAKE_{brake_reason}',
                                            'signal_tf': str(primary_tf),
                                        },
                                    )
                                continue
                            logging.info('[SIGNAL DETECTED] %s | Direction=%s | Entry=%.5f | Score=%.2f', 
                                       symbol, sig.direction, sig.entry_price, sig.confidence_score)
                            if verbose:
                                print(f'[SIGNAL] {symbol} {sig.direction.upper()} @ {sig.entry_price:.5f} (conf={sig.confidence_score:.0f}%)')

                            action = 'BUY' if getattr(sig, 'direction', '').lower().startswith('b') else 'SELL'
                            rg_ok, rg_reason, rg_ctx = evaluate_regime_gate(
                                regime=regime_now,
                                direction=action,
                                strategy_cfg=strategy_cfg_symbol,
                            )
                            if not rg_ok:
                                _bump_regime_gate_reject(str(rg_reason), regime_now, symbol)
                                logging.info(
                                    '[EXEC] Regime gate blocked %s %s: regime=%s reason=%s detail=%s',
                                    symbol,
                                    action,
                                    regime_now,
                                    rg_reason,
                                    rg_ctx,
                                )
                                if signal_log_enabled:
                                    emit_signal_event(
                                        logging.getLogger(__name__),
                                        level=signal_log_level,
                                        event='SIGNAL_REJECTED',
                                        symbol=symbol,
                                        direction=action,
                                        message=(
                                            f'event=SIGNAL_REJECTED | symbol={symbol} | direction={action} | '
                                            f'tf={primary_tf} | reason=REGIME_GATE_{rg_reason} | regime={regime_now}'
                                        ),
                                        extra={
                                            'signal_reason': f'REGIME_GATE_{rg_reason}',
                                            'signal_tf': str(primary_tf),
                                        },
                                    )
                                continue
                            risk_cfg_local = risk_cfg_symbol
                            signal_risk_percent = signal_effective_risk_percent(sig, risk_percent_cfg_symbol)
                            pr_ok, pr_reason, pr_ctx = evaluate_portfolio_risk(
                                candidate_symbol=symbol,
                                candidate_direction=action,
                                candidate_risk_percent=float(signal_risk_percent),
                                open_positions=_active_trades_snapshot(),
                                pending_orders=None,
                                risk_cfg=risk_cfg_local,
                            )
                            if not pr_ok:
                                _bump_portfolio_risk_reject(str(pr_reason), symbol)
                                logging.info(
                                    '[EXEC] Portfolio risk blocked %s %s: reason=%s detail=%s',
                                    symbol,
                                    action,
                                    pr_reason,
                                    pr_ctx,
                                )
                                if signal_log_enabled:
                                    emit_signal_event(
                                        logging.getLogger(__name__),
                                        level=signal_log_level,
                                        event='SIGNAL_REJECTED',
                                        symbol=symbol,
                                        direction=action,
                                        message=(
                                            f'event=SIGNAL_REJECTED | symbol={symbol} | direction={action} | '
                                            f'tf={primary_tf} | reason=PORTFOLIO_RISK_{pr_reason}'
                                        ),
                                        extra={
                                            'signal_reason': f'PORTFOLIO_RISK_{pr_reason}',
                                            'signal_tf': str(primary_tf),
                                        },
                                    )
                                continue

                            # Risk calculation
                            try:
                                sl_val = getattr(sig, 'sl', None)
                                entry_val = getattr(sig, 'entry_price', getattr(sig, 'entry', None))
                                tp_val = getattr(sig, 'tp', None)
                                if sl_val is None or entry_val is None:
                                    logging.warning('[EXEC] Skipping execution: missing SL or entry for %s', symbol)
                                    continue

                                info = {}
                                if engine_obj is not None and hasattr(engine_obj, 'get_symbol_info'):
                                    try:
                                        info = engine_obj.get_symbol_info(symbol) or {}
                                    except Exception:
                                        record_exception(
                                            "main.run_cycle",
                                            operation="get_symbol_info",
                                            logger=logging.getLogger(__name__),
                                            symbol=symbol,
                                            timeframe=primary_tf,
                                            recoverable=True,
                                        )
                                        info = {}
                                tick_size = info.get('tick_size') or info.get('point')
                                point = info.get('point')
                                try:
                                    min_stop_points = int(risk_cfg_local.get('min_stop_points', 10))
                                except Exception:
                                    min_stop_points = 10
                                try:
                                    max_spread_cfg = float(risk_cfg_local.get('max_spread', 0.0))
                                except Exception:
                                    max_spread_cfg = 0.0
                                try:
                                    min_sl_spread_ratio_cfg = float(risk_cfg_local.get('min_sl_spread_ratio', 0.0))
                                except Exception:
                                    min_sl_spread_ratio_cfg = 0.0
                                auto_adjust_sl_for_spread = bool(risk_cfg_local.get('auto_adjust_sl_for_spread', False))
                                spread_price = info.get('spread_price')
                                spread_points = info.get('spread_points')
                                if spread_points is None:
                                    spread_points = spread_price_to_points(
                                        spread_price,
                                        point=point,
                                        tick_size=tick_size,
                                    )
                                max_spread_points = resolve_max_spread_points(
                                    symbol,
                                    risk_cfg_local,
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

                                is_levels_ok, levels_reason, norm_sl, norm_tp = validate_levels(
                                    symbol=symbol,
                                    direction=action,
                                    entry_price=float(entry_val),
                                    sl=float(sl_val),
                                    tp=float(tp_val) if tp_val is not None else float(entry_val),
                                    spread=spread_price,
                                    spread_points=spread_points,
                                    tick_size=tick_size,
                                    min_stop_distance=min_stop_distance,
                                    freeze_level=freeze_level_price,
                                    max_spread=max_spread_cfg if (max_spread_cfg > 0 and (max_spread_points is None or max_spread_points <= 0)) else None,
                                    max_spread_points=max_spread_points,
                                    min_sl_spread_ratio=min_sl_spread_ratio_cfg if min_sl_spread_ratio_cfg > 0 else None,
                                )
                                if not is_levels_ok:
                                    if (
                                        auto_adjust_sl_for_spread
                                        and str(levels_reason) == 'SL_TOO_CLOSE_FOR_SPREAD'
                                        and min_sl_spread_ratio_cfg > 0
                                    ):
                                        adj_sl, adj_tp, adj_reason = widen_levels_for_spread_floor(
                                            direction=action,
                                            entry_price=float(entry_val),
                                            sl=float(sl_val),
                                            tp=float(tp_val) if tp_val is not None else float(entry_val),
                                            spread=spread_price,
                                            min_sl_spread_ratio=min_sl_spread_ratio_cfg,
                                            tick_size=tick_size,
                                        )
                                        if adj_sl is not None and adj_tp is not None:
                                            adj_ok, adj_levels_reason, adj_norm_sl, adj_norm_tp = validate_levels(
                                                symbol=symbol,
                                                direction=action,
                                                entry_price=float(entry_val),
                                                sl=float(adj_sl),
                                                tp=float(adj_tp),
                                                spread=spread_price,
                                                spread_points=spread_points,
                                                tick_size=tick_size,
                                                min_stop_distance=min_stop_distance,
                                                freeze_level=freeze_level_price,
                                                max_spread=max_spread_cfg if (max_spread_cfg > 0 and (max_spread_points is None or max_spread_points <= 0)) else None,
                                                max_spread_points=max_spread_points,
                                                min_sl_spread_ratio=min_sl_spread_ratio_cfg if min_sl_spread_ratio_cfg > 0 else None,
                                            )
                                            if adj_ok:
                                                is_levels_ok = True
                                                levels_reason = str(adj_reason or SPREAD_FLOOR_ADJUSTED)
                                                norm_sl = adj_norm_sl if adj_norm_sl is not None else float(adj_sl)
                                                norm_tp = adj_norm_tp if adj_norm_tp is not None else float(adj_tp)
                                                logging.info(
                                                    '[EXEC] Spread-floor adjustment applied for %s %s: reason=%s sl=%.8f tp=%.8f',
                                                    symbol,
                                                    action,
                                                    levels_reason,
                                                    float(norm_sl),
                                                    float(norm_tp),
                                                )
                                            else:
                                                levels_reason = adj_levels_reason
                                    logging.warning(
                                        '[EXEC] Level validation failed for %s %s: %s (spread_points=%s max_spread_points=%s spread_price=%s)',
                                        symbol,
                                        action,
                                        levels_reason,
                                        spread_points,
                                        max_spread_points,
                                        spread_price,
                                    )
                                    if signal_log_enabled:
                                        emit_signal_event(
                                            logging.getLogger(__name__),
                                            level=signal_log_level,
                                            event='SIGNAL_REJECTED',
                                            symbol=symbol,
                                            direction=action,
                                            message=(
                                                f'event=SIGNAL_REJECTED | symbol={symbol} | direction={action} | '
                                                f'tf={primary_tf} | reason=INVALID_LEVELS_{levels_reason}'
                                            ),
                                            extra={
                                                'signal_reason': f'INVALID_LEVELS_{levels_reason}',
                                                'signal_tf': str(primary_tf),
                                            },
                                        )
                                    continue

                                sl_val = float(norm_sl) if norm_sl is not None else float(sl_val)
                                tp_val = float(norm_tp) if norm_tp is not None else (float(tp_val) if tp_val is not None else None)
                                rr_guard_enabled = False
                                min_rr_floor = 0.0
                                try:
                                    strategy_cfg_local = strategy_cfg_symbol
                                    rr_guard_enabled = bool(strategy_cfg_local.get('rr_quality_guard_enabled', False))
                                    min_rr_floor = float(strategy_cfg_local.get('min_rr_quality_floor', 0.0) or 0.0)
                                except Exception:
                                    rr_guard_enabled = False
                                    min_rr_floor = 0.0
                                if rr_guard_enabled and min_rr_floor > 0:
                                    rr_ok, rr_reason, rr_ratio_now = validate_rr_floor(
                                        direction=action,
                                        entry_price=float(entry_val),
                                        sl=float(sl_val),
                                        tp=float(tp_val) if tp_val is not None else float(entry_val),
                                        min_rr_floor=min_rr_floor,
                                    )
                                    if not rr_ok:
                                        _bump_rr_quality_reject(rr_reason, symbol)
                                        logging.info(
                                            '[EXEC] RR quality rejected for %s %s: reason=%s rr=%.4f floor=%.4f',
                                            symbol,
                                            action,
                                            rr_reason,
                                            float(rr_ratio_now or 0.0),
                                            float(min_rr_floor),
                                        )
                                        if signal_log_enabled:
                                            emit_signal_event(
                                                logging.getLogger(__name__),
                                                level=signal_log_level,
                                                event='SIGNAL_REJECTED',
                                                symbol=symbol,
                                                direction=action,
                                                message=(
                                                    f'event=SIGNAL_REJECTED | symbol={symbol} | direction={action} | '
                                                    f'tf={primary_tf} | reason=RR_QUALITY_{rr_reason}'
                                                ),
                                                extra={
                                                    'signal_reason': f'RR_QUALITY_{rr_reason}',
                                                    'signal_tf': str(primary_tf),
                                                    'rr_ratio': float(rr_ratio_now or 0.0),
                                                    'rr_floor': float(min_rr_floor),
                                                },
                                            )
                                        continue
                                risk_distance = abs(float(entry_val) - float(sl_val))
                                try:
                                    ts = float(tick_size) if tick_size is not None else None
                                    sl_distance = (risk_distance / ts) if ts is not None and ts > 0 else risk_distance
                                except Exception:
                                    sl_distance = risk_distance

                                try:
                                    acct_balance = float((engine_obj or NullEngine()).get_account_balance())
                                except Exception:
                                    acct_balance = None
                                try:
                                    free_margin = float((engine_obj or NullEngine()).get_account_free_margin()) if hasattr((engine_obj or NullEngine()), 'get_account_free_margin') else acct_balance
                                except Exception:
                                    free_margin = acct_balance
                                try:
                                    max_cap = float(risk_cfg_local.get('max_lot_cap', 1.0))
                                except Exception:
                                    max_cap = 1.0
                                try:
                                    min_volume_policy = str(risk_cfg_local.get('min_volume_policy', 'REJECT')).strip().upper()
                                except Exception:
                                    min_volume_policy = 'REJECT'
                                try:
                                    max_risk_mult_round = float(risk_cfg_local.get('max_risk_multiplier_when_rounding', 1.2))
                                except Exception:
                                    max_risk_mult_round = 1.2
                                max_vol_broker = info.get('volume_max')
                                max_vol_effective = max_cap
                                try:
                                    if max_vol_broker is not None and float(max_vol_broker) > 0:
                                        max_vol_effective = min(float(max_vol_broker), float(max_cap))
                                except Exception:
                                    max_vol_effective = max_cap

                                signal_risk_percent = signal_effective_risk_percent(sig, risk_percent_cfg_symbol)
                                vol_ok, vol_reason, vol = compute_volume(
                                    symbol=symbol,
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
                                    logging.warning('[EXEC] Risk calc rejected for %s %s: %s', symbol, action, vol_reason)
                                    if signal_log_enabled:
                                        emit_signal_event(
                                            logging.getLogger(__name__),
                                            level=signal_log_level,
                                            event='SIGNAL_REJECTED',
                                            symbol=symbol,
                                            direction=action,
                                            message=(
                                                f'event=SIGNAL_REJECTED | symbol={symbol} | direction={action} | '
                                                f'tf={primary_tf} | reason=RISK_CALC_{vol_reason}'
                                            ),
                                            extra={
                                                'signal_reason': f'RISK_CALC_{vol_reason}',
                                                'signal_tf': str(primary_tf),
                                            },
                                        )
                                    continue
                            except Exception:
                                record_exception(
                                    "main.run_cycle",
                                    operation="risk_calc",
                                    logger=logging.getLogger(__name__),
                                    symbol=symbol,
                                    timeframe=primary_tf,
                                    recoverable=True,
                                )
                                continue

                            # Execute: DRY or LIVE
                            try:
                                if _active_trades_count() >= int(max_open_trades):
                                    logging.info('[EXEC] Max open trades reached (%s); skipping %s %s', max_open_trades, symbol, action)
                                    continue

                                # Duplicate guard: do not open same-side position for same symbol twice.
                                if _has_active_trade_side(symbol, action):
                                    logging.info('[EXEC] Skip duplicate local position for %s %s', symbol, action)
                                    continue

                                if not dry_mode and engine_obj is not None:
                                    try:
                                        if hasattr(engine_obj, 'check_open_position_side'):
                                            if bool(engine_obj.check_open_position_side(symbol, action)):
                                                logging.info('[EXEC] Skip %s: broker already has %s position', symbol, action)
                                                continue
                                        elif hasattr(engine_obj, 'check_open_positions'):
                                            if bool(engine_obj.check_open_positions(symbol)):
                                                logging.info('[EXEC] Skip %s: broker already has open position(s)', symbol)
                                                continue
                                    except Exception:
                                        record_exception(
                                            "main.run_cycle",
                                            operation="broker_duplicate_check",
                                            logger=logging.getLogger(__name__),
                                            symbol=symbol,
                                            timeframe=primary_tf,
                                            recoverable=True,
                                        )

                                if dry_mode:
                                    # Dry-run execution: pass DB and state_mgr (may be null) for optional persistence
                                    res = execute_dry_order(sig, {'volume': vol}, context_score=getattr(sig, 'confidence_score', None), db=db if isinstance(db, DatabaseManager) else None, state_mgr=state_mgr)
                                    logging.info('[EXEC][DRY] mode=DRY symbol=%s signal_id=%s lot=%s risk_percent=%s score=%s result=%s', symbol, getattr(sig, 'signal_id', None), vol, signal_risk_percent, getattr(sig, 'confidence_score', None), res)
                                    if res.get('ok'):
                                        try:
                                            signal_entry = _safe_float(entry_val)
                                            canonical_entry = signal_entry if signal_entry is not None else _safe_float(getattr(sig, "entry_price", None))
                                            sim_ticket = res.get('sim_id')
                                            if sim_ticket is not None:
                                                appended = _append_active_trade_if_absent({
                                                    'symbol': symbol,
                                                    'type': str(getattr(sig, 'direction', 'buy')).upper(),
                                                    'entry': float(canonical_entry or 0.0),
                                                    'entry_price': float(canonical_entry or 0.0),
                                                    'signal_entry': float(signal_entry) if signal_entry is not None else None,
                                                    'fill_price_open': float(canonical_entry or 0.0),
                                                    'sl': float(sl_val or 0.0),
                                                    'tp': float(tp_val or 0.0),
                                                    'initial_sl': float(sl_val or 0.0),
                                                    'signal_id': getattr(sig, 'signal_id', None),
                                                    'tg_msg_id': None,
                                                    'position_ticket': sim_ticket,
                                                    'volume': float(vol),
                                                    'risk_percent': float(signal_risk_percent),
                                                    'partial_taken': False,
                                                    'timestamp': datetime.now(timezone.utc).isoformat(),
                                                })
                                                if not appended:
                                                    logging.debug('[RACE-GUARD] Prevented duplicate dry trade append for %s ticket=%s', symbol, sim_ticket)
                                        except Exception:
                                            record_exception(
                                                "main.run_cycle",
                                                operation="append_dry_trade",
                                                logger=logging.getLogger(__name__),
                                                symbol=symbol,
                                                timeframe=primary_tf,
                                                recoverable=True,
                                            )
                                else:
                                    # Safety guard: require real MT5 connection
                                    connected = bool(getattr(engine_obj, 'connected', False))
                                    if not connected:
                                        raise RuntimeError('MT5 not connected but live execution requested')
                                    # call engine.execute_trade synchronously
                                    exec_res = engine_obj.execute_trade(symbol, action, vol, sl=sl_val, tp=tp_val)
                                    signal_entry = _safe_float(entry_val)
                                    live_ticket = exec_res.get('order') or exec_res.get('deal')
                                    fill_pos = _extract_fill_position(exec_res, action, requested_volume=vol)
                                    if live_ticket is None and isinstance(fill_pos, dict):
                                        live_ticket = fill_pos.get('ticket')
                                    fill_price = _safe_float(fill_pos.get('price_open')) if isinstance(fill_pos, dict) else None
                                    if fill_price is None:
                                        fill_price = _safe_float(exec_res.get('price'))
                                    if fill_price is None:
                                        fill_price = signal_entry
                                    canonical_entry = fill_price
                                    if signal_entry is not None and canonical_entry is not None and abs(canonical_entry - signal_entry) > max(1e-8, abs(signal_entry) * 1e-7):
                                        _bump_post_fill_stat('post_fill_reanchor_count')
                                        logging.info(
                                            '[POST-FILL] Re-anchoring %s %s to fill price (signal_entry=%.8f fill_price=%.8f)',
                                            symbol,
                                            action,
                                            signal_entry,
                                            canonical_entry,
                                        )
                                    final_sl = _safe_float(fill_pos.get('sl')) if isinstance(fill_pos, dict) else None
                                    if final_sl is None:
                                        final_sl = _safe_float(sl_val)
                                    final_tp = _safe_float(fill_pos.get('tp')) if isinstance(fill_pos, dict) else None
                                    if final_tp is None:
                                        final_tp = _safe_float(tp_val)
                                    desired_sl = None
                                    desired_tp = None
                                    should_modify_for_reanchor = False

                                    if exec_res.get('success') and canonical_entry is not None:
                                        try:
                                            cand_sl, cand_tp = reanchor_levels_to_fill(
                                                action,
                                                signal_entry,
                                                _safe_float(sl_val),
                                                _safe_float(tp_val),
                                                canonical_entry,
                                            )
                                            if cand_sl is not None and cand_tp is not None:
                                                lvl_ok, _, norm_sl_fill, norm_tp_fill = validate_levels(
                                                    symbol=symbol,
                                                    direction=action,
                                                    entry_price=float(canonical_entry),
                                                    sl=float(cand_sl),
                                                    tp=float(cand_tp),
                                                    spread=spread_price,
                                                    spread_points=spread_points,
                                                    tick_size=tick_size,
                                                    min_stop_distance=min_stop_distance,
                                                    freeze_level=freeze_level_price,
                                                    max_spread=max_spread_cfg if (max_spread_cfg > 0 and (max_spread_points is None or max_spread_points <= 0)) else None,
                                                    max_spread_points=max_spread_points,
                                                    min_sl_spread_ratio=min_sl_spread_ratio_cfg if min_sl_spread_ratio_cfg > 0 else None,
                                                )
                                                if lvl_ok:
                                                    desired_sl = float(norm_sl_fill) if norm_sl_fill is not None else float(cand_sl)
                                                    desired_tp = float(norm_tp_fill) if norm_tp_fill is not None else float(cand_tp)
                                                    tol = max(1e-8, abs(float(canonical_entry)) * 1e-7)
                                                    if (
                                                        final_sl is None
                                                        or final_tp is None
                                                        or abs(float(final_sl) - float(desired_sl)) > tol
                                                        or abs(float(final_tp) - float(desired_tp)) > tol
                                                    ):
                                                        should_modify_for_reanchor = True
                                        except Exception:
                                            desired_sl = None
                                            desired_tp = None
                                            should_modify_for_reanchor = False

                                    if exec_res.get('success'):
                                        if should_modify_for_reanchor and live_ticket is not None and hasattr(engine_obj, 'modify_position'):
                                            _bump_post_fill_stat('post_fill_modify_attempts')
                                            modify_ok = False
                                            modify_res = None
                                            try:
                                                modify_res = engine_obj.modify_position(live_ticket, sl=desired_sl, tp=desired_tp)
                                                if isinstance(modify_res, dict):
                                                    modify_ok = bool(modify_res.get('success'))
                                                else:
                                                    modify_ok = bool(modify_res)
                                            except Exception:
                                                modify_ok = False
                                                modify_res = None
                                            if modify_ok:
                                                final_sl = desired_sl
                                                final_tp = desired_tp
                                                _append_post_fill_event(
                                                    engine_obj,
                                                    event_type='POST_FILL_LEVELS_MODIFIED',
                                                    reason_code='POST_FILL_REANCHORED',
                                                    symbol=symbol,
                                                    direction=action,
                                                    ticket=live_ticket,
                                                    signal_entry=signal_entry,
                                                    fill_price=canonical_entry,
                                                    sl=final_sl,
                                                    tp=final_tp,
                                                    corrected_sl=desired_sl,
                                                    corrected_tp=desired_tp,
                                                )
                                                logging.info(
                                                    '[POST-FILL] Re-anchored SL/TP for %s %s ticket=%s sl=%s tp=%s',
                                                    symbol,
                                                    action,
                                                    live_ticket,
                                                    final_sl,
                                                    final_tp,
                                                )
                                            else:
                                                _bump_post_fill_stat('post_fill_modify_failures')
                                                logging.error(
                                                    '[POST-FILL] Re-anchor modify failed for %s %s ticket=%s modify_res=%s',
                                                    symbol,
                                                    action,
                                                    live_ticket,
                                                    modify_res,
                                                )
                                        elif should_modify_for_reanchor:
                                            logging.warning(
                                                '[POST-FILL] Re-anchor requested but modify_position unavailable for %s %s ticket=%s',
                                                symbol,
                                                action,
                                                live_ticket,
                                            )
                                        side_ok = False
                                        side_reason = None
                                        try:
                                            if canonical_entry is not None and final_sl is not None and final_tp is not None:
                                                side_ok, side_reason = validate_levels_relative_to_fill(action, canonical_entry, final_sl, final_tp)
                                            else:
                                                side_ok = False
                                                side_reason = 'NAN_OR_ZERO'
                                        except Exception:
                                            side_ok = False
                                            side_reason = 'POST_FILL_SIDE_CHECK_FAILED'

                                        if not side_ok:
                                            _bump_post_fill_stat('post_fill_invalid_levels_count')
                                            _append_post_fill_event(
                                                engine_obj,
                                                event_type='POST_FILL_LEVELS_INVALID',
                                                reason_code=str(side_reason or 'POST_FILL_LEVELS_INVALID'),
                                                symbol=symbol,
                                                direction=action,
                                                ticket=live_ticket,
                                                signal_entry=signal_entry,
                                                fill_price=canonical_entry,
                                                sl=final_sl,
                                                tp=final_tp,
                                            )
                                            logging.error(
                                                '[POST-FILL] Invalid levels after fill for %s %s ticket=%s signal_entry=%s fill_price=%s sl=%s tp=%s reason=%s',
                                                symbol,
                                                action,
                                                live_ticket,
                                                signal_entry,
                                                canonical_entry,
                                                final_sl,
                                                final_tp,
                                                side_reason,
                                            )

                                            corrected_sl = None
                                            corrected_tp = None
                                            corrected_ok = False
                                            try:
                                                cand_sl, cand_tp = reanchor_levels_to_fill(
                                                    action,
                                                    signal_entry,
                                                    _safe_float(sl_val),
                                                    _safe_float(tp_val),
                                                    canonical_entry,
                                                )
                                                if cand_sl is not None and cand_tp is not None and canonical_entry is not None:
                                                    lvl_ok, lvl_reason, norm_sl_fill, norm_tp_fill = validate_levels(
                                                        symbol=symbol,
                                                        direction=action,
                                                        entry_price=float(canonical_entry),
                                                        sl=float(cand_sl),
                                                        tp=float(cand_tp),
                                                        spread=spread_price,
                                                        spread_points=spread_points,
                                                        tick_size=tick_size,
                                                        min_stop_distance=min_stop_distance,
                                                        freeze_level=freeze_level_price,
                                                        max_spread=max_spread_cfg if (max_spread_cfg > 0 and (max_spread_points is None or max_spread_points <= 0)) else None,
                                                        max_spread_points=max_spread_points,
                                                        min_sl_spread_ratio=min_sl_spread_ratio_cfg if min_sl_spread_ratio_cfg > 0 else None,
                                                    )
                                                    if lvl_ok:
                                                        corrected_sl = float(norm_sl_fill) if norm_sl_fill is not None else float(cand_sl)
                                                        corrected_tp = float(norm_tp_fill) if norm_tp_fill is not None else float(cand_tp)
                                                        corrected_ok = True
                                                    else:
                                                        side_reason = str(lvl_reason)
                                            except Exception:
                                                corrected_ok = False
                                                side_reason = 'POST_FILL_REANCHOR_VALIDATE_FAILED'

                                            if corrected_ok and live_ticket is not None and hasattr(engine_obj, 'modify_position'):
                                                _bump_post_fill_stat('post_fill_modify_attempts')
                                                modify_ok = False
                                                modify_res = None
                                                try:
                                                    modify_res = engine_obj.modify_position(live_ticket, sl=corrected_sl, tp=corrected_tp)
                                                    if isinstance(modify_res, dict):
                                                        modify_ok = bool(modify_res.get('success'))
                                                    else:
                                                        modify_ok = bool(modify_res)
                                                except Exception:
                                                    modify_ok = False
                                                    modify_res = None
                                                if modify_ok:
                                                    final_sl = corrected_sl
                                                    final_tp = corrected_tp
                                                    side_ok = True
                                                    _append_post_fill_event(
                                                        engine_obj,
                                                        event_type='POST_FILL_LEVELS_MODIFIED',
                                                        reason_code='POST_FILL_REANCHORED',
                                                        symbol=symbol,
                                                        direction=action,
                                                        ticket=live_ticket,
                                                        signal_entry=signal_entry,
                                                        fill_price=canonical_entry,
                                                        sl=final_sl,
                                                        tp=final_tp,
                                                        corrected_sl=corrected_sl,
                                                        corrected_tp=corrected_tp,
                                                    )
                                                    logging.warning(
                                                        '[POST-FILL] Corrected SL/TP after fill for %s %s ticket=%s sl=%s tp=%s',
                                                        symbol,
                                                        action,
                                                        live_ticket,
                                                        final_sl,
                                                        final_tp,
                                                    )
                                                else:
                                                    _bump_post_fill_stat('post_fill_modify_failures')
                                                    side_reason = MODIFY_REJECTED_AFTER_FILL
                                                    logging.error(
                                                        '[POST-FILL] Modify rejected after fill for %s %s ticket=%s modify_res=%s',
                                                        symbol,
                                                        action,
                                                        live_ticket,
                                                        modify_res,
                                                    )

                                            if not side_ok:
                                                close_reason = str(side_reason or MODIFY_REJECTED_AFTER_FILL)
                                                closed = _close_position_safe(engine_obj, live_ticket, symbol, action, close_reason)
                                                if closed:
                                                    _bump_post_fill_stat('post_fill_force_close_count')
                                                    _append_post_fill_event(
                                                        engine_obj,
                                                        event_type='POST_FILL_FORCE_CLOSE',
                                                        reason_code=close_reason,
                                                        symbol=symbol,
                                                        direction=action,
                                                        ticket=live_ticket,
                                                        signal_entry=signal_entry,
                                                        fill_price=canonical_entry,
                                                        sl=final_sl,
                                                        tp=final_tp,
                                                    )
                                                    logging.error(
                                                        '[POST-FILL] Force-closed %s %s ticket=%s due to invalid post-fill levels reason=%s',
                                                        symbol,
                                                        action,
                                                        live_ticket,
                                                        close_reason,
                                                    )
                                                    continue
                                                logging.error(
                                                    '[POST-FILL] Could not close invalid post-fill position for %s %s ticket=%s reason=%s; keeping for guardian sync',
                                                    symbol,
                                                    action,
                                                    live_ticket,
                                                    close_reason,
                                                )

                                    # persist live execution to DB and StateManager
                                    try:
                                        if db is not None:
                                            db.add_trade({
                                                'trade_id': live_ticket or f'live-{uuid.uuid4()}',
                                                'pair': symbol,
                                                'entry_price': canonical_entry if canonical_entry is not None else entry_val,
                                                'status': 'open' if exec_res.get('success') else 'failed',
                                                'opened_at': datetime.now(timezone.utc).isoformat(),
                                                'metadata': {
                                                    'exec': exec_res,
                                                    'signal_entry': signal_entry,
                                                    'fill_price_open': canonical_entry,
                                                    'post_fill_sl': final_sl,
                                                    'post_fill_tp': final_tp,
                                                },
                                            })
                                        if state_mgr is not None and exec_res.get('success'):
                                            state_mgr.save_open_trade({
                                                'ticket': live_ticket or None,
                                                'symbol': symbol,
                                                'entry': canonical_entry if canonical_entry is not None else entry_val,
                                                'sl': final_sl if final_sl is not None else sl_val,
                                                'tp': final_tp if final_tp is not None else tp_val,
                                                'volume': vol,
                                                'reason': 'live_exec',
                                                'status': 'open',
                                                'metadata': {
                                                    'exec': exec_res,
                                                    'signal_entry': signal_entry,
                                                    'fill_price_open': canonical_entry,
                                                    'entry_price': canonical_entry if canonical_entry is not None else entry_val,
                                                    'initial_sl': _safe_float(sl_val),
                                                    'type': str(action).upper(),
                                                },
                                                'partial_taken': 0,
                                                'opened_at': datetime.now(timezone.utc).isoformat(),
                                            })
                                    except Exception:
                                        record_exception(
                                            "main.run_cycle",
                                            operation="persist_live_execution",
                                            logger=logging.getLogger(__name__),
                                            symbol=symbol,
                                            timeframe=primary_tf,
                                            recoverable=True,
                                        )

                                    if exec_res.get('success'):
                                        try:
                                            drift_summary = update_execution_drift(
                                                cfg_local if isinstance(cfg_local, dict) else {},
                                                state=_execution_drift_state,
                                                symbol=symbol,
                                                direction=action,
                                                signal_entry=signal_entry,
                                                fill_price=canonical_entry,
                                                sl=final_sl,
                                                tp=final_tp,
                                                point=point,
                                                tick_size=tick_size,
                                            )
                                            if bool(drift_summary.get("enabled", False)):
                                                _execution_drift_stats["samples"] = int(
                                                    _execution_drift_stats.get("samples", 0) or 0
                                                ) + 1
                                                _execution_drift_stats["last_reason"] = str(
                                                    drift_summary.get("reason", "UNKNOWN")
                                                )
                                                _execution_drift_stats["last_slippage_mean_points"] = float(
                                                    drift_summary.get("slippage_mean_points", 0.0) or 0.0
                                                )
                                                _execution_drift_stats["last_wrong_side_rate"] = float(
                                                    drift_summary.get("wrong_side_rate", 0.0) or 0.0
                                                )
                                                _execution_drift_stats["last_reanchor_rate"] = float(
                                                    drift_summary.get("reanchor_rate", 0.0) or 0.0
                                                )
                                                if bool(drift_summary.get("breach", False)):
                                                    _execution_drift_stats["breach_count"] = int(
                                                        _execution_drift_stats.get("breach_count", 0) or 0
                                                    ) + 1
                                                    logging.warning(
                                                        "[EXEC-DRIFT] breach symbol=%s reason=%s mean_slip_pts=%.3f wrong_side_rate=%.3f reanchor_rate=%.3f",
                                                        symbol,
                                                        drift_summary.get("reason"),
                                                        float(drift_summary.get("slippage_mean_points", 0.0) or 0.0),
                                                        float(drift_summary.get("wrong_side_rate", 0.0) or 0.0),
                                                        float(drift_summary.get("reanchor_rate", 0.0) or 0.0),
                                                    )
                                                if bool(drift_summary.get("force_shadow", False)):
                                                    if not bool(_execution_drift_state.get("shadow_forced", False)):
                                                        try:
                                                            write_control_state(
                                                                True,
                                                                updated_by="execution_drift_guard",
                                                                reason=f"execution_drift_breach:{drift_summary.get('reason')}",
                                                                mode="shadow",
                                                            )
                                                            _execution_drift_state["shadow_forced"] = True
                                                            _execution_drift_stats["forced_shadow_count"] = int(
                                                                _execution_drift_stats.get("forced_shadow_count", 0)
                                                                or 0
                                                            ) + 1
                                                            logging.warning(
                                                                "[EXEC-DRIFT] forcing runtime mode to SHADOW due to drift breach"
                                                            )
                                                        except Exception:
                                                            record_exception(
                                                                "main.run_cycle",
                                                                operation="execution_drift_force_shadow_write_control_state",
                                                                logger=logging.getLogger(__name__),
                                                                symbol=symbol,
                                                                timeframe=primary_tf,
                                                                recoverable=True,
                                                            )
                                        except Exception:
                                            record_exception(
                                                "main.run_cycle",
                                                operation="update_execution_drift",
                                                logger=logging.getLogger(__name__),
                                                symbol=symbol,
                                                timeframe=primary_tf,
                                                recoverable=True,
                                            )
                                        try:
                                            if live_ticket is not None:
                                                appended = _append_active_trade_if_absent({
                                                    'symbol': symbol,
                                                    'type': str(action).upper(),
                                                    'entry': float(canonical_entry if canonical_entry is not None else entry_val),
                                                    'entry_price': float(canonical_entry if canonical_entry is not None else entry_val),
                                                    'signal_entry': float(signal_entry) if signal_entry is not None else None,
                                                    'fill_price_open': float(canonical_entry if canonical_entry is not None else entry_val),
                                                    'sl': float(final_sl if final_sl is not None else (sl_val or 0.0)),
                                                    'tp': float(final_tp if final_tp is not None else (tp_val or 0.0)),
                                                    'initial_sl': float(sl_val or 0.0),
                                                    'signal_id': getattr(sig, 'signal_id', None),
                                                    'tg_msg_id': None,
                                                    'position_ticket': live_ticket,
                                                    'volume': float(vol),
                                                    'risk_percent': float(signal_risk_percent),
                                                    'partial_taken': False,
                                                    'timestamp': datetime.now(timezone.utc).isoformat(),
                                                })
                                                if not appended:
                                                    logging.debug('[RACE-GUARD] Prevented duplicate live trade append for %s ticket=%s', symbol, live_ticket)
                                        except Exception:
                                            record_exception(
                                                "main.run_cycle",
                                                operation="append_live_trade",
                                                logger=logging.getLogger(__name__),
                                                symbol=symbol,
                                                timeframe=primary_tf,
                                                recoverable=True,
                                            )
                                    logging.info('[EXEC][LIVE] mode=LIVE symbol=%s lot=%s risk_percent=%s score=%s result=%s', symbol, vol, signal_risk_percent, getattr(sig, 'confidence_score', None), exec_res)
                            except Exception:
                                record_exception(
                                    "main.run_cycle",
                                    operation="execute_order",
                                    logger=logging.getLogger(__name__),
                                    symbol=symbol,
                                    timeframe=primary_tf,
                                    recoverable=True,
                                )
                                continue
                    else:
                        if verbose:
                            logging.debug('[SCAN] %s: No signals', symbol)
                else:
                    logging.warning('[SCAN] %s: No market data', symbol)
            
            except Exception:
                record_exception(
                    "main.run_cycle",
                    operation="analyze_symbol",
                    logger=logging.getLogger(__name__),
                    symbol=symbol,
                    timeframe=scan_tf,
                    recoverable=True,
                )
                continue
        
        try:
            adapt_summary = update_adaptive_strictness(
                cfg_local if isinstance(cfg_local, dict) else {},
                cycle_detected=cycle_detected_signals,
                cycle_accepted=cycle_accepted_signals,
                state=_adaptive_strictness_state,
            )
            _adaptive_strictness_stats["cycles"] = int(_adaptive_strictness_stats.get("cycles", 0) or 0) + 1
            _adaptive_strictness_stats["last_threshold_before"] = adapt_summary.get("threshold_before")
            _adaptive_strictness_stats["last_threshold_after"] = adapt_summary.get("threshold_after")
            _adaptive_strictness_stats["last_accept_rate"] = adapt_summary.get("accept_rate")
            _adaptive_strictness_stats["last_reason"] = adapt_summary.get("reason")
            if bool(adapt_summary.get("changed", False)):
                _adaptive_strictness_stats["changed_count"] = int(
                    _adaptive_strictness_stats.get("changed_count", 0) or 0
                ) + 1
                logging.info(
                    "[ADAPTIVE-STRICTNESS] threshold adjusted %s -> %s (accept_rate=%s reason=%s)",
                    adapt_summary.get("threshold_before"),
                    adapt_summary.get("threshold_after"),
                    adapt_summary.get("accept_rate"),
                    adapt_summary.get("reason"),
                )
            if isinstance(cfg_local, dict):
                try:
                    config_loader.config._data = cfg_local
                except Exception:
                    record_exception(
                        "main.run_cycle",
                        operation="publish_adaptive_threshold_to_config_cache",
                        logger=logging.getLogger(__name__),
                        recoverable=True,
                    )
        except Exception:
            record_exception(
                "main.run_cycle",
                operation="adaptive_strictness_update",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )

        logging.info(
            '[HEARTBEAT] Scan complete: %d signals generated (detected=%d accepted=%d)',
            signals_count,
            int(cycle_detected_signals),
            int(cycle_accepted_signals),
        )
    
    except Exception:
        record_exception(
            "main.run_cycle",
            operation="run_cycle_outer",
            logger=logging.getLogger(__name__),
            recoverable=True,
        )
    
    return signals_count


def manage_active_trades(engine_obj: Any, verbose: bool = False) -> None:
    """Manage active trade positions: check Take Profit, trailing Stop Loss, partial TP."""
    try:
        global _last_management_tf_logged, _last_trade_mgr_log_at, _last_trade_mgr_count
        active_snapshot = _active_trades_snapshot()
        if len(active_snapshot) == 0:
            if verbose:
                logging.debug('[TRADE_MGR] No active trades')
            return

        now_utc = datetime.now(timezone.utc)
        current_count = int(len(active_snapshot))
        should_log_info = False
        if _last_trade_mgr_count is None or _last_trade_mgr_count != current_count:
            should_log_info = True
        elif _last_trade_mgr_log_at is None:
            should_log_info = True
        elif (now_utc - _last_trade_mgr_log_at).total_seconds() >= 60.0:
            should_log_info = True

        if should_log_info:
            logging.info('[TRADE_MGR] Managing %d active trade(s)', current_count)
            _last_trade_mgr_log_at = now_utc
        else:
            logging.debug('[TRADE_MGR] Managing %d active trade(s)', current_count)
        _last_trade_mgr_count = current_count
        from execution_layer.trade_guardian import manage_open_positions
        
        cfg = config_loader.config.load() or {}
        execution_cfg = cfg.get('execution', {})
        dry_mode = bool(execution_cfg.get('dry_run_orders', False))
        try:
            control_state = read_control_state()
        except Exception:
            control_state = {"enabled": True, "mode": "live"}
        control_mode = str(control_state.get("mode", "live") or "live").strip().lower()
        if control_mode not in ("live", "shadow"):
            control_mode = "live"
        if control_mode == "shadow":
            dry_mode = True
        trail_atr_multiplier = float(execution_cfg.get('trail_atr_multiplier', 0.2))
        atr_window = int(execution_cfg.get('atr_window', 14))
        partial_tp_pct = float(execution_cfg.get('partial_tp_pct', 0.5))
        partial_rr = float(execution_cfg.get('partial_rr', 2.0))
        be_enabled = bool(execution_cfg.get('be_enabled', True))
        be_trigger_rr = float(execution_cfg.get('be_trigger_rr', 1.0))
        be_offset_ticks = int(execution_cfg.get('be_offset_ticks', 0))
        trailing_enabled = bool(execution_cfg.get('trailing_enabled', True))
        trailing_start_rr = float(execution_cfg.get('trailing_start_rr', 0.0))
        trailing_step_rr = float(execution_cfg.get('trailing_step_rr', 0.0))
        time_mgmt_cfg = {
            'time_mgmt_enabled': bool(execution_cfg.get('time_mgmt_enabled', False)),
            'time_mgmt_entry_tf_only': bool(execution_cfg.get('time_mgmt_entry_tf_only', True)),
            'time_mgmt_grace_bars': int(execution_cfg.get('time_mgmt_grace_bars', 12)),
            'time_mgmt_protection_bars': int(execution_cfg.get('time_mgmt_protection_bars', 24)),
            'time_mgmt_hard_bars': int(execution_cfg.get('time_mgmt_hard_bars', 48)),
            'time_mgmt_allow_loss_exit': bool(execution_cfg.get('time_mgmt_allow_loss_exit', False)),
            'time_mgmt_max_loss_r_multiple': float(execution_cfg.get('time_mgmt_max_loss_r_multiple', 0.2)),
            'time_mgmt_min_progress_r': float(execution_cfg.get('time_mgmt_min_progress_r', 0.2)),
        }
        tf_cfg = config_loader.resolve_timeframes(cfg)
        entry_tf_cfg = str(tf_cfg.get('entry_tf') or 'M15').upper()
        management_tf = _resolve_management_timeframe(cfg)
        if _last_management_tf_logged != management_tf:
            logging.info('[TRADE_MGR] management timeframe=%s', management_tf)
            _last_management_tf_logged = management_tf

        # In live mode, drop locally persisted trades that are already closed on broker.
        if not dry_mode and engine_obj is not None and hasattr(engine_obj, 'get_open_positions'):
            try:
                broker_positions = engine_obj.get_open_positions()
                open_tickets = {str(p.get('ticket')) for p in broker_positions if p.get('ticket') is not None}
                stale_tickets = [
                    t.get('position_ticket')
                    for t in _active_trades_snapshot()
                    if t.get('position_ticket') is not None and str(t.get('position_ticket')) not in open_tickets
                ]
                removed = _remove_active_trades_by_tickets(stale_tickets, context='manage_active_prune')
                if removed:
                    for t in removed:
                        try:
                            completed_trades.append(dict(t))
                        except Exception:
                            record_exception(
                                "main.manage_active_trades",
                                operation="append_completed_trade",
                                logger=logging.getLogger(__name__),
                                symbol=str(t.get("symbol") or ""),
                                timeframe=management_tf,
                                recoverable=True,
                            )
                        try:
                            if state_mgr is not None:
                                state_mgr.remove_trade(str(t.get('position_ticket')))
                        except Exception:
                            record_exception(
                                "main.manage_active_trades",
                                operation="remove_state_trade",
                                logger=logging.getLogger(__name__),
                                symbol=str(t.get("symbol") or ""),
                                timeframe=management_tf,
                                recoverable=True,
                                extra={"ticket": t.get("position_ticket")},
                            )
                    logging.info('[TRADE_MGR] Removed %d stale local trade(s) already closed on broker', len(removed))
            except Exception:
                record_exception(
                    "main.manage_active_trades",
                    operation="sync_with_broker_open_positions",
                    logger=logging.getLogger(__name__),
                    timeframe=management_tf,
                    recoverable=True,
                )
        
        if engine_obj and hasattr(engine_obj, 'fetch_symbol_data'):
            by_symbol = {}
            for t in _active_trades_snapshot():
                sym = t.get('symbol')
                if sym:
                    by_symbol.setdefault(sym, []).append(t)

            for symbol, symbol_trades in by_symbol.items():
                try:
                    df = engine_obj.fetch_symbol_data(
                        symbol,
                        management_tf,
                        closed_only=True,
                        incremental=bool(execution_cfg.get("incremental_data_enabled", False)),
                    )
                except TypeError:
                    df = engine_obj.fetch_symbol_data(symbol, management_tf)
                if df is None or len(df) == 0:
                    continue
                tick_size = None
                try:
                    if hasattr(engine_obj, 'get_symbol_info'):
                        sinfo = engine_obj.get_symbol_info(symbol)
                        if isinstance(sinfo, dict):
                            tick_size = (
                                sinfo.get('trade_tick_size')
                                or sinfo.get('tick_size')
                                or sinfo.get('point')
                            )
                        else:
                            tick_size = (
                                getattr(sinfo, 'trade_tick_size', None)
                                or getattr(sinfo, 'tick_size', None)
                                or getattr(sinfo, 'point', None)
                            )
                except Exception:
                    record_exception(
                        "main.manage_active_trades",
                        operation="get_symbol_info_for_tick_size",
                        logger=logging.getLogger(__name__),
                        symbol=symbol,
                        timeframe=management_tf,
                        recoverable=True,
                    )
                    tick_size = None

                updated_symbol_trades = manage_open_positions(
                    symbol_trades, df,
                    trail_atr_multiplier=trail_atr_multiplier,
                    atr_window=atr_window,
                    engine=engine_obj,
                    partial_tp_pct=partial_tp_pct,
                    partial_rr=partial_rr,
                    be_enabled=be_enabled,
                    be_trigger_rr=be_trigger_rr,
                    be_offset_ticks=be_offset_ticks,
                    trailing_enabled=trailing_enabled,
                    trailing_start_rr=trailing_start_rr,
                    trailing_step_rr=trailing_step_rr,
                    tick_size=tick_size,
                    time_mgmt_cfg=time_mgmt_cfg,
                    management_timeframe=management_tf,
                    entry_timeframe=entry_tf_cfg,
                )

                for old_trade, new_trade in zip(symbol_trades, updated_symbol_trades):
                    # Propagate SL/TP changes to broker before updating local state.
                    try:
                        old_sl = old_trade.get('sl')
                        old_tp = old_trade.get('tp')
                        new_sl = new_trade.get('sl')
                        new_tp = new_trade.get('tp')
                        changed = (old_sl != new_sl) or (old_tp != new_tp)
                        ticket = new_trade.get('position_ticket') or old_trade.get('position_ticket')
                        if changed and ticket is not None and hasattr(engine_obj, 'modify_position'):
                            try:
                                engine_obj.modify_position(ticket, sl=new_sl, tp=new_tp)
                            except Exception:
                                record_exception(
                                    "main.manage_active_trades",
                                    operation="sync_sltp_to_broker",
                                    logger=logging.getLogger(__name__),
                                    symbol=symbol,
                                    timeframe=management_tf,
                                    recoverable=True,
                                    extra={"ticket": ticket},
                                )
                    except Exception:
                        record_exception(
                            "main.manage_active_trades",
                            operation="prepare_sltp_sync",
                            logger=logging.getLogger(__name__),
                            symbol=symbol,
                            timeframe=management_tf,
                            recoverable=True,
                        )
                    ticket = new_trade.get('position_ticket') or old_trade.get('position_ticket')
                    if not _update_active_trade_by_ticket(ticket, new_trade):
                        logging.debug('[RACE-GUARD] Skipped active trade update; ticket not found (%s)', ticket)

            if verbose:
                logging.info('[TRADE_MGR] Updated trades')
    
    except Exception:
        record_exception(
            "main.manage_active_trades",
            operation="manage_active_outer",
            logger=logging.getLogger(__name__),
            recoverable=True,
        )


def main() -> None:
    """Lightweight entry point: parse args, setup subsystems, restore state, run orchestrator."""
    global engine, db, state_mgr, active_trades, shutdown_flag, once_mode
    
    # Parse command-line arguments
    parser = argparse.ArgumentParser(description='TomcatBot v1.0 Trading Engine')
    parser.add_argument('--once', action='store_true', help='Run one scan cycle then exit')
    parser.add_argument('--interval', type=int, default=60, help='Seconds between scan cycles')
    parser.add_argument('--verbose', action='store_true', help='Verbose console output')
    parser.add_argument('--dry-run', action='store_true', help='Skip Telegram notifications')
    parser.add_argument('--dry-run-orders', dest='dry_run_orders', action='store_const', const=True, default=None, help='Force dry-run order execution (overrides config)')
    parser.add_argument('--no-dry-run-orders', dest='dry_run_orders', action='store_const', const=False, help='Force live order execution (overrides config)')
    parser.add_argument('--skip-mt5', action='store_true', help='Use cached data instead of MT5')
    args = parser.parse_args()
    once_mode = bool(args.once)
    
    try:
        # Best-effort stale pidfile cleanup only (never kill external processes here).
        try:
            stale_pidfile = os.path.join(BASE_DIR, 'bot.pid')
            if os.path.exists(stale_pidfile):
                try:
                    with open(stale_pidfile, 'r', encoding='utf-8') as f:
                        raw_pid = f.read().strip()
                    old_pid = int(raw_pid)
                except Exception:
                    record_exception(
                        "main.main",
                        operation="read_stale_pidfile",
                        logger=logging.getLogger(__name__),
                        recoverable=True,
                        extra={"pidfile": stale_pidfile},
                    )
                    old_pid = None

                if old_pid is None or old_pid == os.getpid():
                    try:
                        os.remove(stale_pidfile)
                    except Exception:
                        record_exception(
                            "main.main",
                            operation="remove_stale_pidfile",
                            logger=logging.getLogger(__name__),
                            recoverable=True,
                            extra={"pidfile": stale_pidfile},
                        )
                else:
                    try:
                        os.kill(old_pid, 0)
                    except Exception:
                        try:
                            os.remove(stale_pidfile)
                        except Exception:
                            record_exception(
                                "main.main",
                                operation="remove_dead_process_pidfile",
                                logger=logging.getLogger(__name__),
                                recoverable=True,
                                extra={"pidfile": stale_pidfile, "old_pid": old_pid},
                            )
        except Exception:
            record_exception(
                "main.main",
                operation="stale_pidfile_cleanup",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )

        # Setup logging via startup_manager
        from core.startup_manager import (
            setup_logging, init_state_manager, restore_active_trades,
            setup_shutdown_handlers, setup_pidfile, startup_notify
        )
        import threading
        
        log_path = setup_logging(BASE_DIR, trim_log_fn=trim_log)
        print('[BOOT] Logging initialized')
        
        # Initialize engine with 30s timeout for MT5
        print('[BOOT] [01/07] Initializing engine...')
        logging.info('[BOOT] Starting engine initialization')
        engine_result: List[Any] = [None]
        def _init_engine_thread():
            try:
                engine_result[0] = init_engine(args.skip_mt5, BASE_DIR)
            except Exception:
                record_exception(
                    "main.main",
                    operation="init_engine_thread",
                    logger=logging.getLogger(__name__),
                    recoverable=True,
                    extra={"skip_mt5": bool(args.skip_mt5)},
                )
                engine_result[0] = NullEngine()
        
        engine_thread = threading.Thread(target=_init_engine_thread, daemon=True)
        engine_thread.start()
        timeout = 5 if args.skip_mt5 else 30
        engine_thread.join(timeout=timeout)
        if engine_thread.is_alive():
            logging.warning('[BOOT] Engine init timed out after %ds, using NullEngine', timeout)
            engine = NullEngine()
        else:
            engine = engine_result[0] or NullEngine()
        print('[BOOT] [02/07] Engine ready')
        
        # Notifier removed; using logging instead
        print('[BOOT] [02/07] Notifier disabled; using logs')
        
        # Initialize database (10s timeout)
        print('[BOOT] [03/07] Initializing database...')
        logging.info('[BOOT] Starting database initialization')
        db_result: List[Any] = [None]
        def _init_db():
            try:
                db_result[0] = DatabaseManager(os.path.join(BASE_DIR, 'bot_data.db'))
            except Exception:
                record_exception(
                    "main.main",
                    operation="init_db_thread",
                    logger=logging.getLogger(__name__),
                    recoverable=True,
                )
                db_result[0] = NullDatabase()
        
        db_thread = threading.Thread(target=_init_db, daemon=True)
        db_thread.start()
        db_thread.join(timeout=10)
        db = db_result[0] or NullDatabase()
        print('[BOOT] [04/07] Database ready')
        
        # Initialize state manager and restore persisted trades
        print('[BOOT] [04/07] Initializing state manager...')
        logging.info('[BOOT] Initializing state manager')
        state_mgr = init_state_manager(BASE_DIR, config_loader)
        restored = restore_active_trades(state_mgr)
        if restored:
            with _active_trades_guard('restore_active_trades'):
                active_trades.extend(restored)
        load_bot_state()  # Restore last_daily_report_date
        logging.info('[BOOT] Restored %d active trades', len(restored) if restored else 0)
        print('[BOOT] [05/07] State manager ready')
        
        # Setup graceful shutdown (registers atexit + signal handlers)
        print('[BOOT] [05/07] Setting up shutdown handlers...')
        logging.info('[BOOT] Registering signal handlers and atexit')
        pidfile = setup_shutdown_handlers(
            BASE_DIR,
            engine,
            db,
            state_mgr,
            active_trades,
            active_trades_lock=_active_trades_lock,
            shutdown_event=_stop_event,
        )
        print('[BOOT] [06/07] Shutdown handlers registered')
        
        # Check single-instance lock
        if not setup_pidfile(pidfile, args.interval):
            return
        
        # Notify system online (skip if dry-run)
        print('[BOOT] [06/07] Sending startup notification...')
        logging.info('[BOOT] Sending system online notification (log only)')
        startup_notify(args.dry_run)
        
        # Ensure config is re-read (support runtime toggles)
        print('[BOOT] [07/07] Loading configuration...')
        logging.info('[BOOT] Loading config and symbols')
        try:
            config_loader.config._loaded = False
        except Exception:
            record_exception(
                "main.main",
                operation="reset_config_loader_cache",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        # Load symbols from config
        cfg = config_loader.config.load() or {}
        # CLI override of execution.dry_run_orders must take precedence
        try:
            if args.dry_run_orders is not None:
                if not isinstance(cfg, dict):
                    cfg = {}
                exec_block = cfg.get('execution', {}) or {}
                exec_block['dry_run_orders'] = bool(args.dry_run_orders)
                cfg['execution'] = exec_block
                # push override into singleton cache
                try:
                    config_loader.config._data = cfg
                except Exception:
                    record_exception(
                        "main.main",
                        operation="apply_cli_dry_run_override_to_cache",
                        logger=logging.getLogger(__name__),
                        recoverable=True,
                    )
        except Exception:
            record_exception(
                "main.main",
                operation="apply_cli_dry_run_override",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        try:
            pg_summary = evaluate_live_promotion_guard(cfg if isinstance(cfg, dict) else {})
            if bool(pg_summary.get("enabled", False)) and not bool(pg_summary.get("allow_live", True)):
                fail_mode = str(pg_summary.get("fail_mode", "FORCE_SHADOW")).upper()
                reason = f"promotion_gate:{pg_summary.get('reason')} decision={pg_summary.get('decision')} source={pg_summary.get('source')}"
                if fail_mode == "DISABLE_BOT":
                    write_control_state(
                        False,
                        updated_by="promotion_gate_guard",
                        reason=reason,
                        mode="shadow",
                    )
                    logging.error("[PROMOTION-GATE] live blocked -> bot disabled (%s)", reason)
                else:
                    write_control_state(
                        True,
                        updated_by="promotion_gate_guard",
                        reason=reason,
                        mode="shadow",
                    )
                    logging.warning("[PROMOTION-GATE] live blocked -> forcing SHADOW mode (%s)", reason)
            elif bool(pg_summary.get("enabled", False)):
                logging.info(
                    "[PROMOTION-GATE] allow_live=%s decision=%s source=%s",
                    bool(pg_summary.get("allow_live", True)),
                    pg_summary.get("decision"),
                    pg_summary.get("source"),
                )
        except Exception:
            record_exception(
                "main.main",
                operation="evaluate_live_promotion_guard",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        symbols: List[str] = cfg.get('symbols', [])
        try:
            tf_cfg = config_loader.resolve_timeframes(cfg)
            blueprint_enabled = bool(is_primary_strategy_enabled(cfg if isinstance(cfg, dict) else {}))
            logging.info('[INIT] Strategy=BLUEPRINT_ONLY enabled=%s mtf_enabled=%s', blueprint_enabled, bool(tf_cfg.get('mtf_enabled', False)))
            try:
                contract = config_loader.resolve_config_contracts(cfg if isinstance(cfg, dict) else {})
                for line in config_loader.render_config_contract_summary(contract):
                    logging.info(line)
            except Exception:
                record_exception(
                    "main.main",
                    operation="render_config_contract_summary",
                    logger=logging.getLogger(__name__),
                    recoverable=True,
                )
        except Exception:
            logging.exception('[INIT] Failed to resolve strategy summary')
        logging.info('[INIT] Loaded %d symbols from config', len(symbols))
        print(f'[BOOT] [07/07] Ready! Loaded {len(symbols)} symbols')
        logging.info('[BOOT] ========== STARTUP COMPLETE ==========')
        logging.info('[INIT] Loaded %d symbols from config: %s', len(symbols), symbols[:5] if len(symbols) > 5 else symbols)
        try:
            execution_cfg = cfg.get("execution", {}) if isinstance(cfg, dict) else {}
            tick_feed_enabled = bool(execution_cfg.get("tick_feed_enabled", False))
            tick_poll_interval = float(execution_cfg.get("tick_poll_interval_sec", 0.5))
            if tick_feed_enabled and hasattr(engine, "start_tick_feed"):
                started = bool(engine.start_tick_feed(symbols=symbols, interval_sec=tick_poll_interval))
                logging.info(
                    "[INIT] Tick feed enabled=%s started=%s interval=%.3fs symbols=%d",
                    tick_feed_enabled,
                    started,
                    tick_poll_interval,
                    len(symbols),
                )
        except Exception:
            record_exception(
                "main.main",
                operation="start_tick_feed",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        
        # Run core loop(s)
        if args.once:
            # Single cycle: run_cycle then exit
            try:
                run_cycle(engine, symbols, verbose=args.verbose)
            except Exception:
                record_exception(
                    "main.main",
                    operation="once_run_cycle",
                    logger=logging.getLogger(__name__),
                    recoverable=True,
                )
            finally:
                shutdown_flag = True
                _stop_event.set()
                _request_async_shutdown(timeout=2.0)
                _cleanup_process_resources(pidfile=pidfile)
            return
        else:
            # Continuous mode: delegate to orchestrator
            run_orchestrator(
                run_cycle, manage_active_trades, tg_manage,
                engine, symbols, args,
                active_trades, config_loader.config, log_path, trim_log,
                stop_event=_stop_event,
            )
            shutdown_flag = True
            _stop_event.set()
            _request_async_shutdown(timeout=2.0)
            _cleanup_process_resources(pidfile=pidfile)
            return
    
    except KeyboardInterrupt:
        print('\n[STOP] Shutting down gracefully...')
        try:
            logging.info('KeyboardInterrupt: sending offline log and shutting down')
        except Exception:
            record_exception(
                "main.main",
                operation="keyboard_interrupt_log",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )
        shutdown_flag = True
        _stop_event.set()
        _request_async_shutdown(timeout=2.0)
        _cleanup_process_resources()
        return
    except Exception:
        record_exception(
            "main.main",
            operation="main_outer_unhandled",
            logger=logging.getLogger(__name__),
            recoverable=False,
        )
        shutdown_flag = True
        _stop_event.set()
        _request_async_shutdown(timeout=2.0)
        _cleanup_process_resources()
        raise


if __name__ == '__main__':
    try:
        main()
    except Exception:
        record_exception(
            "main.__main__",
            operation="fatal_error",
            logger=logging.getLogger(__name__),
            recoverable=False,
        )
        raise
