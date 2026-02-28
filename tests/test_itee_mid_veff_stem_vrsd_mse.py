from __future__ import annotations

from core.itee.engines_mid import compute_mid
from core.itee.engines_mse import compute_mse
from core.itee.engines_stem import compute_stem
from core.itee.engines_veff import compute_veff
from core.itee.engines_vrsd import compute_vrsd
from core.itee.models import Candle, PivotPoint, StructureEvent


def _mk(ts: int, c: float) -> Candle:
    return Candle(timestamp=ts, open=c, high=c + 0.05, low=c - 0.05, close=c, volume=100.0)


def test_mid_threshold_mapping_and_interpolation():
    ema_series = [1.0 + i * 0.5 for i in range(20)]  # slope ~= 0.5
    res = compute_mid(ema_series, atr14_last=1.0, trend_context="UP")
    assert 0 <= res.score <= 20
    assert res.slope_norm > 0.49

    ema_weak = [1.0 + i * 0.3 for i in range(20)]  # slope_norm ~= 0.3
    weak = compute_mid(ema_weak, atr14_last=1.0, trend_context="UP")
    assert 20 <= weak.score <= 60

    ema_flat = [1.0 for _ in range(20)]
    flat = compute_mid(ema_flat, atr14_last=1.0, trend_context="UP")
    assert flat.score >= 60


def test_veff_divergence_full_and_partial():
    swings = [
        PivotPoint(index=5, timestamp=5000, price=10.0, kind="HIGH", strength="MAJOR"),
        PivotPoint(index=10, timestamp=10000, price=12.0, kind="HIGH", strength="MAJOR"),
    ]
    z_full = [0.0] * 20
    z_full[5] = 2.0
    z_full[10] = 0.9  # diff=1.1 -> full divergence
    full = compute_veff(z_full, swings, trend_context="UP")
    assert full.score == 100.0

    z_partial = [0.0] * 20
    z_partial[5] = 1.5
    z_partial[10] = 1.0  # diff=0.5 -> 50
    partial = compute_veff(z_partial, swings, trend_context="UP")
    assert 49.0 <= partial.score <= 51.0


def test_stem_mapping():
    assert compute_stem(close_last=103, sma_close50_last=100, atr14_last=1).score == 100.0
    assert compute_stem(close_last=101, sma_close50_last=100, atr14_last=1).score == 0.0
    mid = compute_stem(close_last=103, sma_close50_last=100, atr14_last=2).score
    assert 24.0 <= mid <= 26.0


def test_vrsd_piecewise():
    low = compute_vrsd(atr14_last=0.5, sma_atr50_last=1.0)
    assert low.score == 100.0 and low.status == "EXTREME_COMPRESSION"
    mid = compute_vrsd(atr14_last=1.0, sma_atr50_last=1.0)
    assert 49.0 <= mid.score <= 51.0 and mid.status == "NORMAL_EXPANSION"
    high = compute_vrsd(atr14_last=1.5, sma_atr50_last=1.0)
    assert high.score == 0.0


def test_mse_state_machine_outputs():
    candles = [_mk(1000 + i * 3600, 1.0 + i * 0.01) for i in range(20)]
    major = [
        PivotPoint(index=3, timestamp=candles[3].timestamp, price=1.10, kind="HIGH", strength="MAJOR"),
        PivotPoint(index=5, timestamp=candles[5].timestamp, price=0.90, kind="LOW", strength="MAJOR"),
        PivotPoint(index=8, timestamp=candles[8].timestamp, price=1.20, kind="HIGH", strength="MAJOR"),
        PivotPoint(index=11, timestamp=candles[11].timestamp, price=1.00, kind="LOW", strength="MAJOR"),
    ]
    minor = [PivotPoint(index=12, timestamp=candles[12].timestamp, price=1.03, kind="LOW", strength="MINOR")]

    bos = compute_mse(
        candles,
        major,
        minor,
        precomputed_events=[StructureEvent(index=14, timestamp=candles[14].timestamp, event_type="BOS", direction="UP")],
    )
    assert bos.score == 10.0

    fatigue = compute_mse(candles, major, minor, precomputed_events=[])
    assert fatigue.score == 40.0

    internal = compute_mse(
        candles,
        major,
        minor,
        precomputed_events=[StructureEvent(index=15, timestamp=candles[15].timestamp, event_type="INTERNAL_BREAK", direction="DOWN", major=False)],
    )
    assert internal.score == 70.0

    choch = compute_mse(
        candles,
        major,
        minor,
        precomputed_events=[StructureEvent(index=16, timestamp=candles[16].timestamp, event_type="CHOCH", direction="DOWN")],
    )
    assert choch.score == 100.0


def test_mse_uses_latest_structural_state_not_stale_choch():
    candles = [_mk(1000 + i * 3600, 1.0 + i * 0.01) for i in range(20)]
    major = [
        PivotPoint(index=3, timestamp=candles[3].timestamp, price=1.10, kind="HIGH", strength="MAJOR"),
        PivotPoint(index=5, timestamp=candles[5].timestamp, price=0.90, kind="LOW", strength="MAJOR"),
        PivotPoint(index=8, timestamp=candles[8].timestamp, price=1.20, kind="HIGH", strength="MAJOR"),
        PivotPoint(index=11, timestamp=candles[11].timestamp, price=1.00, kind="LOW", strength="MAJOR"),
    ]
    minor: list[PivotPoint] = []

    res = compute_mse(
        candles,
        major,
        minor,
        precomputed_events=[
            StructureEvent(index=12, timestamp=candles[12].timestamp, event_type="CHOCH", direction="DOWN"),
            StructureEvent(index=16, timestamp=candles[16].timestamp, event_type="BOS", direction="UP"),
        ],
    )

    assert res.score == 10.0
    assert res.status == "BOS_HEALTHY"
