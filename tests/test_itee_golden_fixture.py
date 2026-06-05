from __future__ import annotations

from types import SimpleNamespace

import pytest

import core.itee.engine as itee_engine
from core.itee.engine import analyze_itee
from core.itee.models import Candle, ITEEFlags, ITEEResult, IndicatorSnapshot, MTFBiasResult, TFResult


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
    assert 45.0 <= float(result.trend_exhaustion_score) <= 55.0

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
    assert float(result_a.trend_exhaustion_score) == pytest.approx(float(result_b.trend_exhaustion_score), rel=0.0, abs=1e-9)


def test_itee_analysis_window_is_applied_to_tf_compute(monkeypatch):
    start = 1700006400
    d1 = _build_linear_fixture(start, 86400, 220, 100.0, 0.25)
    h4 = _build_linear_fixture(start, 14400, 220, 100.0, 0.05)
    h1 = _build_linear_fixture(start, 3600, 220, 100.0, 0.02)
    seen_lengths = []

    def fake_tf_compute(candles):
        seen_lengths.append(len(list(candles)))
        return (
            TFResult(
                label="UP",
                indicators=IndicatorSnapshot(),
                swings_major=[],
                swings_minor=[],
                structure_events=[],
                engine_scores={"MID": 10.0, "VEFF": 10.0, "STEM": 10.0, "VRSD": 10.0, "MSE": 10.0},
                engine_diagnostics={
                    "MID": {"status": "STRONG", "slope": 0.1, "slope_norm": 0.2},
                    "VEFF": {"status": "OK"},
                    "STEM": {"status": "OK"},
                    "VRSD": {"status": "OK"},
                    "MSE": {"status": "BOS_HEALTHY", "trend_context": "UP", "last_event_type": "BOS"},
                },
            ),
            {"major": [], "structure_events": []},
        )

    monkeypatch.setattr(itee_engine, "_tf_compute", fake_tf_compute)
    monkeypatch.setattr(
        itee_engine,
        "build_mtf_bias",
        lambda *_args, **_kwargs: MTFBiasResult(
            D1="UP",
            H4="UP",
            H1="UP",
            combined_bias="Bullish_Trend",
            entry_ready=True,
            entry_reason="TREND_ALIGNED",
        ),
    )

    result = analyze_itee(
        d1,
        h4,
        h1,
        min_candles=30,
        exclude_last_candle=False,
        analysis_window=30,
    )

    assert isinstance(result, ITEEResult)
    assert seen_lengths == [30, 30, 30]
