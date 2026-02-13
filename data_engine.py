"""Compatibility shim: re-export the production MetaTrader engine.

Prefer importing `MetaTraderEngine` from `core.data_engine`.
"""

from core.data_engine import MetaTraderEngine

__all__ = ['MetaTraderEngine']
