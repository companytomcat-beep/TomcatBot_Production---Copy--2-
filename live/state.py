"""Live runtime shared state and helpers."""
import os
import logging
import threading
from contextlib import contextmanager
from typing import Optional, Any, List, Dict, Tuple
from datetime import datetime, timezone

from core.database_manager import DatabaseManager
from utils import NullEngine, NullDatabase
from core import config_loader
from core.portfolio_risk import bump_portfolio_risk_reject_stats
from core.exception_hygiene import record_exception, snapshot_exception_counters

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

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
_news_filter_stats: Dict[str, int] = {
    'news_filter_blocks_count': 0,
    'news_filter_unavailable_count': 0,
    'news_filter_disabled_count': 0,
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
        return str(tf_cfg.get("entry_tf") or "M15").upper()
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

