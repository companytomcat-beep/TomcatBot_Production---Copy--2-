"""Console-only color helpers for signal event logging."""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, Optional

ANSI_GREEN = "\x1b[32m"
ANSI_RED = "\x1b[31m"
ANSI_RESET = "\x1b[0m"
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

_COLOR_INSTALL_DONE = False


def format_buy(msg: str) -> str:
    return f"{ANSI_GREEN}{msg}{ANSI_RESET}"


def format_sell(msg: str) -> str:
    return f"{ANSI_RED}{msg}{ANSI_RESET}"


def format_neutral(msg: str) -> str:
    return str(msg)


def strip_ansi(msg: str) -> str:
    return _ANSI_RE.sub("", str(msg))


def level_from_name(level_name: Any, default: int = logging.DEBUG) -> int:
    try:
        raw = str(level_name or "").strip().upper()
        if not raw:
            return int(default)
        return int(getattr(logging, raw, int(default)))
    except Exception:
        return int(default)


def _normalize_direction(direction: Any) -> str:
    raw = str(direction or "").strip().upper()
    if raw.startswith("B"):
        return "BUY"
    if raw.startswith("S"):
        return "SELL"
    return "NEUTRAL"


class SignalConsoleFormatter(logging.Formatter):
    """Apply direction-based colors for console output only."""

    def __init__(self, *args: Any, enable_color: bool = True, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.enable_color = bool(enable_color)

    def format(self, record: logging.LogRecord) -> str:
        rendered = super().format(record)
        if not self.enable_color:
            return strip_ansi(rendered)
        direction = _normalize_direction(getattr(record, "signal_direction", None))
        if direction == "BUY":
            return format_buy(rendered)
        if direction == "SELL":
            return format_sell(rendered)
        return rendered


class PlainFormatter(logging.Formatter):
    """Formatter that strips ANSI codes (for file handlers/tests)."""

    def format(self, record: logging.LogRecord) -> str:
        return strip_ansi(super().format(record))


def install_signal_console_coloring() -> None:
    """Patch console handlers to colorize records carrying signal_direction."""
    global _COLOR_INSTALL_DONE
    if _COLOR_INSTALL_DONE:
        return

    root = logging.getLogger()
    changed = False
    for handler in root.handlers:
        # StreamHandler also matches FileHandler; keep file handlers plain.
        if isinstance(handler, logging.FileHandler):
            continue
        if isinstance(handler, logging.StreamHandler):
            fmt = "[%(asctime)s] %(levelname)s: %(message)s"
            datefmt = None
            try:
                if handler.formatter is not None:
                    fmt = getattr(handler.formatter, "_fmt", fmt) or fmt
                    datefmt = getattr(handler.formatter, "datefmt", None)
            except Exception:
                pass
            handler.setFormatter(SignalConsoleFormatter(fmt=fmt, datefmt=datefmt, enable_color=True))
            changed = True
    if changed:
        _COLOR_INSTALL_DONE = True


def emit_signal_event(
    logger: Optional[logging.Logger],
    *,
    level: int,
    event: str,
    symbol: Any,
    direction: Any,
    message: str,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    """Emit structured signal event logs without injecting ANSI into message body."""
    lg = logger or logging.getLogger(__name__)
    payload: Dict[str, Any] = {
        "signal_event": str(event or "").upper() or "SIGNAL_EVENT",
        "signal_symbol": str(symbol or "").upper(),
        "signal_direction": _normalize_direction(direction),
    }
    if isinstance(extra, dict):
        payload.update(extra)
    lg.log(int(level), str(message), extra=payload)

