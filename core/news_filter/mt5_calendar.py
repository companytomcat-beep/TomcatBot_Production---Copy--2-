"""MT5 economic calendar news filter (replaces HTTP calendar)."""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from core import config_loader

logger = logging.getLogger(__name__)

NEWS_FILTER_REASON_DISABLED = "NEWS_FILTER_DISABLED"
NEWS_FILTER_REASON_UNAVAILABLE_ALLOW = "UNAVAILABLE_ALLOW_MODE"
NEWS_FILTER_REASON_UNAVAILABLE_BLOCK = "UNAVAILABLE_BLOCK_MODE"
NEWS_FILTER_REASON_HIGH_IMPACT = "HIGH_IMPACT_EVENT"
NEWS_FILTER_REASON_CLEAR = "NO_HIGH_IMPACT_EVENT"

_CACHE_LOCK = threading.RLock()
_CACHE: Dict[str, Any] = {
    "events": [],
    "unavailable": False,
    "error": None,
    "fetched_at": None,
    "window_minutes": 0,
}
_BG_THREAD: Optional[threading.Thread] = None
_BG_STOP = threading.Event()


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _load_cache_config() -> Dict[str, Any]:
    ttl_seconds = 1800
    background_refresh = True
    refresh_interval_seconds = 900
    prefetch_window_minutes = 120
    try:
        cfg = config_loader.config.load() or {}
        strategy_cfg = cfg.get("strategy", {}) if isinstance(cfg, dict) else {}
        ttl_seconds = int(strategy_cfg.get("news_cache_ttl_seconds", ttl_seconds))
        background_refresh = bool(strategy_cfg.get("news_cache_background_refresh", background_refresh))
        refresh_interval_seconds = int(
            strategy_cfg.get("news_cache_refresh_interval_seconds", refresh_interval_seconds)
        )
        prefetch_window_minutes = int(
            strategy_cfg.get("news_cache_prefetch_window_minutes", prefetch_window_minutes)
        )
    except Exception:
        pass
    return {
        "ttl_seconds": max(60, ttl_seconds),
        "background_refresh": background_refresh,
        "refresh_interval_seconds": max(60, refresh_interval_seconds),
        "prefetch_window_minutes": max(30, prefetch_window_minutes),
    }


def _symbol_currencies(symbol: str) -> List[str]:
    sym = (symbol or "").upper()
    if len(sym) >= 6:
        return [sym[0:3], sym[3:6]]
    return []


def _coerce_event_time(raw_ts: Any) -> Optional[datetime]:
    if raw_ts is None:
        return None
    if isinstance(raw_ts, datetime):
        dt = raw_ts
    else:
        try:
            ts = int(raw_ts)
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
        except Exception:
            try:
                text = str(raw_ts).strip()
                if text.endswith("Z"):
                    text = text[:-1] + "+00:00"
                dt = datetime.fromisoformat(text)
            except Exception:
                return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _normalize_impact(raw: Any) -> str:
    if raw is None:
        return ""
    try:
        val = int(raw)
        if val >= 3:
            return "high"
        if val == 2:
            return "moderate"
        if val == 1:
            return "low"
    except Exception:
        pass
    text = str(raw).strip().lower()
    if "high" in text or "red" in text:
        return "high"
    return text


def _normalize_event(row: Any) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    try:
        if hasattr(row, "_asdict"):
            data = row._asdict()
        elif isinstance(row, dict):
            data = dict(row)
        else:
            data = {
                "time": getattr(row, "time", None),
                "country": getattr(row, "country", None) or getattr(row, "currency", None),
                "name": getattr(row, "name", None) or getattr(row, "event", None),
                "importance": getattr(row, "importance", None),
            }
    except Exception:
        return None

    ev_time = _coerce_event_time(data.get("time"))
    if ev_time is None:
        return None
    country = str(data.get("country") or data.get("currency") or "").strip().upper()
    currencies: List[str] = []
    if country:
        currencies.append(country)
    impact = _normalize_impact(data.get("importance"))
    return {
        "time": ev_time,
        "impact": impact,
        "currencies": currencies,
        "title": str(data.get("name") or data.get("event") or ""),
    }


def _fetch_mt5_events(start: datetime, end: datetime) -> Dict[str, Any]:
    out: Dict[str, Any] = {"events": [], "unavailable": False, "error": None}
    try:
        import MetaTrader5 as mt5  # type: ignore
    except Exception as exc:
        out["unavailable"] = True
        out["error"] = f"mt5_import_failed:{exc}"
        return out

    if not bool(getattr(mt5, "initialize", lambda: False)()):
        # Terminal may already be initialized by data engine.
        pass

    try:
        rows = mt5.calendar_get(start, end)
    except Exception as exc:
        out["unavailable"] = True
        out["error"] = f"calendar_get_failed:{exc}"
        return out

    events: List[Dict[str, Any]] = []
    if rows:
        for row in rows:
            ev = _normalize_event(row)
            if ev is not None:
                events.append(ev)
    out["events"] = events
    return out


def _store_cache(status: Dict[str, Any], *, window_minutes: int) -> Dict[str, Any]:
    with _CACHE_LOCK:
        _CACHE["events"] = list(status.get("events") or [])
        _CACHE["unavailable"] = bool(status.get("unavailable", False))
        _CACHE["error"] = status.get("error")
        _CACHE["fetched_at"] = _now_utc()
        _CACHE["window_minutes"] = int(window_minutes)
    return dict(_CACHE)


def _refresh_cache(window_minutes: int) -> Dict[str, Any]:
    now = _now_utc()
    start = now - timedelta(minutes=max(30, int(window_minutes)))
    end = now + timedelta(minutes=max(30, int(window_minutes)))
    status = _fetch_mt5_events(start, end)
    return _store_cache(status, window_minutes=window_minutes)


def _get_cached_news(*, window_minutes: int) -> Dict[str, Any]:
    cfg = _load_cache_config()
    ttl = float(cfg["ttl_seconds"])
    req_window = max(1, int(window_minutes))
    now = _now_utc()
    with _CACHE_LOCK:
        cached = dict(_CACHE)
    fetched_at = cached.get("fetched_at")
    age = None
    if isinstance(fetched_at, datetime):
        age = max(0.0, (now - fetched_at).total_seconds())
    is_valid = bool(
        fetched_at is not None
        and age is not None
        and age <= ttl
        and int(cached.get("window_minutes") or 0) >= req_window
        and not bool(cached.get("unavailable", False))
    )
    if is_valid:
        return {
            "events": list(cached.get("events") or []),
            "unavailable": False,
            "error": cached.get("error"),
            "cache_hit": True,
            "cache_miss": False,
            "fetch_failure": False,
            "cache_age_seconds": age,
            "cache_ttl_seconds": ttl,
        }
    refreshed = _refresh_cache(max(req_window, int(cfg["prefetch_window_minutes"])))
    return {
        "events": list(refreshed.get("events") or []),
        "unavailable": bool(refreshed.get("unavailable", False)),
        "error": refreshed.get("error"),
        "cache_hit": False,
        "cache_miss": True,
        "fetch_failure": bool(refreshed.get("unavailable", False)),
        "cache_age_seconds": 0.0,
        "cache_ttl_seconds": ttl,
    }


def _bg_loop() -> None:
    while not _BG_STOP.is_set():
        cfg = _load_cache_config()
        if not cfg.get("background_refresh", True):
            _BG_STOP.wait(timeout=float(cfg["refresh_interval_seconds"]))
            continue
        try:
            _refresh_cache(int(cfg["prefetch_window_minutes"]))
        except Exception:
            logger.exception("news cache background refresh failed")
        _BG_STOP.wait(timeout=float(cfg["refresh_interval_seconds"]))


def start_background_refresh() -> None:
    global _BG_THREAD
    if _BG_THREAD is not None and _BG_THREAD.is_alive():
        return
    _BG_STOP.clear()
    _BG_THREAD = threading.Thread(target=_bg_loop, name="mt5-news-cache", daemon=True)
    _BG_THREAD.start()


def stop_background_refresh() -> None:
    _BG_STOP.set()
    global _BG_THREAD
    th = _BG_THREAD
    if th is not None and th.is_alive():
        th.join(timeout=2.0)
    _BG_THREAD = None


def evaluate_news_filter(
    symbol: str,
    window_minutes: int = 30,
    *,
    enabled: bool = True,
    fail_mode: str = "ALLOW",
    at_time: Optional[datetime] = None,
) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "blocked": False,
        "unavailable": False,
        "reason": NEWS_FILTER_REASON_CLEAR,
        "fail_mode": str(fail_mode or "ALLOW").strip().upper(),
        "enabled": bool(enabled),
        "window_minutes": int(window_minutes),
        "cache_hit": False,
        "cache_miss": False,
        "fetch_failure": False,
        "cache_age_seconds": None,
        "cache_ttl_seconds": None,
    }
    if not enabled:
        result["reason"] = NEWS_FILTER_REASON_DISABLED
        return result
    if result["fail_mode"] not in ("ALLOW", "BLOCK"):
        result["fail_mode"] = "ALLOW"

    cached = _get_cached_news(window_minutes=int(window_minutes))
    result["cache_hit"] = bool(cached.get("cache_hit", False))
    result["cache_miss"] = bool(cached.get("cache_miss", False))
    result["fetch_failure"] = bool(cached.get("fetch_failure", False))
    result["cache_age_seconds"] = cached.get("cache_age_seconds")
    result["cache_ttl_seconds"] = cached.get("cache_ttl_seconds")
    result["unavailable"] = bool(cached.get("unavailable", False))

    if result["unavailable"]:
        if result["fail_mode"] == "BLOCK":
            result["blocked"] = True
            result["reason"] = NEWS_FILTER_REASON_UNAVAILABLE_BLOCK
        else:
            result["blocked"] = False
            result["reason"] = NEWS_FILTER_REASON_UNAVAILABLE_ALLOW
        return result

    now = at_time if isinstance(at_time, datetime) else _now_utc()
    start = now - timedelta(minutes=int(window_minutes))
    end = now + timedelta(minutes=int(window_minutes))
    sym_currencies = _symbol_currencies(symbol)

    for ev in list(cached.get("events") or []):
        ev_time = ev.get("time")
        if not isinstance(ev_time, datetime):
            ev_time = _coerce_event_time(ev_time)
        if ev_time is None or not (start <= ev_time <= end):
            continue
        if _normalize_impact(ev.get("impact")) != "high":
            continue
        ev_curs = [str(c).upper() for c in (ev.get("currencies") or [])]
        if any(c in ev_curs for c in sym_currencies) or "USD" in ev_curs:
            result["blocked"] = True
            result["reason"] = NEWS_FILTER_REASON_HIGH_IMPACT
            return result

    result["blocked"] = False
    result["reason"] = NEWS_FILTER_REASON_CLEAR
    return result


def preload_events(start: datetime, end: datetime) -> List[Dict[str, Any]]:
    """Load calendar events for backtest range (single fetch)."""
    status = _fetch_mt5_events(start, end)
    _store_cache(status, window_minutes=int(max(30, (end - start).total_seconds() // 60)))
    return list(status.get("events") or [])


def build_news_block_index(
    events: List[Dict[str, Any]],
    *,
    timeline: List[datetime],
    window_minutes: int,
) -> Dict[datetime, bool]:
    """Map bar_time -> blocked if high-impact event in +/- window."""
    win = timedelta(minutes=max(1, int(window_minutes)))
    high_events: List[datetime] = []
    for ev in events or []:
        if _normalize_impact(ev.get("impact")) != "high":
            continue
        t = ev.get("time")
        if isinstance(t, datetime):
            high_events.append(t)
    out: Dict[datetime, bool] = {}
    for bt in timeline:
        blocked = False
        for ev_t in high_events:
            if (ev_t - win) <= bt <= (ev_t + win):
                blocked = True
                break
        out[bt] = blocked
    return out
