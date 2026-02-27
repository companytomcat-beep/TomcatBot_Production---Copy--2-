"""Killzone/session classification using Tehran local time."""

from __future__ import annotations

from datetime import time
from typing import Dict, Tuple

from .timezones import TEHRAN_OFFSET_MINUTES, utc_to_tehran


def _hm(h: int, m: int) -> time:
    return time(hour=h, minute=m)


_RANGES: Dict[str, Tuple[time, time]] = {
    "ASIA": (_hm(3, 30), _hm(9, 0)),
    "LONDON": (_hm(11, 30), _hm(16, 0)),
    "PRE_NY": (_hm(16, 30), _hm(18, 0)),
    "NY": (_hm(18, 0), _hm(20, 30)),
}


def _in_half_open(t: time, start: time, end: time) -> bool:
    return (t >= start) and (t < end)


def classify_killzone(ts_utc: int, *, offset_minutes: int = TEHRAN_OFFSET_MINUTES) -> str:
    local_t = utc_to_tehran(int(ts_utc), offset_minutes=offset_minutes).timetz().replace(tzinfo=None)
    for name, (start, end) in _RANGES.items():
        if _in_half_open(local_t, start, end):
            return name
    return "NONE"


def is_in_asia_range(ts_utc: int, *, offset_minutes: int = TEHRAN_OFFSET_MINUTES) -> bool:
    return classify_killzone(ts_utc, offset_minutes=offset_minutes) == "ASIA"

