import os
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
    # Behavior when computed volume is below broker minimum.
    min_volume_policy: str = "REJECT"  # REJECT | ROUND_UP_WITH_CAP
    # Max allowed actual-risk / target-risk ratio for ROUND_UP_WITH_CAP.
    max_risk_multiplier_when_rounding: float = 1.2
    # Preferred normalized spread limits (points / pips), with optional per-symbol overrides.
    max_spread_points: Optional[float] = None
    max_spread_pips: Optional[float] = None
    max_spread_points_by_symbol: Dict[str, float] = Field(default_factory=dict)
    max_spread_pips_by_symbol: Dict[str, float] = Field(default_factory=dict)


class StrategyConfig(BaseModel):
    atr_window: int = 14
    swing_window: int = 5
    session_times: Dict[str, List[int]] = Field(default_factory=dict)
    score_threshold: int = 70
    # Explicit SELL gate (must not depend on mtf_enabled).
    sell_signals_enabled: bool = False
    # Multi-timeframe configuration (default to legacy single-TF behavior)
    mtf_enabled: bool = False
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
    # LEGACY preserves historical behavior.
    liquidity_fallback_mode: str = "LEGACY"  # LEGACY | OFF | CONSERVATIVE
    # Optional upstream signal controls (disabled by default for legacy compatibility).
    signal_dedup_enabled: bool = False
    signal_dedup_cooldown_bars: int = 12
    signal_dedup_atr_bucket_mult: float = 0.25
    setup_invalidation_enabled: bool = False
    setup_invalidation_move_atr_mult: float = 1.5
    # News-filter operational controls.
    news_filter_enabled: bool = True
    news_filter_fail_mode: str = "ALLOW"  # ALLOW | BLOCK
    news_filter_window_minutes: int = 30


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
    dry_run_orders: bool = True


class _ConfigModel(BaseModel):
    model_config = ConfigDict(extra='allow')  # Allow extra fields like trading_sessions, secrets
    
    mt5: Dict[str, Any]
    risk: RiskConfig
    symbols: List[str]
    strategy: StrategyConfig
    execution: ExecutionConfig = ExecutionConfig()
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
        return cls._instance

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
            'MIN_AI_SCORE',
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

    def load(self, path: str = None):
        if self._loaded:
            return self._data

        p = path or self._path or os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config', 'config.yaml')
        try:
            with open(p, 'r', encoding='utf-8') as f:
                raw = yaml.safe_load(f) or {}

            if not isinstance(raw, dict):
                raise ValueError(f'Config root must be a mapping, got: {type(raw).__name__}')

            raw = self._merge_env_secrets(raw)
            cfg = _ConfigModel(**raw)

            # use model_dump to be compatible with pydantic v2
            try:
                self._data = cfg.model_dump()
            except Exception:
                self._data = cfg.dict()
            self._loaded = True
            return self._data
        except (OSError, yaml.YAMLError, ValidationError, ValueError) as exc:
            # Fail-fast: invalid config must stop runtime rather than silently degrading.
            self._loaded = False
            self._data = {}
            raise RuntimeError(f'Failed to load config from {p}: {exc}') from exc


config = ConfigLoader()

def resolve_timeframes(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Return normalized timeframe config with safe defaults."""
    strategy_cfg = cfg.get("strategy", {}) if isinstance(cfg, dict) else {}
    mtf_enabled = bool(strategy_cfg.get("mtf_enabled", False))
    confirm_tf_enabled = bool(strategy_cfg.get("confirm_tf_enabled", False))
    trend_tf = str(strategy_cfg.get("trend_tf", "H4")).upper()
    confirm_tf = str(strategy_cfg.get("confirm_tf", "H1")).upper()
    entry_tf = str(strategy_cfg.get("entry_tf", "M15")).upper()
    return {
        "mtf_enabled": mtf_enabled,
        "trend_tf": trend_tf,
        "confirm_tf": confirm_tf,
        "confirm_tf_enabled": confirm_tf_enabled,
        "entry_tf": entry_tf,
    }


__all__ = [
    "config",
    "ConfigLoader",
    "_ConfigModel",
    "RiskConfig",
    "StrategyConfig",
    "resolve_timeframes",
]
