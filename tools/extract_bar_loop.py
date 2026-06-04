"""Extract bar simulation loop from run_backtest.py into backtest/engine/bar_loop.py."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "backtest" / "run_backtest.py"
lines = RUN.read_text(encoding="utf-8").splitlines(keepends=True)

LOOP_START, LOOP_END = 1692, 3020
loop_body = "".join(lines[LOOP_START - 1 : LOOP_END])


def dedent_block(text: str, remove: int = 4) -> str:
    out = []
    for line in text.splitlines(keepends=True):
        if line.strip() and line.startswith("        "):
            out.append(line[remove:])
        else:
            out.append(line)
    return "".join(out)


def build_runtime_config_file(src_lines: list[str]) -> str:
    body = "".join(src_lines)
    body = body.replace("        def _runtime_cfg_for_symbol(symbol: str) -> Dict[str, Any]:\n", "")
    body_lines = []
    for line in body.splitlines(keepends=True):
        if line.startswith("            "):
            body_lines.append(line[4:])
        else:
            body_lines.append(line)
    body = "".join(body_lines)
    body = body.replace("_resolve_risk_percent(", "resolve_risk_percent(")
    header = '''"""Per-symbol runtime config cache for backtest bar loop."""
from __future__ import annotations

from typing import Any, Dict

from backtest.engine.backtest_helpers import resolve_risk_percent
from backtest.engine.sim_env import BacktestSimEnv


def build_runtime_cfg_for_symbol(env: BacktestSimEnv, symbol: str) -> Dict[str, Any]:
'''
    replacements = {
        "symbol_runtime_cfg_cache": "env.symbol_runtime_cfg_cache",
        "symbol_cfg_map": "env.symbol_cfg_map",
        "dedup_enabled": "env.dedup_enabled",
        "dedup_cooldown_bars": "env.dedup_cooldown_bars",
        "dedup_bucket_atr_mult": "env.dedup_bucket_atr_mult",
        "setup_invalidation_enabled": "env.setup_invalidation_enabled",
        "setup_invalidation_move_atr_mult": "env.setup_invalidation_move_atr_mult",
        "setup_invalidation_apply_on_scheduled_market_orders": "env.setup_invalidation_apply_on_scheduled_market_orders",
        "rr_quality_guard_enabled": "env.rr_quality_guard_enabled",
        "min_rr_quality_floor": "env.min_rr_quality_floor",
        "max_lot_cap_cfg": "env.max_lot_cap_cfg",
        "min_volume_policy_cfg": "env.min_volume_policy_cfg",
        "max_risk_mult_rounding_cfg": "env.max_risk_mult_rounding_cfg",
        "max_spread_cfg": "env.max_spread_cfg",
        "min_sl_spread_ratio_cfg": "env.min_sl_spread_ratio_cfg",
        "auto_adjust_sl_for_spread_cfg": "env.auto_adjust_sl_for_spread_cfg",
        "atr_window": "env.atr_window",
        "trail_atr_multiplier": "env.trail_atr_multiplier",
        "partial_tp_pct": "env.partial_tp_pct",
        "partial_rr": "env.partial_rr",
        "be_enabled": "env.be_enabled",
        "be_trigger_rr": "env.be_trigger_rr",
        "be_offset_ticks": "env.be_offset_ticks",
        "trailing_enabled": "env.trailing_enabled",
        "trailing_start_rr": "env.trailing_start_rr",
        "trailing_step_rr": "env.trailing_step_rr",
        "time_mgmt_cfg": "env.time_mgmt_cfg",
        "verbose_management_logs": "env.verbose_management_logs",
    }
    for old, new in replacements.items():
        body = re.sub(rf"(?<!env\.)(?<!\w){re.escape(old)}(?!\w)", new, body)
    body = body.replace(
        "symbol_cfg_map.get(sym_key, cfg if isinstance(cfg, dict) else {})",
        "env.symbol_cfg_map.get(sym_key, env.cfg if isinstance(env.cfg, dict) else {})",
    )
    return header + body


ENV_NAMES = [
    "broker",
    "symbol_frames",
    "timeline",
    "time_index",
    "pending_orders",
    "signal_dedup_state_by_symbol",
    "last_close_by_symbol",
    "last_bar_index_by_symbol",
    "equity_rows",
    "trade_execution_audit_rows",
    "strategy_stage_trace_rows",
    "blueprint_candle_audit_rows",
    "runtime_stats",
    "processed_symbol_bars",
    "total_symbol_bars",
    "report_progress",
    "cfg",
    "symbol_cfg_map",
    "symbol_runtime_cfg_cache",
    "max_open_trades",
    "signal_log_enabled",
    "signal_log_level",
    "stage_trace_enabled",
    "runtime_profile_enabled",
    "candle_audit_enabled",
]

loop_inner = dedent_block(loop_body, remove=4)
loop_inner = loop_inner.replace("_runtime_cfg_for_symbol", "build_runtime_cfg_for_symbol")
loop_inner = loop_inner.replace(
    "build_runtime_cfg_for_symbol(symbol)",
    "build_runtime_cfg_for_symbol(env, symbol)",
)
loop_inner = loop_inner.replace("_to_iso(", "to_iso(")
loop_inner = loop_inner.replace("_resolve_pip_size(", "resolve_pip_size(")
loop_inner = loop_inner.replace("_compute_actual_risk_amount(", "compute_actual_risk_amount(")

for name in sorted(ENV_NAMES, key=len, reverse=True):
    loop_inner = re.sub(
        rf"(?<!env\.)(?<!\w){re.escape(name)}(?!\w)",
        f"env.{name}",
        loop_inner,
    )

bar_loop_header = '''"""Bar-by-bar backtest simulation loop."""
from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from backtest.engine.backtest_helpers import (
    compute_actual_risk_amount,
    resolve_pip_size,
    to_iso,
)
from backtest.engine.broker import (
    PendingOrder,
    _build_guardian_position_from_open_position,
    _make_setup_family_key,
    _pending_order_matches_setup_family,
    _position_matches_setup_family,
    _resolve_signal_setup_family_key,
)
from backtest.engine.metrics import _bundle_runtime_atr, _bundle_runtime_regime
from backtest.engine.runtime_config import build_runtime_cfg_for_symbol
from backtest.engine.sim_env import BacktestSimEnv
from backtest.engine.timeline import bars_at_time
from core.colored_logger import emit_signal_event
from core.exception_hygiene import record_exception
from core.order_validation import (
    MODIFY_REJECTED_AFTER_FILL,
    SPREAD_FLOOR_ADJUSTED,
    reanchor_levels_to_fill,
    resolve_max_spread_points,
    spread_price_to_points,
    validate_levels,
    validate_levels_relative_to_fill,
    validate_rr_floor,
    widen_levels_for_spread_floor,
)
from core.portfolio_risk import (
    PORTFOLIO_RISK_OK,
    bump_portfolio_risk_reject_stats,
    evaluate_portfolio_risk,
)
from core.position_sizing import (
    MIN_VOLUME_EXCEEDS_RISK_CAP,
    ROUNDED_TO_MIN_VOLUME,
    VOLUME_BELOW_MIN,
    compute_volume,
)
from core.regime_gate import bump_regime_gate_reject_stats, evaluate_regime_gate
from core.signal_dedup import (
    apply_signal_dedup,
    atr_from_frame,
    get_setup_invalidation_reason,
    make_signal_key,
    serialize_signal_key,
)
from core.strategy_blueprint.runtime_bridge import (
    generate_runtime_signals,
    signal_effective_risk_percent,
    slice_frames_to_time,
    snapshot_blueprint_diagnostics,
)
from core.strategy_blueprint.telemetry import build_candle_audit_row, build_stage_trace_rows
from core.volatility_analyzer import analyze_volatility
from execution_layer.trade_guardian import manage_open_positions

'''

bar_loop_py = (
    bar_loop_header
    + "\ndef run_bar_simulation(env: BacktestSimEnv) -> None:\n"
    + "    def _runtime_cfg_for_symbol(symbol: str) -> Dict[str, Any]:\n"
    + "        return build_runtime_cfg_for_symbol(env, symbol)\n\n"
    + loop_inner
)

(ROOT / "backtest" / "engine" / "runtime_config.py").write_text(
    build_runtime_config_file(lines[1559:1690]),
    encoding="utf-8",
)
(ROOT / "backtest" / "engine" / "bar_loop.py").write_text(bar_loop_py, encoding="utf-8")

keep = lines[:1558] + lines[3020:]
text = "".join(keep)

call_block = """        from backtest.engine.sim_env import BacktestSimEnv
        from backtest.engine.bar_loop import run_bar_simulation

        sim_env = BacktestSimEnv(
            broker=broker,
            symbol_frames=symbol_frames,
            timeline=timeline,
            time_index=time_index,
            pending_orders=pending_orders,
            signal_dedup_state_by_symbol=signal_dedup_state_by_symbol,
            last_close_by_symbol=last_close_by_symbol,
            last_bar_index_by_symbol=last_bar_index_by_symbol,
            equity_rows=equity_rows,
            trade_execution_audit_rows=trade_execution_audit_rows,
            strategy_stage_trace_rows=strategy_stage_trace_rows,
            blueprint_candle_audit_rows=blueprint_candle_audit_rows,
            runtime_stats=runtime_stats,
            processed_symbol_bars=processed_symbol_bars,
            total_symbol_bars=total_symbol_bars,
            report_progress=report_progress,
            cfg=cfg,
            symbol_cfg_map=symbol_cfg_map,
            symbol_runtime_cfg_cache=symbol_runtime_cfg_cache,
            max_open_trades=max_open_trades,
            signal_log_enabled=signal_log_enabled,
            signal_log_level=signal_log_level,
            stage_trace_enabled=stage_trace_enabled,
            runtime_profile_enabled=runtime_profile_enabled,
            candle_audit_enabled=candle_audit_enabled,
            dedup_enabled=dedup_enabled,
            dedup_cooldown_bars=dedup_cooldown_bars,
            dedup_bucket_atr_mult=dedup_bucket_atr_mult,
            setup_invalidation_enabled=setup_invalidation_enabled,
            setup_invalidation_move_atr_mult=setup_invalidation_move_atr_mult,
            setup_invalidation_apply_on_scheduled_market_orders=setup_invalidation_apply_on_scheduled_market_orders,
            rr_quality_guard_enabled=rr_quality_guard_enabled,
            min_rr_quality_floor=min_rr_quality_floor,
            max_lot_cap_cfg=max_lot_cap_cfg,
            min_volume_policy_cfg=min_volume_policy_cfg,
            max_risk_mult_rounding_cfg=max_risk_mult_rounding_cfg,
            max_spread_cfg=max_spread_cfg,
            min_sl_spread_ratio_cfg=min_sl_spread_ratio_cfg,
            auto_adjust_sl_for_spread_cfg=auto_adjust_sl_for_spread_cfg,
            atr_window=atr_window,
            trail_atr_multiplier=trail_atr_multiplier,
            partial_tp_pct=partial_tp_pct,
            partial_rr=partial_rr,
            be_enabled=be_enabled,
            be_trigger_rr=be_trigger_rr,
            be_offset_ticks=be_offset_ticks,
            trailing_enabled=trailing_enabled,
            trailing_start_rr=trailing_start_rr,
            trailing_step_rr=trailing_step_rr,
            time_mgmt_cfg=time_mgmt_cfg,
            verbose_management_logs=verbose_management_logs,
        )
        run_bar_simulation(sim_env)
        processed_symbol_bars = sim_env.processed_symbol_bars

"""

marker = "        symbol_runtime_cfg_cache: Dict[str, Dict[str, Any]] = {}\n\n"
text = text.replace(marker, marker + call_block)
RUN.write_text(text, encoding="utf-8")
print("ok bar_loop", len(bar_loop_py.splitlines()), "run_backtest", len(text.splitlines()))
