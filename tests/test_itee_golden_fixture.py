from __future__ import annotations

from core.itee.engine import analyze_itee
from core.itee.models import Candle


def _build_h4_fixture(start_ts: int) -> list[Candle]:
    """Deterministic 31-candle fixture (last candle excluded by engine)."""
    closes = [
        100, 102, 104, 102, 101,
        103, 105, 107, 105, 104,
        106, 108, 110, 108, 107,
        109, 111, 113, 111, 110,
        112, 114, 115, 112, 111,
        108, 107, 106, 104, 103, 102,
    ]
    volumes = [130] * len(closes)
    volumes[17] = 170
    volumes[22] = 90

    out: list[Candle] = []
    for i, c in enumerate(closes):
        o = closes[i - 1] if i > 0 else c - 0.2
        # expansion in last section to emulate volatility regime change
        rng = 0.5 if i < 24 else 1.6
        out.append(
            Candle(
                timestamp=start_ts + i * 14400,
                open=o,
                high=c + rng,
                low=c - rng,
                close=c,
                volume=volumes[i],
            )
        )
    return out


def _build_linear_fixture(start_ts: int, step_sec: int, count: int, start_price: float, slope: float) -> list[Candle]:
    rows: list[Candle] = []
    for i in range(count):
        c = start_price + i * slope
        rows.append(
            Candle(
                timestamp=start_ts + i * step_sec,
                open=c - 0.2,
                high=c + 0.5,
                low=c - 0.5,
                close=c,
                volume=900 + i,
            )
        )
    return rows


def test_itee_golden_fixture_target_band():
    start = 1700006400
    h4 = _build_h4_fixture(start)
    d1 = _build_linear_fixture(start, 86400, 220, 100.0, 0.25)
    h1 = _build_linear_fixture(start, 3600, 220, 100.0, 0.05)

    result = analyze_itee(
        d1,
        h4,
        h1,
        min_candles=30,
        exclude_last_candle=True,
        analysis_window=30,
    )
    base = result.base_engines

    # Golden-band assertions with tolerance:
    # MID≈60, VEFF≈95/100, STEM≈28, VRSD≈22, MSE=100, TES≈60.2
    assert 55.0 <= float(base["MID"]) <= 70.0
    assert float(base["VEFF"]) >= 95.0
    assert 20.0 <= float(base["STEM"]) <= 35.0
    assert 18.0 <= float(base["VRSD"]) <= 30.0
    assert float(base["MSE"]) == 70.0
    assert 58.0 <= float(result.trend_exhaustion_score) <= 67.0

    assert result.trend_phase in ("Near Exhaustion", "Exhausted", "Weakening")
    assert result.flags.data_error is False


def test_itee_golden_fixture_incremental_stability_on_same_closed_endpoint():
    start = 1700006400
    h4_base = _build_h4_fixture(start)[:30]
    d1 = _build_linear_fixture(start, 86400, 220, 100.0, 0.25)
    h1 = _build_linear_fixture(start, 3600, 220, 100.0, 0.05)

    result_a = analyze_itee(
        d1,
        h4_base,
        h1,
        min_candles=30,
        exclude_last_candle=False,
        analysis_window=30,
    )

    last = h4_base[-1]
    future = Candle(
        timestamp=int(last.timestamp) + 14400,
        open=float(last.close),
        high=float(last.close) + 0.8,
        low=float(last.close) - 0.8,
        close=float(last.close) + 0.2,
        volume=float(last.volume),
    )

    result_b = analyze_itee(
        d1,
        h4_base + [future],
        h1,
        min_candles=30,
        exclude_last_candle=True,
        analysis_window=30,
    )

    assert float(result_a.base_engines["MSE"]) == float(result_b.base_engines["MSE"])
    assert float(result_a.trend_exhaustion_score) == float(result_b.trend_exhaustion_score)
