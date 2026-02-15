from core.economic_calendar import (
    NEWS_FILTER_REASON_DISABLED,
    NEWS_FILTER_REASON_UNAVAILABLE_ALLOW,
    NEWS_FILTER_REASON_UNAVAILABLE_BLOCK,
    evaluate_news_filter,
)


def test_news_filter_unavailable_allow_mode(monkeypatch):
    monkeypatch.delenv("ECONOMY_CALENDAR_URL", raising=False)
    out = evaluate_news_filter(
        symbol="EURUSD",
        window_minutes=30,
        enabled=True,
        fail_mode="ALLOW",
    )
    assert out["unavailable"] is True
    assert out["blocked"] is False
    assert out["reason"] == NEWS_FILTER_REASON_UNAVAILABLE_ALLOW


def test_news_filter_unavailable_block_mode(monkeypatch):
    monkeypatch.delenv("ECONOMY_CALENDAR_URL", raising=False)
    out = evaluate_news_filter(
        symbol="EURUSD",
        window_minutes=30,
        enabled=True,
        fail_mode="BLOCK",
    )
    assert out["unavailable"] is True
    assert out["blocked"] is True
    assert out["reason"] == NEWS_FILTER_REASON_UNAVAILABLE_BLOCK


def test_news_filter_disabled_skips_blocking(monkeypatch):
    monkeypatch.delenv("ECONOMY_CALENDAR_URL", raising=False)
    out = evaluate_news_filter(
        symbol="EURUSD",
        window_minutes=30,
        enabled=False,
        fail_mode="BLOCK",
    )
    assert out["unavailable"] is False
    assert out["blocked"] is False
    assert out["reason"] == NEWS_FILTER_REASON_DISABLED
