"""Regenerate live/scan_pipeline.py from git main run_cycle only."""

import re
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
lines = subprocess.check_output(["git", "show", "HEAD:main.py"], cwd=BASE, text=True, encoding="utf-8").splitlines(
    keepends=True
)

header = '''"""Live scan cycle."""
import logging
from typing import Any, List, Dict, Tuple, Optional
from datetime import datetime, timezone

from core import config_loader
from core.mtf_utils import (
    compute_unified_timeframe_requirements,
    load_symbol_mtf_data,
    prefetch_all_symbols,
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
from core.portfolio_risk import evaluate_portfolio_risk
from core.regime_gate import evaluate_regime_gate
from core.risk_brake import evaluate_risk_brake
from core.execution_drift import update_execution_drift
from core.reject_report import update_reject_report
from core.live_promotion_guard import evaluate_live_promotion_guard
from core.colored_logger import emit_signal_event, install_signal_console_coloring, level_from_name
from core.exception_hygiene import record_exception
from core.runtime_control import read_control_state
from core.strategy_blueprint.runtime_bridge import (
    generate_runtime_signals,
    signal_effective_risk_percent,
    snapshot_blueprint_diagnostics,
)
from core.news_filter import evaluate_news_filter
from core.session_gate import evaluate_session_gate
from execution_layer.dry_order_executor import execute_dry_order
from data_layers.market_fetcher import ensure_volume, is_data_fresh
from core.volatility_analyzer import analyze_volatility
from live import state as S
from live.state import (
    BASE_DIR,
    _active_trades_guard,
    _active_trades_snapshot,
    _append_active_trade_if_absent,
    _bump_portfolio_risk_reject,
    _bump_post_fill_stat,
    _bump_regime_gate_reject,
    _bump_rr_quality_reject,
    _close_position_safe,
    _extract_fill_position,
    _has_active_trade_side,
    _remove_active_trades_by_tickets,
    _resolve_max_open_trades,
    _resolve_risk_percent,
    _resolve_scan_timeframe,
    _safe_float,
    _timeframe_minutes,
    _update_active_trade_by_ticket,
)

'''

body = "".join(lines[696:1993])
body = body.replace("def run_cycle", "def run_scan_cycle")

names = [
    "active_trades", "engine", "db", "state_mgr", "_signal_dedup_state_by_symbol",
    "_last_scanned_bar_marker_by_symbol_tf", "_reject_report_state", "_reject_report_stats",
    "_risk_brake_state", "_risk_brake_stats", "_portfolio_risk_stats", "_regime_gate_stats",
    "_rr_quality_stats", "_post_fill_stats", "_news_filter_stats", "_execution_drift_state",
    "_execution_drift_stats", "_last_control_enabled", "_last_control_mode", "_last_control_log_at",
    "_active_trades_lock", "_active_trades_stats",
]
for name in names:
    body = re.sub(rf"\\b{name}\\b", f"S.{name}", body)
body = body.replace("S.S.", "S.")
body = body.replace('"main.', '"live.scan_pipeline.')

Path(BASE / "live" / "scan_pipeline.py").write_text(header + body, encoding="utf-8")
print("wrote scan_pipeline", len((header + body).splitlines()), "lines")
