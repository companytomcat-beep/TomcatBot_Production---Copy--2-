import os
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any
import requests

logger = logging.getLogger(__name__)

NEWS_FILTER_REASON_DISABLED = "FILTER_DISABLED"
NEWS_FILTER_REASON_UNAVAILABLE_ALLOW = "UNAVAILABLE_ALLOW_MODE"
NEWS_FILTER_REASON_UNAVAILABLE_BLOCK = "UNAVAILABLE_BLOCK_MODE"
NEWS_FILTER_REASON_HIGH_IMPACT = "HIGH_IMPACT_EVENT"
NEWS_FILTER_REASON_CLEAR = "NO_HIGH_IMPACT_EVENT"

# Simple wrapper to fetch economic calendar events. If ECONOMY_CALENDAR_URL is not set,
# this module falls back to a mocked empty list so callers can be tested without an API key.

def _fetch_events_with_status(start: datetime, end: datetime) -> Dict[str, Any]:
    """Fetch events and return availability status for explicit fail-mode handling."""
    out = {"events": [], "unavailable": False, "error": None, "url_present": False}
    url = os.getenv('ECONOMY_CALENDAR_URL')
    if not url:
        out["unavailable"] = True
        out["error"] = "missing_calendar_url"
        return out
    out["url_present"] = True
    try:
        params = {'from': start.isoformat(), 'to': end.isoformat()}
        r = requests.get(url, params=params, timeout=10)
        r.raise_for_status()
        data = r.json()
        events = []
        for ev in data:
            try:
                ts = ev.get('timestamp') or ev.get('time') or ev.get('date')
                if not ts:
                    continue
                ev_time = datetime.fromisoformat(ts)
                impact = (ev.get('impact') or ev.get('importance') or '').lower()
                title = ev.get('title') or ev.get('event') or ''
                currencies = ev.get('currencies') or ev.get('currency') or ev.get('curr') or ''
                if isinstance(currencies, str):
                    currencies = [c.strip().upper() for c in currencies.replace('/', ',').split(',') if c.strip()]
                events.append({'time': ev_time, 'impact': impact, 'currencies': currencies, 'title': title})
            except Exception:
                continue
        out["events"] = events
        return out
    except Exception:
        logger.exception('Failed to fetch economic calendar from %s', url)
        out["unavailable"] = True
        out["error"] = "fetch_failed"
        return out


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
    """Evaluate news filter with explicit fail-mode behavior and reason codes."""
    result = {
        "blocked": False,
        "unavailable": False,
        "reason": NEWS_FILTER_REASON_CLEAR,
        "fail_mode": str(fail_mode or "ALLOW").strip().upper(),
        "enabled": bool(enabled),
        "window_minutes": int(window_minutes),
    }
    if not bool(enabled):
        result["reason"] = NEWS_FILTER_REASON_DISABLED
        return result

    try:
        now = datetime.now(timezone.utc)
        start = now - timedelta(minutes=int(window_minutes))
        end = now + timedelta(minutes=int(window_minutes))
    except Exception:
        start = datetime.now(timezone.utc) - timedelta(minutes=30)
        end = datetime.now(timezone.utc) + timedelta(minutes=30)

    status = _fetch_events_with_status(start, end)
    events = list(status.get("events") or [])
    unavailable = bool(status.get("unavailable", False))
    result["unavailable"] = unavailable
    if unavailable:
        fm = result["fail_mode"]
        if fm == "BLOCK":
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

    symbol = (symbol or '').upper()
    sym_currencies = []
    if len(symbol) >= 6:
        sym_currencies = [symbol[0:3], symbol[3:6]]
    for ev in events:
        imp = str(ev.get('impact', '')).lower()
        if 'high' in imp or 'red' in imp:
            ev_curs = ev.get('currencies') or []
            if any(c in ev_curs for c in sym_currencies) or 'USD' in ev_curs:
                result["blocked"] = True
                result["reason"] = NEWS_FILTER_REASON_HIGH_IMPACT
                return result
    result["blocked"] = False
    result["reason"] = NEWS_FILTER_REASON_CLEAR
    return result


def is_high_impact_within(symbol: str, window_minutes: int = 30) -> bool:
    """Return True if there is a high-impact event for `symbol` or USD within +/- window_minutes of now."""
    try:
        status = evaluate_news_filter(
            symbol=symbol,
            window_minutes=window_minutes,
            enabled=True,
            fail_mode="ALLOW",
        )
        return bool(status.get("blocked")) and str(status.get("reason")) == NEWS_FILTER_REASON_HIGH_IMPACT
    except Exception:
        logger.exception('economic calendar check failed')
        return False


def is_trading_blackout(symbol: str, pre_minutes: int = 30, post_minutes: int = 30) -> bool:
    """Return True if trading should be paused for `symbol` due to a nearby high-impact event.

    Checks events within [-pre_minutes, +post_minutes] around now. Considers USD events as blocking.
    """
    try:
        now = datetime.now(timezone.utc)
        start = now - timedelta(minutes=pre_minutes)
        end = now + timedelta(minutes=post_minutes)
        events = fetch_events(start, end)
        if not events:
            return False
        symbol = (symbol or '').upper()
        sym_currencies = []
        if len(symbol) >= 6:
            sym_currencies = [symbol[0:3], symbol[3:6]]

        for ev in events:
            imp = str(ev.get('impact', '')).lower()
            if 'high' in imp or 'red' in imp:
                ev_curs = ev.get('currencies') or []
                if any(c in ev_curs for c in sym_currencies) or 'USD' in ev_curs:
                    logger.info('Blackout: high-impact event %s affecting %s detected at %s', ev.get('title'), ev_curs, ev.get('time'))
                    return True
        return False
    except Exception:
        logger.exception('trading blackout check failed')
        return False
