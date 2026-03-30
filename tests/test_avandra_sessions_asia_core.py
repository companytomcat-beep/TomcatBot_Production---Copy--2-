from __future__ import annotations

from datetime import datetime, timedelta, timezone

from core.avandra_v9.asia_core import compute_asia_liquidity_core
from core.avandra_v9.models import Candle
from core.avandra_v9.sessions import classify_killzone


TEHRAN = timezone(timedelta(minutes=210))


def _ts_tehran(y: int, m: int, d: int, hh: int, mm: int) -> int:
    local = datetime(y, m, d, hh, mm, tzinfo=TEHRAN)
    return int(local.astimezone(timezone.utc).timestamp())


def test_killzone_classification_tehran_fixed():
    assert classify_killzone(_ts_tehran(2026, 2, 26, 16, 45)) == "PRE_NY"
    assert classify_killzone(_ts_tehran(2026, 2, 26, 12, 0)) == "LONDON"
    assert classify_killzone(_ts_tehran(2026, 2, 26, 19, 0)) == "NY"
    assert classify_killzone(_ts_tehran(2026, 2, 26, 10, 0)) == "NONE"


def test_asia_core_percentiles_are_deterministic():
    candles = []
    # Asia window candles for one Tehran day: 03:30 -> 05:45
    closes = [1.0 + (0.1 * i) for i in range(10)]
    for i, close in enumerate(closes):
        hh = 3 + ((30 + 15 * i) // 60)
        mm = (30 + 15 * i) % 60
        ts = _ts_tehran(2026, 2, 26, hh, mm)
        candles.append(
            Candle(
                timestamp=ts,
                open=close - 0.02,
                high=close + 0.05,
                low=close - 0.05,
                close=close,
                volume=100 + i,
                delta=float(i),
            )
        )
    # Add one later candle same day to anchor "current day".
    candles.append(
        Candle(
            timestamp=_ts_tehran(2026, 2, 26, 18, 15),
            open=2.0,
            high=2.1,
            low=1.9,
            close=2.0,
            volume=200.0,
            delta=0.0,
        )
    )

    out = compute_asia_liquidity_core(candles, min_candles=8)
    assert out["ok"] is True
    # Linear interpolation percentile on [1.0..1.9] with n=10.
    assert abs(float(out["core_low"]) - 1.135) < 1e-9
    assert abs(float(out["core_high"]) - 1.765) < 1e-9
    assert abs(float(out["core_mid"]) - ((1.135 + 1.765) / 2.0)) < 1e-9


def test_asia_core_falls_back_to_previous_completed_day_when_current_day_is_not_ready():
    candles = []
    closes_prev = [1.0 + (0.1 * i) for i in range(10)]
    for i, close in enumerate(closes_prev):
        hh = 3 + ((30 + 15 * i) // 60)
        mm = (30 + 15 * i) % 60
        candles.append(
            Candle(
                timestamp=_ts_tehran(2026, 2, 26, hh, mm),
                open=close - 0.02,
                high=close + 0.05,
                low=close - 0.05,
                close=close,
                volume=100 + i,
                delta=float(i),
            )
        )
    # Early next Tehran day before the Asia window has enough candles.
    candles.append(
        Candle(
            timestamp=_ts_tehran(2026, 2, 27, 0, 45),
            open=2.0,
            high=2.1,
            low=1.9,
            close=2.0,
            volume=200.0,
            delta=0.0,
        )
    )

    out = compute_asia_liquidity_core(candles, min_candles=8)

    assert out["ok"] is True
    assert out["day_tehran"] == "2026-02-26"
    assert abs(float(out["core_low"]) - 1.135) < 1e-9
    assert abs(float(out["core_high"]) - 1.765) < 1e-9
