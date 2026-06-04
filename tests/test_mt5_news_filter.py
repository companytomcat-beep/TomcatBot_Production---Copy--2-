from datetime import datetime, timezone

from core.news_filter import evaluate_news_filter
from core.news_filter import mt5_calendar as cal


def test_evaluate_news_filter_disabled():
    out = evaluate_news_filter("EURUSD", enabled=False)
    assert out["blocked"] is False
    assert out["reason"] == cal.NEWS_FILTER_REASON_DISABLED


def test_evaluate_news_filter_high_impact_blocks(monkeypatch):
    t0 = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)

    def _fake_cache(**kwargs):
        return {
            "events": [
                {
                    "time": t0,
                    "impact": "high",
                    "currencies": ["USD"],
                    "title": "NFP",
                }
            ],
            "unavailable": False,
            "cache_hit": True,
            "cache_miss": False,
            "fetch_failure": False,
            "cache_age_seconds": 1.0,
            "cache_ttl_seconds": 1800.0,
        }

    monkeypatch.setattr(cal, "_get_cached_news", _fake_cache)
    out = evaluate_news_filter(
        "EURUSD",
        window_minutes=30,
        enabled=True,
        fail_mode="ALLOW",
        at_time=t0,
    )
    assert out["blocked"] is True
    assert out["reason"] == cal.NEWS_FILTER_REASON_HIGH_IMPACT


def test_evaluate_news_filter_unavailable_block(monkeypatch):
    def _fake_cache(**kwargs):
        return {
            "events": [],
            "unavailable": True,
            "cache_hit": False,
            "cache_miss": True,
            "fetch_failure": True,
            "cache_age_seconds": 0.0,
            "cache_ttl_seconds": 1800.0,
        }

    monkeypatch.setattr(cal, "_get_cached_news", _fake_cache)
    out = evaluate_news_filter("EURUSD", enabled=True, fail_mode="BLOCK")
    assert out["blocked"] is True
    assert out["reason"] == cal.NEWS_FILTER_REASON_UNAVAILABLE_BLOCK
