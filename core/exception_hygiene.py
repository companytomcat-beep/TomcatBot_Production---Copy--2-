"""Central exception hygiene helpers.

Provides:
- Structured exception logging with traceback + context
- Global counters for observability
"""

from __future__ import annotations

import logging
import threading
import traceback
from typing import Any, Dict, Optional

_LOCK = threading.RLock()
_STATS: Dict[str, Any] = {
    "exceptions_caught_count": 0,
    "exceptions_by_location": {},
}


def reset_exception_counters() -> None:
    with _LOCK:
        _STATS["exceptions_caught_count"] = 0
        _STATS["exceptions_by_location"] = {}


def snapshot_exception_counters(*, reset: bool = False) -> Dict[str, Any]:
    with _LOCK:
        out = {
            "exceptions_caught_count": int(_STATS.get("exceptions_caught_count", 0) or 0),
            "exceptions_by_location": dict(_STATS.get("exceptions_by_location", {}) or {}),
        }
        if reset:
            _STATS["exceptions_caught_count"] = 0
            _STATS["exceptions_by_location"] = {}
    return out


def record_exception(
    location: str,
    *,
    operation: str,
    logger: Optional[logging.Logger] = None,
    symbol: Optional[str] = None,
    timeframe: Optional[str] = None,
    recoverable: bool = True,
    extra: Optional[Dict[str, Any]] = None,
    exc: Optional[BaseException] = None,
) -> None:
    """Log exception with traceback and increment global counters.

    Intended usage:
      try:
          ...
      except Exception:
          record_exception("module.func", operation="doing_x", symbol="EURUSD")
    """
    loc = str(location or "unknown_location")
    with _LOCK:
        _STATS["exceptions_caught_count"] = int(_STATS.get("exceptions_caught_count", 0) or 0) + 1
        hist = _STATS.get("exceptions_by_location", {}) or {}
        hist[loc] = int(hist.get(loc, 0) or 0) + 1
        _STATS["exceptions_by_location"] = hist

    lg = logger or logging.getLogger(__name__)
    stack = traceback.format_exc()
    if not stack or stack.strip() == "NoneType: None":
        if exc is not None:
            stack = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        else:
            stack = "".join(traceback.format_stack(limit=12))

    lg.error(
        "[EXCEPTION] location=%s operation=%s recoverable=%s symbol=%s timeframe=%s extra=%s\n%s",
        loc,
        str(operation or "unknown_operation"),
        bool(recoverable),
        symbol,
        timeframe,
        dict(extra or {}),
        stack,
    )


def merge_exception_counters_into(runtime_stats: Dict[str, Any]) -> None:
    snap = snapshot_exception_counters(reset=False)
    runtime_stats["exceptions_caught_count"] = int(snap.get("exceptions_caught_count", 0) or 0)
    runtime_stats["exceptions_by_location"] = dict(snap.get("exceptions_by_location", {}) or {})

