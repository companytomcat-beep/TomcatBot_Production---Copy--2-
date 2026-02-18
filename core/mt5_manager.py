import os
import logging
from typing import Any
from utils import NullEngine
from core import config_loader

logger = logging.getLogger(__name__)


def _safe_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _safe_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except Exception:
        return float(default)


def init_engine(skip_mt5: bool, base_dir: str) -> Any:
    try:
        # lazy import inside function to avoid top-level MT5 dependency
        try:
            from core.data_engine import MetaTraderEngine
        except Exception:
            logger.exception('MetaTrader engine import failed; using NullEngine')
            return NullEngine()

        if not skip_mt5:
            mt5_cfg = {}
            try:
                cfg = config_loader.config.load() or {}
                mt5_cfg = cfg.get("mt5", {}) if isinstance(cfg, dict) else {}
                if not isinstance(mt5_cfg, dict):
                    mt5_cfg = {}
            except Exception:
                mt5_cfg = {}
            allow_netting = bool(mt5_cfg.get("allow_netting", False))
            max_attempts = max(1, _safe_int(mt5_cfg.get("connect_max_attempts", 7), 7))
            initial_delay = max(0.1, _safe_float(mt5_cfg.get("connect_initial_delay", 1.0), 1.0))
            try:
                from core.mt5_connector import safe_connect
                engine = MetaTraderEngine(connect_on_init=False)
                try:
                    safe_connect(
                        max_attempts=max_attempts,
                        initial_delay=initial_delay,
                        allow_netting=allow_netting,
                        login=getattr(engine, "login", None),
                        password=getattr(engine, "password", None),
                        server=getattr(engine, "server", None),
                    )
                    engine.connected = True
                except Exception as exc:
                    msg = str(exc).lower()
                    if ("non-hedging" in msg or "netting" in msg) and not allow_netting:
                        logger.error(
                            "MT5 connection blocked by account mode policy (allow_netting=false). "
                            "Set mt5.allow_netting=true only if you intentionally want netting mode."
                        )
                        return NullEngine()
                    # Fallback: try data-engine connect path once (keeps previous behavior for transient failures).
                    try:
                        engine.connect(max_retries=1)
                    except Exception:
                        logger.exception("MT5 fallback connect failed; using NullEngine")
                        return NullEngine()
            except Exception:
                try:
                    engine = MetaTraderEngine(connect_on_init=not skip_mt5)
                except Exception:
                    engine = NullEngine()
        else:
            try:
                engine = MetaTraderEngine(connect_on_init=False)
            except Exception:
                engine = NullEngine()
        return engine
    except Exception:
        logger.exception('Engine initialization fallback triggered')
        return NullEngine()
