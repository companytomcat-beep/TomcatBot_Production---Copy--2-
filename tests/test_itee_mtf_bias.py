from __future__ import annotations

from core.itee.mtf import build_mtf_bias, calculate_mtf_bias, label_from_mse_mid


def test_label_thresholds():
    assert label_from_mse_mid(mse_score=10, slope_norm=0.2) == "UP"
    assert label_from_mse_mid(mse_score=10, slope_norm=-0.2) == "DOWN"
    assert label_from_mse_mid(mse_score=70, slope_norm=0.5) == "RANGE"
    assert label_from_mse_mid(mse_score=10, slope_norm=0.05) == "RANGE"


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
