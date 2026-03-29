from __future__ import annotations

from core.itee.mtf import build_mtf_bias, calculate_mtf_bias, label_from_mse_mid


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
    bull_wait = build_mtf_bias("UP", "DOWN", "DOWN")
    assert bull_wait.combined_bias == "Bullish_Pullback"
    assert bull_wait.entry_ready is False

    bull_ready = build_mtf_bias("UP", "DOWN", "UP")
    assert bull_ready.entry_ready is True

    bear_wait = build_mtf_bias("DOWN", "UP", "UP")
    assert bear_wait.combined_bias == "Bearish_Pullback"
    assert bear_wait.entry_ready is False

    bear_ready = build_mtf_bias("DOWN", "UP", "DOWN")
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
    assert wait_probe.direction_side == "SELL"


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


def test_direction_side_prefers_h1_when_it_resolves_current_flow():
    countertrend = build_mtf_bias("DOWN", "DOWN", "UP")
    assert countertrend.combined_bias == "Bearish_Trend"
    assert countertrend.direction_side == "BUY"
    assert countertrend.direction_reason == "H1_COUNTER_HIGHER_TF_UP"
