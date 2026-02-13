from typing import Optional
from core.config_loader import config


class DXYFetcher:
    """Mock/Fetcher for DXY bias.

    Currently reads manual bias from config under `ai.dxy_bias`.
    Designed so an API-backed fetcher can replace the `fetch()` method.
    """

    def fetch(self) -> Optional[str]:
        # Read from config for now
        try:
            cfg = config.load()
            ai_cfg = cfg.get('ai', {}) if isinstance(cfg, dict) else {}
            bias = ai_cfg.get('dxy_bias')
            if bias is None:
                return 'Neutral'
            return str(bias)
        except Exception:
            return 'Neutral'


class ContextProcessor:
    def __init__(self, fetcher: Optional[DXYFetcher] = None):
        self.fetcher = fetcher or DXYFetcher()
        self._safety_block = False
        self._safety_reason = None

    def get_dxy_bias(self) -> str:
        """Return the DXY bias as a string: 'Bullish'|'Bearish'|'Neutral'."""
        b = self.fetcher.fetch()
        if not b:
            return 'Neutral'
        return str(b)

    def set_safety_block(self, flag: bool, reason: Optional[str] = None) -> None:
        self._safety_block = bool(flag)
        self._safety_reason = reason

    def is_safety_blocked(self) -> bool:
        return bool(self._safety_block)

    def get_safety_reason(self) -> Optional[str]:
        return self._safety_reason


# convenience module-level instance
_processor = ContextProcessor()


def get_dxy_bias() -> str:
    return _processor.get_dxy_bias()


def set_safety_block(flag: bool, reason: Optional[str] = None) -> None:
    _processor.set_safety_block(flag, reason)


def is_safety_blocked() -> bool:
    return _processor.is_safety_blocked()


def get_safety_reason() -> Optional[str]:
    return _processor.get_safety_reason()
