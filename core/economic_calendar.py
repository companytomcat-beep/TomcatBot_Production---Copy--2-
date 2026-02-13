import os
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any
import requests

logger = logging.getLogger(__name__)

# Simple wrapper to fetch economic calendar events. If ECONOMY_CALENDAR_URL is not set,
# this module falls back to a mocked empty list so callers can be tested without an API key.

def fetch_events(start: datetime, end: datetime) -> List[Dict[str, Any]]:
    # Resolve URL at call-time so late-loaded environment (.env) is honored.
    url = os.getenv('ECONOMY_CALENDAR_URL')
    if not url:
        # no external API configured; return empty list (no blocking)
        return []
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
        return events
    except Exception:
        logger.exception('Failed to fetch economic calendar from %s', url)
        return []


def is_high_impact_within(symbol: str, window_minutes: int = 30) -> bool:
    """Return True if there is a high-impact event for `symbol` or USD within +/- window_minutes of now."""
    try:
        now = datetime.now(timezone.utc)
        start = now - timedelta(minutes=window_minutes)
        end = now + timedelta(minutes=window_minutes)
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
                    return True
        return False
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
