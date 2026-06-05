from __future__ import annotations

from types import SimpleNamespace

from core.itee.engine import analyze_itee
from core.itee.models import IndicatorSnapshot, StructureEvent, TFResult
from core.itee.mtf import build_mtf_bias, calculate_mtf_bias, label_from_mse_mid, resolve_direction_side_from_tf_results


def test_label_thresholds():
    assert label_from_mse_mid(mse_score=10, slope_norm=0.2) == "UP"
    assert label_from_mse_mid(mse_score=10, slope_norm=-0.2) == "DOWN"
    assert label_from_mse_mid(mse_score=100, slope_norm=0.5) == "RANGE"
    assert label_from_mse_mid(mse_score=10, slope_norm=0.05) == "RANGE"
    assert label_from_mse_mid(mse_score=10, slope_norm=0.06) == "UP"
    assert label_from_mse_mid(mse_score=10, slope_norm=-0.06) == "DOWN"
    assert label_from_mse_mid(mse_score=70, slope_norm=0.051) == "UP"
    assert label_from_mse_mid(mse_score=70, slope_norm=-0.051) == "DOWN"


def test_calculate_mtf_bias_matrix():
    assert calculate_mtf_bias("UP", "UP") == "Bullish_Trend"
    assert calculate_mtf_bias("UP", "DOWN") == "Bullish_Pullback"
    assert calculate_mtf_bias("DOWN", "DOWN") == "Bearish_Trend"
    assert calculate_mtf_bias("DOWN", "UP") == "Bearish_Pullback"
    assert calculate_mtf_bias("RANGE", "UP") == "Choppy_Wait"


def test_h1_gating_for_pullbacks():
    bull_wait = build_mtf_bias("UP", "DOWN", "UP")
    assert bull_wait.combined_bias == "Bullish_Pullback"
    assert bull_wait.entry_ready is False
    assert bull_wait.entry_reason == "WAIT_H1_BEARISH_FLIP"
    assert bull_wait.direction_side == "BUY"
    assert bull_wait.direction_reason == "PULLBACK_TREND_DIRECTION_BUY"

    bull_ready = build_mtf_bias("UP", "DOWN", "DOWN")
    assert bull_ready.entry_ready is True
    assert bull_ready.direction_side == "BUY"

    bear_wait = build_mtf_bias("DOWN", "UP", "DOWN")
    assert bear_wait.combined_bias == "Bearish_Pullback"
    assert bear_wait.entry_ready is False
    assert bear_wait.entry_reason == "WAIT_H1_BULLISH_FLIP"

    bear_ready = build_mtf_bias("DOWN", "UP", "UP")
    assert bear_ready.entry_ready is True


def test_range_day_allows_probe_when_h4_h1_align():
    bull_probe = build_mtf_bias("RANGE", "UP", "UP")
    assert bull_probe.combined_bias == "Range_Bullish_Probe"
    assert bull_probe.entry_ready is True
    assert bull_probe.entry_reason == "D1_RANGE_H4_H1_BULLISH"
    assert bull_probe.direction_side == "BUY"

    bear_probe = build_mtf_bias("RANGE", "DOWN", "DOWN")
    assert bear_probe.combined_bias == "Range_Bearish_Probe"
    assert bear_probe.entry_ready is True
    assert bear_probe.entry_reason == "D1_RANGE_H4_H1_BEARISH"
    assert bear_probe.direction_side == "SELL"

    wait_probe = build_mtf_bias("RANGE", "UP", "DOWN")
    assert wait_probe.combined_bias == "Choppy_Wait"
    assert wait_probe.entry_ready is False
    assert wait_probe.direction_side == "NONE"
    assert wait_probe.direction_reason == "RANGE_WAIT_NO_ALIGNMENT"


def test_directional_day_allows_probe_when_h1_aligns_and_h4_is_range():
    bull_probe = build_mtf_bias("UP", "RANGE", "UP")
    assert bull_probe.combined_bias == "Bullish_Trend_Probe"
    assert bull_probe.entry_ready is True
    assert bull_probe.entry_reason == "D1_H1_BULLISH_H4_RANGE"
    assert bull_probe.direction_side == "BUY"

    bear_probe = build_mtf_bias("DOWN", "RANGE", "DOWN")
    assert bear_probe.combined_bias == "Bearish_Trend_Probe"
    assert bear_probe.entry_ready is True
    assert bear_probe.entry_reason == "D1_H1_BEARISH_H4_RANGE"
    assert bear_probe.direction_side == "SELL"

    wait_probe = build_mtf_bias("UP", "RANGE", "RANGE")
    assert wait_probe.combined_bias == "Conflict"
    assert wait_probe.entry_ready is False
    assert wait_probe.entry_reason == "WAIT_H4_RANGE"
    assert wait_probe.direction_side == "NONE"


def test_direction_side_follows_d1_h4_trend_not_countertrend_h1():
    countertrend = build_mtf_bias("DOWN", "DOWN", "UP")
    assert countertrend.combined_bias == "Bearish_Trend"
    assert countertrend.direction_side == "SELL"
    assert countertrend.direction_reason == "D1_H4_TREND_ALIGNED_SELL"


def _tf_result(label: str, directions: list[str]) -> TFResult:
    events = [
        StructureEvent(
            index=idx,
            timestamp=1_700_000_000 + idx * 3_600,
            event_type="BOS",
            direction=direction,
            level_price=150.0 + idx,
            close_price=150.5 + idx,
            major=True,
        )
        for idx, direction in enumerate(directions, start=1)
    ]
    return TFResult(
        label=label,
        indicators=IndicatorSnapshot(),
        swings_major=[],
        swings_minor=[],
        structure_events=events,
        engine_scores={},
        engine_diagnostics={},
    )


def test_structure_fallback_resolves_side_when_labels_are_range():
    d1 = _tf_result("DOWN", ["DOWN"])
    h4 = _tf_result("RANGE", ["UP", "UP"])
    h1 = _tf_result("RANGE", ["UP", "UP", "UP"])

    side, reason = resolve_direction_side_from_tf_results(d1, h4, h1)

    assert side == "BUY"
    assert reason == "H1_STRUCT_H4_STRUCT_ALIGNED_BUY"


def test_analyze_itee_uses_structure_side_when_pullback_labels_conflict(monkeypatch):
    d1_result = _tf_result("DOWN", ["DOWN", "DOWN"])
    h4_result = _tf_result("UP", ["DOWN", "DOWN", "DOWN"])
    h1_result = _tf_result("UP", ["DOWN", "DOWN", "DOWN", "DOWN"])

    queue = [
        (d1_result, {"major": [], "structure_events": []}),
        (h4_result, {"major": [], "structure_events": list(h4_result.structure_events)}),
        (h1_result, {"major": [], "structure_events": []}),
    ]

    monkeypatch.setattr(
        "core.itee.engine.normalize_and_align",
        lambda *args, **kwargs: SimpleNamespace(d1=[object()], h4=[object()], h1=[object()]),
    )
    monkeypatch.setattr("core.itee.engine._tail_window", lambda seq, _window: seq)
    monkeypatch.setattr("core.itee.engine._detect_choppy_5", lambda _candles: False)
    monkeypatch.setattr("core.itee.engine.last_major_bounds", lambda _major: (None, None))
    monkeypatch.setattr("core.itee.engine._tf_compute", lambda _candles: queue.pop(0))

    res = analyze_itee([], [], [], min_candles=200, exclude_last_candle=False, analysis_window=500)

    assert res.mtf_bias.combined_bias == "Bearish_Pullback"
    assert res.mtf_bias.direction_side == "SELL"
    assert res.mtf_bias.direction_reason == "PULLBACK_TREND_DIRECTION_SELL"


def test_compute_tes_blends_all_timeframes(monkeypatch):
    from core.itee.engine import _compute_tes

    d1 = {"MID": 10.0, "VRSD": 10.0, "VEFF": 10.0, "MSE": 10.0, "STEM": 10.0}
    h4 = {"MID": 100.0, "VRSD": 100.0, "VEFF": 100.0, "MSE": 100.0, "STEM": 100.0}
    h1 = {"MID": 50.0, "VRSD": 50.0, "VEFF": 50.0, "MSE": 50.0, "STEM": 50.0}
    tes = _compute_tes(d1, h4, h1)
    assert 50.0 < tes < 100.0
