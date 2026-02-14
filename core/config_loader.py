import os
from typing import Any, Dict, List
import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class RiskConfig(BaseModel):
    max_lot_cap: float = 1.0
    min_stop_points: int = 10
    # Stored as percentage, e.g. 1.0 means 1%
    risk_percent: float = 1.0
    # Hard cap on concurrently open trades to bound portfolio risk.
    max_open_trades: int = 5


class StrategyConfig(BaseModel):
    atr_window: int = 14
    swing_window: int = 5
    session_times: Dict[str, List[int]] = Field(default_factory=dict)
    score_threshold: int = 70


class ExecutionConfig(BaseModel):
    partial_tp_pct: float = 0.5
    partial_rr: float = 2.0
    trail_atr_multiplier: float = 0.2
    atr_window: int = 14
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

__all__ = ["config", "ConfigLoader", "_ConfigModel", "RiskConfig", "StrategyConfig"]
