import os
import logging
from typing import Any
from utils import NullEngine

logger = logging.getLogger(__name__)


def init_engine(skip_mt5: bool, base_dir: str) -> Any:
    try:
        # lazy import inside function to avoid top-level MT5 dependency
        try:
            from core.data_engine import MetaTraderEngine
        except Exception:
            logger.exception('MetaTrader engine import failed; using NullEngine')
            return NullEngine()

        if not skip_mt5:
            try:
                from core.mt5_connector import safe_connect
                try:
                    safe_connect()
                    engine = MetaTraderEngine(connect_on_init=False)
                    engine.connected = True
                except Exception:
                    engine = MetaTraderEngine(connect_on_init=True)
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
