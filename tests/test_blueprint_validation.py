from datetime import datetime, timezone

import pytest

from core.strategy_blueprint.contracts import Candle, DataBundle, DataBundleMeta
from core.strategy_blueprint.validation import sanitize_data_bundle, validate_data_bundle


def _candles(start_ts: int, step: int, n: int):
    out = []
    px = 1.0
    for i in range(n):
        out.append(
            Candle(
                ts_utc=start_ts + (i * step),
                open=px,
                high=px + 0.1,
                low=px - 0.1,
                close=px + 0.02,
                volume=100 + i,
            )
        )
        px += 0.01
    return out


def test_validation_drops_last_unclosed():
    m15 = _candles(1700000000, 900, 6)
    meta = DataBundleMeta(tick_size=0.0001, exclude_last_unclosed=True)
    bundle = DataBundle(asset="EURUSD", timeframes={"M15": m15}, meta=meta)
    cleaned = sanitize_data_bundle(bundle, analysis_window_bars=5)
    assert len(cleaned.timeframes["M15"]) == 5


def test_validation_detects_non_monotonic():
    seq = _candles(1700000000, 900, 5)
    seq[3] = Candle(ts_utc=seq[2].ts_utc, open=1, high=1, low=1, close=1, volume=1)
    bundle = DataBundle(
        asset="EURUSD",
        timeframes={"M15": seq},
        meta=DataBundleMeta(tick_size=0.0001, exclude_last_unclosed=False),
    )
    with pytest.raises(ValueError, match="Non-ascending"):
        validate_data_bundle(bundle)


def test_validation_detects_tail_gap():
    start_ts = int(datetime(2026, 2, 25, 10, 0, tzinfo=timezone.utc).timestamp())
    seq = _candles(start_ts, 900, 7)
    # Inject gap inside tail analysis window.
    seq[-2] = Candle(ts_utc=seq[-3].ts_utc + (900 * 2), open=1, high=1, low=1, close=1, volume=1)
    seq[-1] = Candle(ts_utc=seq[-2].ts_utc + 900, open=1, high=1, low=1, close=1, volume=1)
    bundle = DataBundle(
        asset="EURUSD",
        timeframes={"M15": seq},
        meta=DataBundleMeta(tick_size=0.0001, exclude_last_unclosed=False),
    )
    with pytest.raises(ValueError, match="Gap/step mismatch"):
        validate_data_bundle(bundle, analysis_window_bars=6)


def test_validation_allows_weekend_market_closure_gap():
    fri = int(datetime(2026, 2, 20, 0, 0, tzinfo=timezone.utc).timestamp())
    mon = int(datetime(2026, 2, 23, 0, 0, tzinfo=timezone.utc).timestamp())
    tue = int(datetime(2026, 2, 24, 0, 0, tzinfo=timezone.utc).timestamp())
    seq = [
        Candle(ts_utc=fri, open=1.0, high=1.1, low=0.9, close=1.02, volume=100),
        Candle(ts_utc=mon, open=1.02, high=1.12, low=0.92, close=1.03, volume=120),
        Candle(ts_utc=tue, open=1.03, high=1.13, low=0.93, close=1.04, volume=130),
    ]
    bundle = DataBundle(
        asset="EURUSD",
        timeframes={"D1": seq},
        meta=DataBundleMeta(tick_size=0.0001, exclude_last_unclosed=False),
    )
    validate_data_bundle(bundle, analysis_window_bars=3)


def test_validation_allows_h1_weekly_market_reopen_gap():
    fri_late = int(datetime(2026, 2, 20, 23, 0, tzinfo=timezone.utc).timestamp())
    mon_early = int(datetime(2026, 2, 23, 1, 0, tzinfo=timezone.utc).timestamp())
    mon_later = int(datetime(2026, 2, 23, 2, 0, tzinfo=timezone.utc).timestamp())
    seq = [
        Candle(ts_utc=fri_late, open=2900.0, high=2902.0, low=2898.0, close=2901.0, volume=100),
        Candle(ts_utc=mon_early, open=2901.0, high=2903.0, low=2899.0, close=2902.0, volume=120),
        Candle(ts_utc=mon_later, open=2902.0, high=2904.0, low=2900.0, close=2903.0, volume=130),
    ]
    bundle = DataBundle(
        asset="XAUUSD",
        timeframes={"H1": seq},
        meta=DataBundleMeta(tick_size=0.01, exclude_last_unclosed=False),
    )
    validate_data_bundle(bundle, analysis_window_bars=3)


def test_validation_allows_m15_midnight_maintenance_gap():
    t0 = int(datetime(2026, 2, 24, 23, 45, tzinfo=timezone.utc).timestamp())
    t1 = int(datetime(2026, 2, 25, 1, 0, tzinfo=timezone.utc).timestamp())
    t2 = int(datetime(2026, 2, 25, 1, 15, tzinfo=timezone.utc).timestamp())
    seq = [
        Candle(ts_utc=t0, open=2900.0, high=2902.0, low=2898.0, close=2901.0, volume=100),
        Candle(ts_utc=t1, open=2901.0, high=2903.0, low=2899.0, close=2902.0, volume=120),
        Candle(ts_utc=t2, open=2902.0, high=2904.0, low=2900.0, close=2903.0, volume=130),
    ]
    bundle = DataBundle(
        asset="XAUUSD",
        timeframes={"M15": seq},
        meta=DataBundleMeta(tick_size=0.01, exclude_last_unclosed=False),
    )
    validate_data_bundle(bundle, analysis_window_bars=3)


def test_validation_allows_m15_late_evening_to_midnight_maintenance_gap():
    t0 = int(datetime(2026, 3, 9, 22, 45, tzinfo=timezone.utc).timestamp())
    t1 = int(datetime(2026, 3, 10, 0, 0, tzinfo=timezone.utc).timestamp())
    t2 = int(datetime(2026, 3, 10, 0, 15, tzinfo=timezone.utc).timestamp())
    seq = [
        Candle(ts_utc=t0, open=2900.0, high=2902.0, low=2898.0, close=2901.0, volume=100),
        Candle(ts_utc=t1, open=2901.0, high=2903.0, low=2899.0, close=2902.0, volume=120),
        Candle(ts_utc=t2, open=2902.0, high=2904.0, low=2900.0, close=2903.0, volume=130),
    ]
    bundle = DataBundle(
        asset="XAUUSD",
        timeframes={"M15": seq},
        meta=DataBundleMeta(tick_size=0.01, exclude_last_unclosed=False),
    )
    validate_data_bundle(bundle, analysis_window_bars=3)
