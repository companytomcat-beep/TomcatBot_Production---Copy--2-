"""Timezone helpers for AVANDRA (UTC <-> Tehran fixed offset)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone


TEHRAN_OFFSET_MINUTES = 210  # UTC+03:30 fixed


def tehran_tz(offset_minutes: int = TEHRAN_OFFSET_MINUTES) -> timezone:
    return timezone(timedelta(minutes=int(offset_minutes)))


def utc_datetime_from_ts(ts_utc: int) -> datetime:
    return datetime.fromtimestamp(int(ts_utc), tz=timezone.utc)


def utc_to_tehran(ts_utc: int, *, offset_minutes: int = TEHRAN_OFFSET_MINUTES) -> datetime:
    return utc_datetime_from_ts(ts_utc).astimezone(tehran_tz(offset_minutes))


def tehran_iso(ts_utc: int, *, offset_minutes: int = TEHRAN_OFFSET_MINUTES) -> str:
    return utc_to_tehran(ts_utc, offset_minutes=offset_minutes).isoformat()

