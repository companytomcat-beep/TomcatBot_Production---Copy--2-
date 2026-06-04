"""Extract main.py into live/ package (run after main.py edits)."""

from __future__ import annotations

import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(BASE, "main.py")


def patch_state_refs(text: str) -> str:
    repl = {
        "global _last_daily_report_date": "global S._last_daily_report_date",
        "global _last_control_enabled": "global S._last_control_enabled",
        "global _last_control_mode": "global S._last_control_mode",
        "global _last_control_log_at": "global S._last_control_log_at",
    }
    for old, new in repl.items():
        text = text.replace(old, new)
    names = [
        "active_trades",
        "engine",
        "db",
        "state_mgr",
        "_signal_dedup_state_by_symbol",
        "_last_scanned_bar_marker_by_symbol_tf",
        "_reject_report_state",
        "_reject_report_stats",
        "_risk_brake_state",
        "_risk_brake_stats",
        "_portfolio_risk_stats",
        "_regime_gate_stats",
        "_rr_quality_stats",
        "_post_fill_stats",
        "_news_filter_stats",
        "_execution_drift_state",
        "_execution_drift_stats",
        "_last_control_enabled",
        "_last_control_mode",
        "_last_control_log_at",
        "_active_trades_lock",
        "_active_trades_stats",
        "_last_daily_report_date",
        "_last_management_tf_logged",
        "_last_trade_mgr_log_at",
        "_last_trade_mgr_count",
        "_stop_event",
        "shutdown_flag",
        "once_mode",
        "_ctrlc_count",
        "completed_trades",
    ]
    for name in names:
        text = re.sub(rf"\\b{name}\\b", f"S.{name}", text)
    text = text.replace("S.S.", "S.")
    text = text.replace('"main.', '"live.state.')
    text = text.replace("main.run_cycle", "live.scan_pipeline.run_scan_cycle")
    return text


def main() -> None:
    with open(MAIN, "r", encoding="utf-8") as fh:
        lines = fh.readlines()

    os.makedirs(os.path.join(BASE, "live"), exist_ok=True)

    state_header = '''"""Live runtime shared state and helpers."""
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

'''

    trade_header = '''"""Active trade management loop."""
import logging
from typing import Any

from core.exception_hygiene import record_exception
from live import state as S

'''

    scan_header = '''"""Live scan cycle."""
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

    state_body = patch_state_refs("".join(lines[77:704]))
    scan_body = patch_state_refs("".join(lines[704:2046])).replace("def run_cycle", "def run_scan_cycle")
    trade_body = patch_state_refs("".join(lines[2046:2274]))

    with open(os.path.join(BASE, "live", "__init__.py"), "w", encoding="utf-8") as fh:
        fh.write(
            "from live.scan_pipeline import run_scan_cycle\n"
            "from live.trade_lifecycle import manage_active_trades\n"
        )
    with open(os.path.join(BASE, "live", "state.py"), "w", encoding="utf-8") as fh:
        fh.write(state_header + state_body)
    with open(os.path.join(BASE, "live", "scan_pipeline.py"), "w", encoding="utf-8") as fh:
        fh.write(scan_header + scan_body)
    with open(os.path.join(BASE, "live", "trade_lifecycle.py"), "w", encoding="utf-8") as fh:
        fh.write(trade_header + trade_body)

    boot_lines = lines[0:77] + [
        "from live.scan_pipeline import run_scan_cycle as run_cycle\n",
        "from live.trade_lifecycle import manage_active_trades\n",
        "from live import state as live_state\n",
        "\n",
    ] + lines[2274:]
    boot_text = "".join(boot_lines)
    boot_text = boot_text.replace("BASE_DIR = os.path.dirname(os.path.abspath(__file__))", "BASE_DIR = live_state.BASE_DIR")
    # sync module-level names used in main()
    boot_text = boot_text.replace("engine: Optional[Any] = None", "engine = live_state.engine")
    # Too invasive - instead write main_new manually

    with open(os.path.join(BASE, "main.py"), "w", encoding="utf-8") as fh:
        fh.write(_build_main_bootstrap(lines))

    print("split complete")


def _build_main_bootstrap(orig_lines: list[str]) -> str:
    """Keep argparse + main() only; delegate runtime to live/."""
    head = ''.join(orig_lines[0:9])
    tail = ''.join(orig_lines[2274:])
    bridge = '''
from live import state as live_state
from live.scan_pipeline import run_scan_cycle as run_cycle
from live.trade_lifecycle import manage_active_trades
from live.state import (
    BASE_DIR,
    trim_log,
    load_bot_state,
    save_bot_state,
    _active_trades_guard,
    _cleanup_process_resources,
    _request_async_shutdown,
)

# Re-export live_state globals for startup_manager / tests
engine = live_state.engine
db = live_state.db
state_mgr = live_state.state_mgr
active_trades = live_state.active_trades
_stop_event = live_state._stop_event
shutdown_flag = live_state.shutdown_flag

'''
    return head + bridge + tail


if __name__ == "__main__":
    main()
