import os
import threading
from typing import Any, Dict, List, Optional
import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class RiskConfig(BaseModel):
    max_lot_cap: float = 1.0
    min_stop_points: int = 10
    max_spread: Optional[float] = None
    # Stored as percentage, e.g. 1.0 means 1%
    risk_percent: float = 1.0
    # Hard cap on concurrently open trades to bound portfolio risk.
    max_open_trades: int = 5
    # Portfolio-level concurrent-risk controls (opt-in).
    portfolio_risk_enabled: bool = False
    max_total_open_risk_pct: float = 0.0
    max_symbol_open_risk_pct: float = 0.0
    currency_exposure_enabled: bool = True
    max_currency_open_risk_pct: float = 0.0
    currency_exposure_allowlist: List[str] = Field(default_factory=list)
    # Fallback risk % for open positions that do not carry risk metadata.
    portfolio_assume_missing_risk_pct: float = 0.0
    # Correlation cluster guard (opt-in).
    correlation_guard_enabled: bool = False
    correlation_max_open_per_group: int = 0
    correlation_groups: Dict[str, Any] = Field(default_factory=dict)
    # Behavior when computed volume is below broker minimum.
    min_volume_policy: str = "REJECT"  # REJECT | ROUND_UP_WITH_CAP
    # Max allowed actual-risk / target-risk ratio for ROUND_UP_WITH_CAP.
    max_risk_multiplier_when_rounding: float = 1.2
    # Preferred normalized spread limits (points / pips), with optional per-symbol overrides.
    max_spread_points: Optional[float] = None
    max_spread_pips: Optional[float] = None
    max_spread_points_by_symbol: Dict[str, float] = Field(default_factory=dict)
    max_spread_pips_by_symbol: Dict[str, float] = Field(default_factory=dict)
    # Optional spread-to-SL protection: reject entries with very tight SL vs spread.
    min_sl_spread_ratio: float = 0.0
    # Optional auto-correction: widen SL/TP when only spread-floor rule fails.
    auto_adjust_sl_for_spread: bool = False
    # Backtest execution-cost model (all optional; defaults keep historical behavior when unset).
    commission_per_lot_per_side: float = 0.0
    commission_per_lot_per_side_by_symbol: Dict[str, float] = Field(default_factory=dict)
    slippage_points: float = 0.0
    slippage_points_by_symbol: Dict[str, float] = Field(default_factory=dict)
    swap_per_lot_per_day_buy: float = 0.0
    swap_per_lot_per_day_sell: float = 0.0
    swap_per_lot_per_day_buy_by_symbol: Dict[str, float] = Field(default_factory=dict)
    swap_per_lot_per_day_sell_by_symbol: Dict[str, float] = Field(default_factory=dict)
    # Runtime auto-brake (opt-in): pause new executions on daily/weekly loss breach.
    daily_weekly_brake_enabled: bool = False
    daily_loss_brake_pct: float = 0.0
    weekly_loss_brake_pct: float = 0.0
    risk_brake_mode: str = "SHADOW_ONLY"  # SHADOW_ONLY | BLOCK_NEW
    risk_brake_cooldown_hours: int = 24


class StrategyConfig(BaseModel):
    # General per-symbol config overrides (opt-in).
    # Example:
    #   symbol_profiles_enabled: true
    #   symbol_profiles:
    #     XAUUSD:
    #       strategy: { direction_mode: "BOTH", min_rr_quality_floor: 0.8 }
    #       risk: { risk_percent: 0.5, max_spread_points: 80 }
    symbol_profiles_enabled: bool = False
    symbol_profiles: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    # Optional RR-quality guard (0/false keeps legacy behavior).
    rr_quality_guard_enabled: bool = False
    min_rr_quality_floor: float = 0.0
    # Max simultaneously open positions for the same symbol+direction.
    # 1 keeps legacy duplicate-block behavior.
    max_same_symbol_side_positions: int = 1
    # Max simultaneously pending orders for the same symbol+direction.
    # 1 keeps legacy duplicate-block behavior.
    max_pending_same_symbol_side_orders: int = 1
    # Optional quality gates for additional same-side entries (scale-in).
    # Applied only when max_same_symbol_side_positions > 1.
    scale_in_min_confidence: float = 85.0
    scale_in_min_bars_since_last_entry: int = 8
    scale_in_require_existing_profit: bool = False
    scale_in_min_unrealized_r: float = 0.0
    session_times: Dict[str, List[int]] = Field(default_factory=dict)
    # Optional regime gate (opt-in): block or direction-limit entries by volatility regime.
    regime_gate_enabled: bool = False
    # Optional global direction override: BOTH | BUY_ONLY | SELL_ONLY | NONE.
    direction_mode: str = "BOTH"
    regime_allowed_directions: Dict[str, str] = Field(
        default_factory=lambda: {
            "QUIET": "BOTH",
            "NORMAL": "BOTH",
            "VOLATILE": "BOTH",
            "EXTREME": "NONE",
        }
    )
    # Effective strategy timeframe contract.
    trend_tf: str = "H4"
    confirm_tf: str = "H1"
    confirm_tf_enabled: bool = False
    entry_tf: str = "M15"
    # Entry timeframe structural confirmation (BOS/CHOCH) for MTF mode.
    entry_structure_confirm_enabled: bool = True
    entry_structure_confirm_lookback_bars: int = 6
    entry_structure_allow_choch: bool = True
    entry_structure_require_state: bool = True
    # Entry-timeframe liquidity context filter (proximity + recent sweep)
    liquidity_context_enabled: bool = True
    liquidity_context_lookback_bars: int = 160
    liquidity_sweep_lookback_bars: int = 24
    liquidity_proximity_atr_mult: float = 0.35
    liquidity_require_sweep: bool = True
    liquidity_require_volume_confirmation: bool = False
    liquidity_eq_atr_multiplier: float = 0.5
    liquidity_require_equal_level: bool = True
    # Synthetic liquidity fallback behavior for missing EQ levels.
    # CONSERVATIVE is safer default; LEGACY remains available for backward testing.
    liquidity_fallback_mode: str = "CONSERVATIVE"  # LEGACY | OFF | CONSERVATIVE
    # Optional upstream signal controls (disabled by default for legacy compatibility).
    signal_dedup_enabled: bool = False
    signal_dedup_cooldown_bars: int = 12
    signal_dedup_atr_bucket_mult: float = 0.25
    setup_invalidation_enabled: bool = False
    setup_invalidation_move_atr_mult: float = 1.5
    # For market-entry scheduling (signal now, execute next bar open), invalidation can be too strict.
    # Keep legacy behavior by default (True), configurable per environment/profile.
    setup_invalidation_apply_on_scheduled_market_orders: bool = True
    # News-filter operational controls.
    news_filter_enabled: bool = True
    news_filter_fail_mode: str = "ALLOW"  # ALLOW | BLOCK
    news_filter_window_minutes: int = 30
    # Backtest-only override to fully bypass news filter evaluation (no HTTP/caching work).
    backtest_disable_news_filter: bool = True


class ExecutionConfig(BaseModel):
    partial_tp_pct: float = 0.5
    partial_rr: float = 2.0
    trail_atr_multiplier: float = 0.2
    atr_window: int = 14
    # Break-even/trailing controls (compat defaults preserve legacy behavior when keys are missing).
    be_enabled: bool = True
    be_trigger_rr: float = 1.0
    be_offset_ticks: int = 0
    trailing_enabled: bool = True
    trailing_start_rr: float = 0.0
    trailing_step_rr: float = 0.0
    # Edge-aware time management (OFF by default for backward compatibility).
    time_mgmt_enabled: bool = False
    time_mgmt_entry_tf_only: bool = True
    time_mgmt_grace_bars: int = 12
    time_mgmt_protection_bars: int = 24
    time_mgmt_hard_bars: int = 48
    time_mgmt_allow_loss_exit: bool = False
    time_mgmt_max_loss_r_multiple: float = 0.2
    time_mgmt_min_progress_r: float = 0.2
    verbose_management_logs: bool = False
    # Incremental market-data mode (closed bars + rolling cache/history persistence).
    incremental_data_enabled: bool = False
    incremental_probe_bars: int = 6
    # Max bars fetched in one incremental refresh when cache is stale.
    incremental_backfill_max_bars: int = 80
    # Extra safety bars added on top of detected cache gap.
    incremental_gap_buffer_bars: int = 2
    signal_use_closed_bars_only: bool = False
    incremental_persist_history: bool = True
    incremental_cache_rows: int = 500
    # Optional realtime tick cache for management/runtime pricing.
    tick_feed_enabled: bool = False
    tick_poll_interval_sec: float = 0.5
    dry_run_orders: bool = False
    # Live-vs-backtest execution-physics drift monitor (opt-in).
    execution_drift_monitor_enabled: bool = False
    execution_drift_window_trades: int = 50
    execution_drift_max_fill_slippage_points: float = 30.0
    execution_drift_max_wrong_side_rate: float = 0.0
    execution_drift_force_shadow_on_breach: bool = False
    # Daily reject root-cause report (opt-in).
    reject_report_enabled: bool = False
    reject_report_flush_minutes: int = 60
    reject_report_top_n: int = 20
    reject_report_output_dir: str = "runtime/reports"
    # MT5 account history exporter (live/demo only).
    mt5_history_export_enabled: bool = False
    mt5_history_export_interval_sec: float = 60.0
    mt5_history_export_output_dir: str = "runtime/mt5_history"
    mt5_history_export_positions_enabled: bool = True
    # Mandatory promotion gate before live mode (opt-in).
    enforce_promotion_gate_for_live: bool = False
    promotion_gate_artifact_path: str = ""
    promotion_gate_require_go: bool = True
    promotion_gate_fail_mode: str = "FORCE_SHADOW"  # FORCE_SHADOW | DISABLE_BOT


class LoggingConfig(BaseModel):
    # Candidate signal logging (console visibility; disabled by default).
    signal_detect_log_enabled: bool = False
    signal_detect_log_min_level: str = "DEBUG"
    signal_detect_rate_limit_per_bar: bool = True
    signal_detect_include_features: bool = True
    signal_detect_log_even_if_rejected: bool = True


class BacktestConfig(BaseModel):
    # Temporal robustness checks for backtest reporting.
    oos_ratio: float = 0.3
    walk_forward_folds: int = 4
    # Same-bar SL/TP collision resolution policy for backtest engine.
    collision_resolution_policy: str = "SL_FIRST"  # SL_FIRST | TP_FIRST | OPEN_DISTANCE
    # Execution-physics realism controls (backtest-only).
    simulate_bid_ask_fills: bool = True
    spread_aware_stop_triggers: bool = True
    gap_exit_at_open: bool = True
    # Deterministic spread calibration for backtest execution.
    spread_points_default: float = 0.0
    spread_points_by_symbol: Dict[str, float] = Field(default_factory=dict)
    post_backtest_analytics_enabled: bool = True
    # Optional multi-window evaluator profile (used by helper tooling).
    multi_window_eval_enabled: bool = False
    multi_window_eval_days: List[int] = Field(default_factory=lambda: [7, 14, 30])
    multi_window_eval_months: List[int] = Field(default_factory=lambda: [1, 2, 3])


class ITEEConfig(BaseModel):
    min_candles: int = 200
    recommended_candles: int = 500
    dump_json: bool = False
    dump_path: str = "backtest/output"
    exclude_last_candle: bool = True
    analysis_window: int = 200


class AvandraConfig(BaseModel):
    tehran_offset_minutes: int = 210
    dump_json: bool = False
    dump_path: str = "backtest/output"
    require_delta: bool = False
    exclude_last_candle: bool = True
    recommended_candles: int = 500
    set_ready_threshold: int = 70
    a_plus_threshold: int = 90
    max_gap_intervals_h4: int = 1
    max_gap_intervals_h1: int = 1
    max_gap_intervals_m15: int = 1


class GhostSLConfig(BaseModel):
    tick_size: Optional[float] = None
    dump_json: bool = False
    dump_path: str = "backtest/output"
    exclude_last_candle: bool = True
    recommended_candles: int = 120


class WallHunterConfig(BaseModel):
    pip_size: Optional[float] = None
    pip_size_by_symbol: Dict[str, float] = Field(default_factory=dict)
    atr_mode: str = "TR"
    top_k_liquidity: int = 10
    pivot_range_min: float = 0.5
    bos_buffer: float = 0.1
    fvg_merge_gap: float = 0.2
    displacement_body_sum_lookahead: int = 3
    displacement_body_sum_min: float = 2.0
    ob_body_ratio_min: float = 0.25
    volume_gate_mult: float = 1.5
    allow_equal_sweep: bool = False
    dump_json: bool = False
    dump_path: str = "backtest/output"
    recommended_candles: int = 320


class StrategyBlueprintConfig(BaseModel):
    enabled: bool = False
    shadow_mode: bool = True
    engine_version: str = "v2_active"
    dump_json: bool = True
    candle_audit_enabled: bool = True
    dump_path: str = "backtest/output"
    min_size_factor: float = 0.25
    mode: str = "conservative"
    # Explicit entry anchor for emitted blueprint signals.
    # SETUP_ENTRY preserves legacy setup-level coordinates.
    # SIGNAL_BAR_CLOSE aligns emitted entry with market-order scheduling.
    entry_anchor_mode: str = "SETUP_ENTRY"
    verbose_decision_logs: bool = False
    # Optional soft bypass for strict ITEE entry gate (OFF by default).
    itee_soft_entry_enabled: bool = False
    itee_soft_entry_reasons: List[str] = Field(default_factory=lambda: ["D1_RANGE", "WAIT_H4_RANGE"])
    itee_soft_entry_min_avandra_score: float = 85.0
    itee_soft_entry_require_execute_ready: bool = True
    # Optional soft bypass for non-EXECUTE_READY setup state (OFF by default).
    state_soft_entry_enabled: bool = False
    state_soft_entry_allowed_states: List[str] = Field(default_factory=lambda: ["ARMED"])
    state_soft_entry_min_avandra_score: float = 80.0
    state_soft_entry_require_side_match: bool = True
    # Ghost coherence can be a hard gate in strict mode; configurable for exploratory/live-tuning phases.
    ghost_coherence_hard_block: bool = True


class BlueprintModuleToggle(BaseModel):
    enabled: bool = False


class StrategyBlueprintModulesConfig(BaseModel):
    itee: BlueprintModuleToggle = BlueprintModuleToggle()
    avandra: BlueprintModuleToggle = BlueprintModuleToggle()
    ghost_sl: BlueprintModuleToggle = BlueprintModuleToggle()
    wall_hunter: BlueprintModuleToggle = BlueprintModuleToggle()


class _ConfigModel(BaseModel):
    model_config = ConfigDict(extra='allow')  # Allow extra fields like trading_sessions, secrets
    
    mt5: Dict[str, Any]
    risk: RiskConfig
    symbols: List[str]
    strategy: StrategyConfig
    execution: ExecutionConfig = ExecutionConfig()
    logging: LoggingConfig = LoggingConfig()
    backtest: BacktestConfig = BacktestConfig()
    strategy_blueprint: StrategyBlueprintConfig = StrategyBlueprintConfig()
    modules: StrategyBlueprintModulesConfig = StrategyBlueprintModulesConfig()
    itee: ITEEConfig = ITEEConfig()
    avandra: AvandraConfig = AvandraConfig()
    ghost_sl: GhostSLConfig = GhostSLConfig()
    wall_hunter: WallHunterConfig = WallHunterConfig()
    secrets: Dict[str, Any] = Field(default_factory=dict)  # Optional: secrets from config.yaml (MT5, Telegram, etc.)
    trading_sessions: Dict[str, Any] = Field(default_factory=dict)  # Optional: trading session overrides


class ConfigLoader:
    _instance = None

    def __new__(cls, path: str = None):
        if cls._instance is None:
            cls._instance = super(ConfigLoader, cls).__new__(cls)
            cls._instance._loaded = False
            cls._instance._data = {}
            cls._instance._path = path
            cls._instance._resolved_path = None
            cls._instance._mtime_ns = None
            cls._instance._lock = threading.RLock()
        return cls._instance

    @staticmethod
    def _safe_mtime_ns(path: str) -> Optional[int]:
        try:
            return int(os.stat(path).st_mtime_ns)
        except OSError:
            return None

    @staticmethod
    def _default_config_path() -> str:
        return os.path.abspath(
            os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config', 'config.yaml')
        )

    @staticmethod
    def _should_merge_with_base(path: str) -> bool:
        try:
            normalized = os.path.normcase(os.path.abspath(path))
            profiles_root = os.path.normcase(
                os.path.abspath(
                    os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config', 'profiles')
                )
            )
            return normalized.startswith(profiles_root + os.sep)
        except Exception:
            return False

    @staticmethod
    def _read_yaml_mapping(path: str) -> Dict[str, Any]:
        with open(path, 'r', encoding='utf-8') as f:
            raw = yaml.safe_load(f) or {}
        if not isinstance(raw, dict):
            raise ValueError(f'Config root must be a mapping, got: {type(raw).__name__}')
        return raw

    @staticmethod
    def _deep_merge_config(base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(base or {})
        for key, value in (overlay or {}).items():
            if isinstance(out.get(key), dict) and isinstance(value, dict):
                out[key] = ConfigLoader._deep_merge_config(out.get(key) or {}, value)
            else:
                out[key] = value
        return out

    @staticmethod
    def _merge_env_secrets(raw: Dict[str, Any]) -> Dict[str, Any]:
        """Merge secrets from environment/.env over config secrets."""
        root_dir = os.path.dirname(os.path.dirname(__file__))
        env_path = os.path.join(root_dir, '.env')
        # Always try to load local .env if present; no-op otherwise.
        load_dotenv(dotenv_path=env_path, override=False)

        env_keys = (
            'MT5_LOGIN',
            'MT5_PASSWORD',
            'MT5_SERVER',
            'TELEGRAM_BOT_TOKEN',
            'TELEGRAM_GROUP_ID',
            'TELEGRAM_CONF_THRESHOLD',
            'MAX_LOT_CAP',
            'ECONOMY_CALENDAR_URL',
        )

        out = dict(raw)
        secrets = dict(out.get('secrets') or {})
        for key in env_keys:
            value = os.getenv(key)
            if value is not None and str(value).strip() != '':
                secrets[key] = value
        out['secrets'] = secrets

        # Backward compatibility: support legacy key name.
        risk_cfg = out.get('risk')
        if isinstance(risk_cfg, dict):
            if 'risk_percent' not in risk_cfg and 'default_risk_pct' in risk_cfg:
                risk_cfg['risk_percent'] = risk_cfg.get('default_risk_pct')
            out['risk'] = risk_cfg

        return out

    def load(self, path: str = None, *, force_reload: bool = False):
        if path is None and self._loaded and self._resolved_path:
            p_raw = self._resolved_path
        else:
            p_raw = path or self._path or self._default_config_path()
        p = os.path.abspath(p_raw)
        with self._lock:
            if self._loaded and self._resolved_path is None and path is None and not force_reload:
                # test/manual injection mode: keep in-memory payload when no file path was bound.
                return self._data
            merge_with_base = self._should_merge_with_base(p)
            base_path = self._default_config_path()
            current_mtime_ns = self._safe_mtime_ns(p)
            if merge_with_base:
                current_mtime_ns = hash((current_mtime_ns, self._safe_mtime_ns(base_path)))
            same_path = bool(self._resolved_path == p)
            if self._loaded and same_path and not force_reload:
                # Keep cached config only when file timestamp is unchanged.
                if current_mtime_ns is None or self._mtime_ns == current_mtime_ns:
                    return self._data
            try:
                raw = self._read_yaml_mapping(p)
                if merge_with_base:
                    base_raw = self._read_yaml_mapping(base_path)
                    raw = self._deep_merge_config(base_raw, raw)

                raw = self._merge_env_secrets(raw)
                cfg = _ConfigModel(**raw)

                # use model_dump to be compatible with pydantic v2
                try:
                    self._data = cfg.model_dump()
                except AttributeError:
                    self._data = cfg.dict()
                self._loaded = True
                self._resolved_path = p
                self._mtime_ns = current_mtime_ns
                return self._data
            except (OSError, yaml.YAMLError, ValidationError, ValueError) as exc:
                # Fail-fast: invalid config must stop runtime rather than silently degrading.
                self._loaded = False
                self._data = {}
                self._resolved_path = p
                self._mtime_ns = None
                raise RuntimeError(f'Failed to load config from {p}: {exc}') from exc


config = ConfigLoader()

BLUEPRINT_MODULE_NAMES = ("itee", "avandra", "ghost_sl", "wall_hunter")

BLUEPRINT_EFFECTIVE_TIMEFRAMES = {
    "trend_tf": "H4",
    "confirm_tf": "H1",
    "confirm_tf_enabled": True,
    "entry_tf": "M15",
    "source": "BLUEPRINT_FIXED",
}


def _is_blueprint_primary_enabled(cfg: Dict[str, Any]) -> bool:
    if not isinstance(cfg, dict):
        return False
    bp_cfg = cfg.get("strategy_blueprint", {})
    return bool(isinstance(bp_cfg, dict) and bp_cfg.get("enabled", False))


def resolve_blueprint_module_flags(cfg: Dict[str, Any]) -> Dict[str, bool]:
    payload = cfg if isinstance(cfg, dict) else {}
    modules_cfg = payload.get("modules", {}) if isinstance(payload.get("modules"), dict) else {}
    return {
        name: bool((modules_cfg.get(name) or {}).get("enabled", False)) if isinstance(modules_cfg, dict) else False
        for name in BLUEPRINT_MODULE_NAMES
    }


def resolve_effective_blueprint_modules(cfg: Dict[str, Any]) -> Dict[str, bool]:
    blueprint_enabled = _is_blueprint_primary_enabled(cfg)
    configured_flags = resolve_blueprint_module_flags(cfg)
    return {
        name: bool(blueprint_enabled and configured_flags.get(name, False))
        for name in BLUEPRINT_MODULE_NAMES
    }


def resolve_legacy_module_enable_flags(cfg: Dict[str, Any]) -> Dict[str, bool]:
    payload = cfg if isinstance(cfg, dict) else {}
    out: Dict[str, bool] = {}
    for name in BLUEPRINT_MODULE_NAMES:
        node = payload.get(name, {})
        out[name] = bool(isinstance(node, dict) and "enabled" in node)
    return out


def resolve_timeframes(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Return normalized timeframe config with safe defaults."""
    if _is_blueprint_primary_enabled(cfg):
        return dict(BLUEPRINT_EFFECTIVE_TIMEFRAMES)
    strategy_cfg = cfg.get("strategy", {}) if isinstance(cfg, dict) else {}
    confirm_tf_enabled = bool(strategy_cfg.get("confirm_tf_enabled", False))
    trend_tf = str(strategy_cfg.get("trend_tf", "H4")).upper()
    confirm_tf = str(strategy_cfg.get("confirm_tf", "H1")).upper()
    entry_tf = str(strategy_cfg.get("entry_tf", "M15")).upper()
    return {
        "trend_tf": trend_tf,
        "confirm_tf": confirm_tf,
        "confirm_tf_enabled": confirm_tf_enabled,
        "entry_tf": entry_tf,
        "source": "STRATEGY",
    }


def resolve_config_contracts(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Resolve activation/precedence contracts for runtime feature flags.

    This function is read-only and does not change behavior. It exposes:
    - effective mode toggles
    - precedence outcomes
    - human-actionable conflict/warning codes
    """
    payload = cfg if isinstance(cfg, dict) else {}
    strategy_cfg = payload.get("strategy", {}) if isinstance(payload.get("strategy"), dict) else {}
    blueprint_cfg = payload.get("strategy_blueprint", {}) if isinstance(payload.get("strategy_blueprint"), dict) else {}
    modules_cfg = payload.get("modules", {}) if isinstance(payload.get("modules"), dict) else {}
    execution_cfg = payload.get("execution", {}) if isinstance(payload.get("execution"), dict) else {}
    risk_cfg = payload.get("risk", {}) if isinstance(payload.get("risk"), dict) else {}

    blueprint_primary = bool(blueprint_cfg.get("enabled", False))
    blueprint_modules = resolve_blueprint_module_flags(payload)
    module_effective = resolve_effective_blueprint_modules(payload)
    legacy_enable_flags = resolve_legacy_module_enable_flags(payload)

    effective_tf = resolve_timeframes(payload)
    confirm_tf_enabled = bool(effective_tf.get("confirm_tf_enabled", False))
    news_filter_enabled = bool(strategy_cfg.get("news_filter_enabled", True))
    news_filter_fail_mode = str(strategy_cfg.get("news_filter_fail_mode", "ALLOW")).upper()
    direction_mode = str(strategy_cfg.get("direction_mode", "BOTH")).upper()

    warnings: List[str] = []
    if (not blueprint_primary) and any(blueprint_modules.values()):
        warnings.append("BLUEPRINT_MODULES_IGNORED_WHEN_BLUEPRINT_DISABLED")
    if any(legacy_enable_flags.values()):
        warnings.append("LEGACY_MODULE_ENABLE_FLAGS_IGNORED")
    if (not news_filter_enabled) and news_filter_fail_mode == "BLOCK":
        warnings.append("NEWS_FAIL_MODE_IGNORED_WHEN_FILTER_DISABLED")
    if blueprint_primary:
        raw_tf = {
            "trend_tf": str(strategy_cfg.get("trend_tf", "H4")).upper(),
            "confirm_tf": str(strategy_cfg.get("confirm_tf", "H1")).upper(),
            "confirm_tf_enabled": bool(strategy_cfg.get("confirm_tf_enabled", False)),
            "entry_tf": str(strategy_cfg.get("entry_tf", "M15")).upper(),
        }
        expected_tf = {
            key: effective_tf.get(key)
            for key in ("trend_tf", "confirm_tf", "confirm_tf_enabled", "entry_tf")
        }
        if raw_tf != expected_tf:
            warnings.append("STRATEGY_TIMEFRAMES_IGNORED_WHEN_BLUEPRINT_ENABLED")

    return {
        "strategy_mode": "BLUEPRINT_4MODULE" if blueprint_primary else "NO_ACTIVE_STRATEGY",
        "blueprint_primary_enabled": blueprint_primary,
        "timeframes": {
            "trend_tf": str(effective_tf.get("trend_tf", "H4")).upper(),
            "confirm_tf": str(effective_tf.get("confirm_tf", "H1")).upper(),
            "confirm_tf_enabled": confirm_tf_enabled,
            "entry_tf": str(effective_tf.get("entry_tf", "M15")).upper(),
            "source": str(effective_tf.get("source", "STRATEGY")),
        },
        "modules": {
            "blueprint_flags": blueprint_modules,
            "effective_blueprint_modules": module_effective,
            "legacy_enable_flags_present": legacy_enable_flags,
        },
        "gates": {
            "direction_mode": direction_mode,
            "rr_quality_guard_enabled": bool(strategy_cfg.get("rr_quality_guard_enabled", False)),
            "regime_gate_enabled": bool(strategy_cfg.get("regime_gate_enabled", False)),
            "signal_dedup_enabled": bool(strategy_cfg.get("signal_dedup_enabled", False)),
            "setup_invalidation_enabled": bool(strategy_cfg.get("setup_invalidation_enabled", False)),
            "news_filter_enabled": news_filter_enabled,
            "news_filter_fail_mode": news_filter_fail_mode,
            "time_mgmt_enabled": bool(execution_cfg.get("time_mgmt_enabled", False)),
            "dry_run_orders": bool(execution_cfg.get("dry_run_orders", False)),
            "portfolio_risk_enabled": bool(risk_cfg.get("portfolio_risk_enabled", False)),
            "currency_exposure_enabled": bool(risk_cfg.get("currency_exposure_enabled", True)),
            "correlation_guard_enabled": bool(risk_cfg.get("correlation_guard_enabled", False)),
        },
        "warnings": list(warnings),
    }


def render_config_contract_summary(contract: Dict[str, Any]) -> List[str]:
    """Render concise startup summary lines for operator visibility."""
    c = contract if isinstance(contract, dict) else {}
    tf = c.get("timeframes", {}) if isinstance(c.get("timeframes"), dict) else {}
    mods = c.get("modules", {}) if isinstance(c.get("modules"), dict) else {}
    gates = c.get("gates", {}) if isinstance(c.get("gates"), dict) else {}
    w = c.get("warnings", []) if isinstance(c.get("warnings"), list) else []
    lines: List[str] = []
    lines.append(
        "[CONFIG-CONTRACT] mode=%s tf_source=%s trend=%s confirm=%s/%s entry=%s"
        % (
            str(c.get("strategy_mode", "UNKNOWN")),
            str(tf.get("source", "UNKNOWN")),
            str(tf.get("trend_tf", "H4")),
            str(tf.get("confirm_tf", "H1")),
            str(bool(tf.get("confirm_tf_enabled", False))).lower(),
            str(tf.get("entry_tf", "M15")),
        )
    )
    lines.append(
        "[CONFIG-CONTRACT] modules effective_blueprint=%s legacy_enable_flags=%s"
        % (
            str(mods.get("effective_blueprint_modules", {})),
            str(mods.get("legacy_enable_flags_present", {})),
        )
    )
    lines.append(
        "[CONFIG-CONTRACT] gates direction=%s news=%s(%s) dedup=%s invalidation=%s rr_guard=%s regime=%s time_mgmt=%s dry_run=%s"
        % (
            str(gates.get("direction_mode", "BOTH")),
            str(bool(gates.get("news_filter_enabled", True))).lower(),
            str(gates.get("news_filter_fail_mode", "ALLOW")),
            str(bool(gates.get("signal_dedup_enabled", False))).lower(),
            str(bool(gates.get("setup_invalidation_enabled", False))).lower(),
            str(bool(gates.get("rr_quality_guard_enabled", False))).lower(),
            str(bool(gates.get("regime_gate_enabled", False))).lower(),
            str(bool(gates.get("time_mgmt_enabled", False))).lower(),
            str(bool(gates.get("dry_run_orders", False))).lower(),
        )
    )
    if w:
        lines.append("[CONFIG-CONTRACT] warnings=%s" % ",".join(str(x) for x in w))
    else:
        lines.append("[CONFIG-CONTRACT] warnings=NONE")
    return lines


__all__ = [
    "config",
    "ConfigLoader",
    "_ConfigModel",
    "BLUEPRINT_MODULE_NAMES",
    "RiskConfig",
    "StrategyConfig",
    "LoggingConfig",
    "BacktestConfig",
    "StrategyBlueprintConfig",
    "StrategyBlueprintModulesConfig",
    "ITEEConfig",
    "AvandraConfig",
    "GhostSLConfig",
    "WallHunterConfig",
    "resolve_timeframes",
    "resolve_config_contracts",
    "render_config_contract_summary",
    "resolve_blueprint_module_flags",
    "resolve_effective_blueprint_modules",
    "resolve_legacy_module_enable_flags",
]
