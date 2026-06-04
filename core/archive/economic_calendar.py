import os
import logging
import threading
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional

import requests

from core import config_loader

logger = logging.getLogger(__name__)

NEWS_FILTER_REASON_DISABLED = "NEWS_FILTER_DISABLED"
NEWS_FILTER_REASON_UNAVAILABLE_ALLOW = "UNAVAILABLE_ALLOW_MODE"
NEWS_FILTER_REASON_UNAVAILABLE_BLOCK = "UNAVAILABLE_BLOCK_MODE"
NEWS_FILTER_REASON_HIGH_IMPACT = "HIGH_IMPACT_EVENT"
NEWS_FILTER_REASON_CLEAR = "NO_HIGH_IMPACT_EVENT"

_NEWS_CACHE_LOCK = threading.RLock()
_NEWS_CACHE: Dict[str, Any] = {
    "events": [],
    "unavailable": False,
    "error": None,
    "fetched_at": None,
    "window_minutes": 0,
    "url": None,
}
_NEWS_CACHE_THREAD: Optional[threading.Thread] = None
_NEWS_CACHE_STOP = threading.Event()


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _coerce_event_time(raw_ts: Any) -> Optional[datetime]:
    if raw_ts is None:
        return None
    if isinstance(raw_ts, datetime):
        dt = raw_ts
    else:
        ts = str(raw_ts).strip()
        if not ts:
            return None
        try:
            if ts.endswith("Z"):
                ts = ts[:-1] + "+00:00"
            dt = datetime.fromisoformat(ts)
        except Exception:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _current_calendar_url() -> Optional[str]:
    try:
        raw = os.getenv("ECONOMY_CALENDAR_URL")
        if raw is None:
            return None
        out = str(raw).strip()
        return out if out else None
    except Exception:
        return None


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
        refresh_interval_seconds = int(strategy_cfg.get("news_cache_refresh_interval_seconds", refresh_interval_seconds))
        prefetch_window_minutes = int(strategy_cfg.get("news_cache_prefetch_window_minutes", prefetch_window_minutes))
    except Exception:
        pass

    ttl_seconds = max(30, min(86400, int(ttl_seconds)))
    refresh_interval_seconds = max(15, min(ttl_seconds, int(refresh_interval_seconds)))
    prefetch_window_minutes = max(30, min(360, int(prefetch_window_minutes)))

    return {
        "ttl_seconds": ttl_seconds,
        "background_refresh": background_refresh,
        "refresh_interval_seconds": refresh_interval_seconds,
        "prefetch_window_minutes": prefetch_window_minutes,
    }


def _fetch_events_with_status(start: datetime, end: datetime) -> Dict[str, Any]:
    """Fetch events and return availability status for explicit fail-mode handling."""
    out = {"events": [], "unavailable": False, "error": None, "url_present": False}
    url = _current_calendar_url()
    if not url:
        out["unavailable"] = True
        out["error"] = "missing_calendar_url"
        return out
    out["url_present"] = True
    try:
        params = {"from": start.isoformat(), "to": end.isoformat()}
        r = requests.get(url, params=params, timeout=10)
        r.raise_for_status()
        data = r.json()
        events = []
        for ev in data:
            try:
                ts = ev.get("timestamp") or ev.get("time") or ev.get("date")
                ev_time = _coerce_event_time(ts)
                if ev_time is None:
                    continue
                impact = (ev.get("impact") or ev.get("importance") or "").lower()
                title = ev.get("title") or ev.get("event") or ""
                currencies = ev.get("currencies") or ev.get("currency") or ev.get("curr") or ""
                if isinstance(currencies, str):
                    currencies = [c.strip().upper() for c in currencies.replace("/", ",").split(",") if c.strip()]
                events.append(
                    {
                        "time": ev_time,
                        "impact": impact,
                        "currencies": currencies,
                        "title": title,
                    }
                )
            except Exception:
                continue
        out["events"] = events
        return out
    except Exception:
        logger.exception("Failed to fetch economic calendar from %s", url)
        out["unavailable"] = True
        out["error"] = "fetch_failed"
        return out


def _store_cache(status: Dict[str, Any], *, window_minutes: int, url: Optional[str]) -> Dict[str, Any]:
    now = _now_utc()
    snap = {
        "events": list(status.get("events") or []),
        "unavailable": bool(status.get("unavailable", False)),
        "error": status.get("error"),
        "fetched_at": now,
        "window_minutes": int(max(1, window_minutes)),
        "url": url,
    }
    with _NEWS_CACHE_LOCK:
        _NEWS_CACHE.update(snap)
    return snap


def _refresh_cache(window_minutes: int) -> Dict[str, Any]:
    now = _now_utc()
    start = now - timedelta(minutes=int(window_minutes))
    end = now + timedelta(minutes=int(window_minutes))
    status = _fetch_events_with_status(start, end)
    return _store_cache(status, window_minutes=window_minutes, url=_current_calendar_url())


def _ensure_background_refresh(window_minutes: int, cache_cfg: Dict[str, Any]) -> None:
    global _NEWS_CACHE_THREAD
    if not bool(cache_cfg.get("background_refresh", True)):
        return
    url = _current_calendar_url()
    if not url:
        return
    with _NEWS_CACHE_LOCK:
        alive = _NEWS_CACHE_THREAD is not None and _NEWS_CACHE_THREAD.is_alive()
        if alive:
            return
        _NEWS_CACHE_STOP.clear()

        refresh_interval = int(cache_cfg.get("refresh_interval_seconds", 900))
        refresh_window = max(int(window_minutes), int(cache_cfg.get("prefetch_window_minutes", 120)))

        def _worker() -> None:
            while not _NEWS_CACHE_STOP.wait(refresh_interval):
                try:
                    _refresh_cache(refresh_window)
                except Exception:
                    logger.exception("News cache background refresh failed")

        _NEWS_CACHE_THREAD = threading.Thread(
            target=_worker,
            name="news-cache-refresh",
            daemon=True,
        )
        _NEWS_CACHE_THREAD.start()


def _get_cached_news(window_minutes: int) -> Dict[str, Any]:
    req_window = max(1, int(window_minutes))
    cfg = _load_cache_config()
    ttl = int(cfg.get("ttl_seconds", 1800))
    now = _now_utc()
    url = _current_calendar_url()

    with _NEWS_CACHE_LOCK:
        cached = dict(_NEWS_CACHE)
    fetched_at = cached.get("fetched_at")
    age = None
    if isinstance(fetched_at, datetime):
        try:
            age = max(0.0, (now - fetched_at).total_seconds())
        except Exception:
            age = None
    cached_window = int(cached.get("window_minutes") or 0)
    url_match = cached.get("url") == url
    is_valid = bool(
        fetched_at is not None
        and age is not None
        and age <= float(ttl)
        and cached_window >= req_window
        and url_match
    )
    if is_valid:
        _ensure_background_refresh(req_window, cfg)
        return {
            "events": list(cached.get("events") or []),
            "unavailable": bool(cached.get("unavailable", False)),
            "error": cached.get("error"),
            "cache_hit": True,
            "cache_miss": False,
            "fetch_failure": False,
            "cache_age_seconds": age,
            "cache_ttl_seconds": ttl,
        }

    fetch_window = max(req_window, int(cfg.get("prefetch_window_minutes", req_window)))
    refreshed = _refresh_cache(fetch_window)
    _ensure_background_refresh(fetch_window, cfg)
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


def fetch_events(start: datetime, end: datetime) -> List[Dict[str, Any]]:
    status = _fetch_events_with_status(start, end)
    return list(status.get("events") or [])


def evaluate_news_filter(
    symbol: str,
    window_minutes: int = 30,
    *,
    enabled: bool = True,
    fail_mode: str = "ALLOW",
) -> Dict[str, Any]:
    """Evaluate news filter with explicit fail-mode behavior."""
    result = {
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
    if not bool(enabled):
        result["reason"] = NEWS_FILTER_REASON_DISABLED
        return result

    if result["fail_mode"] not in ("ALLOW", "BLOCK"):
        result["fail_mode"] = "ALLOW"

    try:
        cached = _get_cached_news(window_minutes=int(window_minutes))
    except Exception:
        logger.exception("Failed obtaining news cache snapshot")
        cached = {
            "events": [],
            "unavailable": True,
            "error": "cache_exception",
            "cache_hit": False,
            "cache_miss": True,
            "fetch_failure": True,
            "cache_age_seconds": None,
            "cache_ttl_seconds": None,
        }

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
            logger.warning(
                "News filter unavailable for %s; fail_mode=BLOCK -> blocking entries (window=%s min)",
                symbol,
                result["window_minutes"],
            )
        else:
            result["blocked"] = False
            result["reason"] = NEWS_FILTER_REASON_UNAVAILABLE_ALLOW
            logger.warning(
                "News filter unavailable for %s; fail_mode=ALLOW -> proceeding without filter (window=%s min)",
                symbol,
                result["window_minutes"],
            )
        return result

    now = _now_utc()
    start = now - timedelta(minutes=int(window_minutes))
    end = now + timedelta(minutes=int(window_minutes))
    symbol = (symbol or "").upper()
    sym_currencies = []
    if len(symbol) >= 6:
        sym_currencies = [symbol[0:3], symbol[3:6]]

    events = list(cached.get("events") or [])
    for ev in events:
        ev_time = _coerce_event_time(ev.get("time"))
        if ev_time is None:
            continue
        if not (start <= ev_time <= end):
            continue
        imp = str(ev.get("impact", "")).lower()
        if "high" in imp or "red" in imp:
            ev_curs = ev.get("currencies") or []
            if any(c in ev_curs for c in sym_currencies) or "USD" in ev_curs:
                result["blocked"] = True
                result["reason"] = NEWS_FILTER_REASON_HIGH_IMPACT
                return result

    result["blocked"] = False
    result["reason"] = NEWS_FILTER_REASON_CLEAR
    return result


def is_high_impact_within(symbol: str, window_minutes: int = 30) -> bool:
    """Return True if there is a high-impact event for `symbol` or USD within +/- window."""
    try:
        status = evaluate_news_filter(
            symbol=symbol,
            window_minutes=window_minutes,
            enabled=True,
            fail_mode="ALLOW",
        )
        return bool(status.get("blocked")) and str(status.get("reason")) == NEWS_FILTER_REASON_HIGH_IMPACT
    except Exception:
        logger.exception("economic calendar check failed")
        return False


def is_trading_blackout(symbol: str, pre_minutes: int = 30, post_minutes: int = 30) -> bool:
    """Return True if trading should be paused for `symbol` due to nearby high-impact event."""
    try:
        now = _now_utc()
        start = now - timedelta(minutes=pre_minutes)
        end = now + timedelta(minutes=post_minutes)
        events = fetch_events(start, end)
        if not events:
            return False
        symbol = (symbol or "").upper()
        sym_currencies = []
        if len(symbol) >= 6:
            sym_currencies = [symbol[0:3], symbol[3:6]]

        for ev in events:
            imp = str(ev.get("impact", "")).lower()
            if "high" in imp or "red" in imp:
                ev_curs = ev.get("currencies") or []
                if any(c in ev_curs for c in sym_currencies) or "USD" in ev_curs:
                    logger.info(
                        "Blackout: high-impact event %s affecting %s detected at %s",
                        ev.get("title"),
                        ev_curs,
                        ev.get("time"),
                    )
                    return True
        return False
    except Exception:
        logger.exception("trading blackout check failed")
        return False
