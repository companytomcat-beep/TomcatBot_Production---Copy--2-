import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.config_loader import config
from signal_layers import signal_generator as sg


def _sample_df() -> pd.DataFrame:
    rows = []
    price = 1.1000
    for i in range(12):
        rows.append(
            {
                "open": price,
                "high": price + 0.0010,
                "low": price - 0.0010,
                "close": price + (0.0002 if i % 2 == 0 else -0.0001),
                "volume": 100 + i * 5,
                "tick_volume": 100 + i * 5,
            }
        )
        price += 0.0002
    return pd.DataFrame(rows)


def _patch_common(monkeypatch, *, conservative_confirm: bool):
    monkeypatch.setattr(
        sg,
        "identify_swings",
        lambda df: [
            {"type": "high", "idx": 2, "price": float(df["high"].iat[2])},
            {"type": "low", "idx": 3, "price": float(df["low"].iat[3])},
        ],
    )
    monkeypatch.setattr(sg, "detect_structure", lambda df, swings: {"state": "bullish"})
    monkeypatch.setattr(
        sg,
        "find_equal_levels",
        lambda df, swings: {
            "eqh": [],
            "eql": [],
            "inducements": ([{"poi_price": float(df["low"].iat[-2]), "inducement_price": float(df["low"].iat[-3]), "inducement_idx": len(df) - 3}] if conservative_confirm else []),
            "tolerance": 0.0005,
        },
    )
    monkeypatch.setattr(sg, "evaluate_news_filter", lambda **kwargs: {"blocked": False, "unavailable": False})
    monkeypatch.setattr(sg, "is_trading_allowed", lambda: True)
    monkeypatch.setattr(sg, "analyze_volatility", lambda df: {"regime": "NORMAL", "atr": 0.0008})
    monkeypatch.setattr(
        sg.gap_engine,
        "detect_fvg",
        lambda df: ([{"type": "bullish", "from_idx": len(df) - 4, "to_idx": len(df) - 1}] if conservative_confirm else []),
    )
    monkeypatch.setattr(sg.gap_engine, "rank_fvgs", lambda fvgs, liquidity_levels=None: list(fvgs))
    monkeypatch.setattr(sg, "calculate_displacement_velocity", lambda df, sweep_idx, return_idx=None: {"displacement": True})
    monkeypatch.setattr(
        sg,
        "apply_contextual_scoring",
        lambda score, symbol, direction, vol_info=None, inducement_swept=False, factor_scores=None: {
            "allowed": True,
            "final_score": float(score),
            "sl_buffer_multiplier": 1.0,
        },
    )

    def _collect(df, direction, level_groups, **kwargs):
        if not level_groups:
            return {"candidates": [], "counters": {"sweep_candidates_found": 0}, "rejected_reasons": {}}
        lvl = float(level_groups[0].get("price"))
        idx = len(df) - 2
        return {
            "candidates": [
                {
                    "swept_level_price": lvl,
                    "sweep_idx": idx,
                    "return_idx": idx + 1,
                    "formed_idx": max(0, idx - 2),
                    "volume_confirmed": True,
                    "divergence": False,
                    "divergence_score": 0.0,
                    "price_ratio": 1.0,
                    "volume_ratio": 1.0,
                    "source": "TEST_FALLBACK",
                    "distance_to_level": 0.0,
                }
            ],
            "counters": {"sweep_candidates_found": 1},
            "rejected_reasons": {},
        }

    monkeypatch.setattr(sg, "collect_sweep_candidates", _collect)


def _run(mode: str):
    old_loaded = config._loaded
    old_data = dict(config._data) if isinstance(config._data, dict) else config._data
    try:
        config._loaded = True
        config._data = {
            "strategy": {
                "atr_window": 14,
                "score_threshold": 60,
                "sell_signals_enabled": False,
                "liquidity_fallback_mode": mode,
                "news_filter_enabled": False,
            },
            "ai": {"dxy_bias_enabled": False},
        }
        sigs = sg.generate_signals("EURUSD", _sample_df())
        diag = dict(sg.LAST_LIQUIDITY_FALLBACK_DIAGNOSTICS or {})
        return sigs, diag
    finally:
        config._loaded = old_loaded
        config._data = old_data


def test_liquidity_fallback_mode_legacy_keeps_behavior(monkeypatch):
    _patch_common(monkeypatch, conservative_confirm=False)
    sigs, diag = _run("LEGACY")
    assert sigs, "LEGACY should keep fabricated fallback behavior"
    assert int(diag.get("liquidity_fallback_used_count", 0)) > 0
    reasons = diag.get("liquidity_fallback_reasons", {}) or {}
    assert "LEGACY_BUY_NO_LEVELS" in reasons or "LEGACY_BUY_EXTENDED_LEVELS" in reasons


def test_liquidity_fallback_mode_off_blocks_fabrication(monkeypatch):
    _patch_common(monkeypatch, conservative_confirm=False)
    sigs, diag = _run("OFF")
    assert sigs == []
    assert int(diag.get("liquidity_fallback_used_count", 0)) == 0
    assert int(diag.get("liquidity_fallback_blocked_count", 0)) >= 1
    reasons = diag.get("liquidity_fallback_reasons", {}) or {}
    assert int(reasons.get("OFF_NO_LEVELS_BUY", 0)) >= 1


def test_liquidity_fallback_mode_conservative_blocks_without_confirmation(monkeypatch):
    _patch_common(monkeypatch, conservative_confirm=False)
    sigs, diag = _run("CONSERVATIVE")
    assert sigs == []
    assert int(diag.get("liquidity_fallback_used_count", 0)) == 0
    reasons = diag.get("liquidity_fallback_reasons", {}) or {}
    assert int(reasons.get("CONSERVATIVE_NO_FABRICATED_LEVELS_BUY", 0)) >= 1


def test_liquidity_fallback_mode_conservative_never_fabricates_levels(monkeypatch):
    _patch_common(monkeypatch, conservative_confirm=True)
    sigs, diag = _run("CONSERVATIVE")
    assert sigs == []
    assert int(diag.get("liquidity_fallback_used_count", 0)) == 0
    assert int(diag.get("liquidity_fallback_blocked_count", 0)) >= 1
    reasons = diag.get("liquidity_fallback_reasons", {}) or {}
    assert int(reasons.get("CONSERVATIVE_NO_FABRICATED_LEVELS_BUY", 0)) >= 1
