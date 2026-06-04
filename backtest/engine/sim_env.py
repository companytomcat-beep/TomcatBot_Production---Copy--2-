"""Mutable simulation state passed into the backtest bar loop."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Tuple

from backtest.engine.broker import BacktestBroker, PendingOrder


@dataclass
class BacktestSimEnv:
    broker: BacktestBroker
    symbol_frames: Dict[str, Dict[str, Any]]
    timeline: List[datetime]
    time_index: Dict[datetime, List[Tuple[str, int]]]
    pending_orders: List[PendingOrder]
    signal_dedup_state_by_symbol: Dict[str, Dict[Tuple[str, str, str, str, int], int]]
    last_close_by_symbol: Dict[str, float]
    last_bar_index_by_symbol: Dict[str, int]
    equity_rows: List[Dict[str, Any]]
    trade_execution_audit_rows: List[Dict[str, Any]]
    strategy_stage_trace_rows: List[Dict[str, Any]]
    blueprint_candle_audit_rows: List[Dict[str, Any]]
    runtime_stats: Dict[str, Any]
    processed_symbol_bars: int
    total_symbol_bars: int
    report_progress: Callable[..., None]
    cfg: Dict[str, Any]
    symbol_cfg_map: Dict[str, Any]
    symbol_runtime_cfg_cache: Dict[str, Dict[str, Any]]
    max_open_trades: int
    signal_log_enabled: bool
    signal_log_level: int
    stage_trace_enabled: bool
    runtime_profile_enabled: bool
    candle_audit_enabled: bool
    dedup_enabled: bool
    dedup_cooldown_bars: int
    dedup_bucket_atr_mult: float
    setup_invalidation_enabled: bool
    setup_invalidation_move_atr_mult: float
    setup_invalidation_apply_on_scheduled_market_orders: bool
    rr_quality_guard_enabled: bool
    min_rr_quality_floor: float
    max_lot_cap_cfg: float
    min_volume_policy_cfg: str
    max_risk_mult_rounding_cfg: float
    max_spread_cfg: float
    min_sl_spread_ratio_cfg: float
    auto_adjust_sl_for_spread_cfg: bool
    atr_window: int
    trail_atr_multiplier: float
    partial_tp_pct: float
    partial_rr: float
    be_enabled: bool
    be_trigger_rr: float
    be_offset_ticks: int
    trailing_enabled: bool
    trailing_start_rr: float
    trailing_step_rr: float
    time_mgmt_cfg: Dict[str, Any]
    verbose_management_logs: bool
    sym_info: Dict[str, Dict[str, Any]]
    shared_tf_data: Dict[str, Dict[str, Any]]
    unified_tf_requirements: Dict[str, int]
    primary_timeframe: str
    risk_percent: float
