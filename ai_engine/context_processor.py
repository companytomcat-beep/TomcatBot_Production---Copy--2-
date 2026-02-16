from typing import Any, Dict, List, Optional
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
            return None


class ContextProcessor:
    def __init__(self, fetcher: Optional[DXYFetcher] = None):
        self.fetcher = fetcher or DXYFetcher()
        self._safety_block = False
        self._safety_reason = None

    def get_dxy_bias(self) -> str:
        """Return the DXY bias as a string: 'Bullish'|'Bearish'|'Neutral'."""
        return str(self.get_dxy_bias_status().get('bias', 'Neutral'))

    def get_dxy_bias_status(self) -> Dict[str, Any]:
        """Return bias with availability metadata."""
        try:
            raw = self.fetcher.fetch()
        except Exception:
            return {
                'bias': 'Neutral',
                'unavailable': True,
                'reason': 'FETCH_EXCEPTION',
            }
        if raw is None:
            return {
                'bias': 'Neutral',
                'unavailable': True,
                'reason': 'FETCH_NONE',
            }
        norm = _normalize_dxy_bias(raw)
        if norm is None:
            return {
                'bias': 'Neutral',
                'unavailable': True,
                'reason': 'INVALID_BIAS_VALUE',
            }
        return {
            'bias': norm,
            'unavailable': False,
            'reason': 'OK',
        }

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


def get_dxy_bias_status() -> Dict[str, Any]:
    return _processor.get_dxy_bias_status()


def set_safety_block(flag: bool, reason: Optional[str] = None) -> None:
    _processor.set_safety_block(flag, reason)


def is_safety_blocked() -> bool:
    return _processor.is_safety_blocked()


def get_safety_reason() -> Optional[str]:
    return _processor.get_safety_reason()


def _normalize_dxy_bias(raw: Any) -> Optional[str]:
    text = str(raw or '').strip().lower()
    if not text:
        return None
    if text in ('bullish', 'bull', 'up', 'strong'):
        return 'Bullish'
    if text in ('bearish', 'bear', 'down', 'weak'):
        return 'Bearish'
    if text in ('neutral', 'flat', 'none'):
        return 'Neutral'
    return None


def _coerce_allowlist(raw: Any) -> List[str]:
    if not isinstance(raw, list):
        return []
    out: List[str] = []
    for item in raw:
        sym = str(item or '').strip().upper()
        if sym:
            out.append(sym)
    return out


def _is_default_usd_symbol(symbol: str) -> bool:
    sym = str(symbol or '').strip().upper()
    default_symbols = {
        'EURUSD',
        'GBPUSD',
        'AUDUSD',
        'NZDUSD',
        'USDJPY',
        'USDCAD',
        'USDCHF',
        'XAUUSD',
        'XAGUSD',
    }
    return sym in default_symbols


def _symbol_usd_role(symbol: str) -> Optional[str]:
    sym = str(symbol or '').strip().upper()
    if len(sym) >= 6 and sym.startswith('USD'):
        return 'BASE'
    if len(sym) >= 6 and sym.endswith('USD'):
        return 'QUOTE'
    return None


def compute_dxy_context_adjustment(
    symbol: str,
    direction: str,
    *,
    cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Conservative DXY context adjustment for USD pairs (both BUY/SELL)."""
    if cfg is None:
        try:
            cfg = config.load() or {}
        except Exception:
            cfg = {}
    ai_cfg = cfg.get('ai', {}) if isinstance(cfg, dict) else {}
    enabled = bool(ai_cfg.get('dxy_bias_enabled', False))
    try:
        strength = float(ai_cfg.get('dxy_bias_strength', 5.0))
    except Exception:
        strength = 5.0
    strength = max(0.0, min(20.0, strength))
    allowlist = _coerce_allowlist(ai_cfg.get('dxy_symbols_allowlist', []))
    sym = str(symbol or '').strip().upper()
    dir_norm = str(direction or '').strip().upper()

    status = get_dxy_bias_status()
    bias = str(status.get('bias', 'Neutral'))
    unavailable = bool(status.get('unavailable', False))
    role = _symbol_usd_role(sym)

    out = {
        'enabled': enabled,
        'symbol': sym,
        'direction': dir_norm,
        'bias': bias,
        'strength': float(strength),
        'unavailable': unavailable,
        'applied': False,
        'delta_score': 0.0,
        'role': role,
        'reason': 'DISABLED',
    }
    if not enabled:
        return out
    if unavailable:
        out['reason'] = str(status.get('reason') or 'DXY_UNAVAILABLE')
        return out
    if bias == 'Neutral':
        out['reason'] = 'NEUTRAL_BIAS'
        return out
    if dir_norm not in ('BUY', 'SELL'):
        out['reason'] = 'UNSUPPORTED_DIRECTION'
        return out

    if allowlist:
        if sym not in allowlist:
            out['reason'] = 'SYMBOL_NOT_IN_ALLOWLIST'
            return out
    else:
        if not _is_default_usd_symbol(sym):
            out['reason'] = 'SYMBOL_NOT_DEFAULT_USD_SET'
            return out

    if role not in ('BASE', 'QUOTE'):
        out['reason'] = 'NOT_USD_PAIR_ROLE'
        return out

    market_effect = 1.0 if role == 'BASE' else -1.0
    bias_sign = 1.0 if bias == 'Bullish' else -1.0
    direction_sign = 1.0 if dir_norm == 'BUY' else -1.0
    alignment = market_effect * bias_sign * direction_sign
    out['delta_score'] = float(strength if alignment > 0 else -strength)
    out['applied'] = True
    out['reason'] = 'APPLIED'
    return out
