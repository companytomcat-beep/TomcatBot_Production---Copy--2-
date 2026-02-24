from datetime import datetime, timezone
from typing import Any, Dict, Optional, Set
from core.config_loader import config


def _normalize_session_name(raw: Any) -> str:
    val = str(raw or "").strip().lower()
    if val in ("new_york", "newyork", "ny"):
        return "ny"
    if val in ("london", "ldn"):
        return "london"
    if val in ("asia", "asian"):
        return "asia"
    return val


def is_trading_allowed(
    now: Optional[datetime] = None,
    *,
    symbol: Optional[str] = None,
    cfg: Optional[Dict[str, Any]] = None,
) -> bool:
    """Return True if trading is allowed now based on `trading_sessions` config.

    If `trading_sessions.ignore_time_filters` is True → always return True.
    Otherwise honor boolean flags for `london`, `new_york`, `asia` and the
    configured `strategy.session_times` windows.

    Optional symbol-specific profile:
    - strategy.symbol_session_profile_enabled=true
    - strategy.symbol_session_profiles: {"XAUUSD": ["london","ny"], ...}
    """
    if now is None:
        now = datetime.now(timezone.utc)
    hour = now.hour

    try:
        cfg_loaded = cfg if isinstance(cfg, dict) else config.load()
    except Exception:
        cfg_loaded = {}

    ts = cfg_loaded.get('trading_sessions', {}) or {}
    # Override: if true, allow trading immediately
    if ts.get('ignore_time_filters', False):
        return True

    # Get time windows from strategy.session_times with defaults
    strategy_cfg = cfg_loaded.get('strategy', {}) if isinstance(cfg_loaded, dict) else {}
    sess = strategy_cfg.get('session_times', {})
    london = sess.get('london', [7, 16])
    ny = sess.get('ny', sess.get('new_york', [12, 21]))
    asia = sess.get('asia', [0, 6])

    def _parse(window, default):
        try:
            return int(window[0]), int(window[1])
        except Exception:
            return default

    ls, le = _parse(london, (7, 16))
    ns, ne = _parse(ny, (12, 21))
    as_s, as_e = _parse(asia, (0, 6))

    in_london = (ls <= hour < le)
    in_ny = (ns <= hour < ne)
    in_asia = (as_s <= hour < as_e)

    in_session_map = {
        "london": bool(in_london),
        "ny": bool(in_ny),
        "asia": bool(in_asia),
    }

    # Optional symbol-specific profile layer.
    profile_enabled = bool(strategy_cfg.get("symbol_session_profile_enabled", False))
    if profile_enabled and symbol is not None:
        profiles = strategy_cfg.get("symbol_session_profiles", {})
        if isinstance(profiles, dict):
            sym_key = str(symbol).upper()
            symbol_profile = profiles.get(sym_key) or profiles.get(sym_key.replace(".", ""))
            if isinstance(symbol_profile, (list, tuple)):
                allowed_sessions: Set[str] = set()
                for item in symbol_profile:
                    norm = _normalize_session_name(item)
                    if norm in ("london", "ny", "asia"):
                        allowed_sessions.add(norm)
                if allowed_sessions:
                    return any(in_session_map.get(name, False) for name in allowed_sessions)

    # Respect enabled/disabled session flags (defaults: london True, new_york True, asia False)
    london_enabled = bool(ts.get('london', True))
    ny_enabled = bool(ts.get('new_york', ts.get('ny', True)))
    asia_enabled = bool(ts.get('asia', False))

    allowed = (in_session_map["london"] and london_enabled) or (in_session_map["ny"] and ny_enabled) or (in_session_map["asia"] and asia_enabled)
    return bool(allowed)


# Backwards compatibility: some modules call `is_london_or_ny`
def is_london_or_ny(now: Optional[datetime] = None) -> bool:
    return is_trading_allowed(now=now)
