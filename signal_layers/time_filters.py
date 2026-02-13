from datetime import datetime, timezone
from typing import Optional
from core.config_loader import config


def is_trading_allowed(now: Optional[datetime] = None) -> bool:
    """Return True if trading is allowed now based on `trading_sessions` config.

    If `trading_sessions.ignore_time_filters` is True → always return True.
    Otherwise honor boolean flags for `london`, `new_york`, `asia` and the
    configured `strategy.session_times` windows.
    """
    if now is None:
        now = datetime.now(timezone.utc)
    hour = now.hour

    try:
        cfg = config.load()
    except Exception:
        cfg = {}

    ts = cfg.get('trading_sessions', {}) or {}
    # Override: if true, allow trading immediately
    if ts.get('ignore_time_filters', False):
        return True

    # Get time windows from strategy.session_times with defaults
    sess = cfg.get('strategy', {}).get('session_times', {})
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

    # Respect enabled/disabled session flags (defaults: london True, new_york True, asia False)
    london_enabled = bool(ts.get('london', True))
    ny_enabled = bool(ts.get('new_york', ts.get('ny', True)))
    asia_enabled = bool(ts.get('asia', False))

    allowed = (in_london and london_enabled) or (in_ny and ny_enabled) or (in_asia and asia_enabled)
    return bool(allowed)


# Backwards compatibility: some modules call `is_london_or_ny`
def is_london_or_ny(now: Optional[datetime] = None) -> bool:
    return is_trading_allowed(now=now)
