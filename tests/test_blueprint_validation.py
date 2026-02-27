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
    seq = _candles(1700000000, 900, 7)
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
