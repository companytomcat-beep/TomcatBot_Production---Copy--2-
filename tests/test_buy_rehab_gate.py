import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.config_loader import config
from signal_layers import signal_generator as sg


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "open": [1.20, 1.21, 1.22, 1.23, 1.24, 1.25],
            "high": [1.21, 1.22, 1.23, 1.24, 1.25, 1.26],
            "low": [1.19, 1.20, 1.21, 1.22, 1.23, 1.24],
            "close": [1.205, 1.215, 1.225, 1.235, 1.245, 1.255],
            "volume": [100, 110, 120, 130, 140, 150],
            "tick_volume": [100, 110, 120, 130, 140, 150],
        }
    )


def _patch_common(monkeypatch, *, volume_ok: bool, displacement_ok: bool, ctx_score: float):
    monkeypatch.setattr(
        sg,
        "identify_swings",
        lambda _df: [{"type": "high", "idx": 1, "price": 1.22}, {"type": "low", "idx": 2, "price": 1.21}],
    )
    monkeypatch.setattr(sg, "detect_structure", lambda _df, _sw: {"state": "bullish"})
    monkeypatch.setattr(
        sg,
        "find_equal_levels",
        lambda _df, _sw: {
            "eqh": [],
            "eql": [{"indices": [2], "price": 1.21}],
            "inducements": [],
            "tolerance": 0.0005,
        },
    )
    monkeypatch.setattr(
        sg,
        "check_liquidity_sweep",
        lambda _df, _level_price, direction, _sweep_idx, tolerance=0.0: {
            "swept": str(direction).lower() == "bearish",
            "volume_confirmed": bool(volume_ok),
            "return_idx": 3 if str(direction).lower() == "bearish" else None,
            "divergence": False,
            "divergence_score": 0.0,
            "price_ratio": 1.0,
            "volume_ratio": 1.1,
        },
    )
    monkeypatch.setattr(
        sg,
        "calculate_displacement_velocity",
        lambda _df, _sweep_idx, return_idx=None: {
            "displacement": bool(displacement_ok),
            "ratio": 1.6 if displacement_ok else 0.7,
        },
    )
    monkeypatch.setattr(sg, "is_high_impact_within", lambda _symbol, window_minutes=30: False)
    monkeypatch.setattr(sg, "is_trading_allowed", lambda: True)
    monkeypatch.setattr(sg, "analyze_volatility", lambda _df: {"regime": "NORMAL", "atr": 0.001})
    monkeypatch.setattr(sg.gap_engine, "detect_fvg", lambda _df: [])
    monkeypatch.setattr(sg.gap_engine, "rank_fvgs", lambda fvgs, liquidity_levels=None: list(fvgs))
    monkeypatch.setattr(
        sg,
        "apply_contextual_scoring",
        lambda score, symbol, direction, vol_info=None, inducement_swept=False, factor_scores=None: {
            "allowed": True,
            "final_score": float(ctx_score),
            "sl_buffer_multiplier": 1.0,
        },
    )


def _set_cfg(strategy_cfg: dict):
    old_loaded = config._loaded
    old_data = dict(config._data) if isinstance(config._data, dict) else config._data
    config._loaded = True
    config._data = {"strategy": dict(strategy_cfg)}
    return old_loaded, old_data


def _restore_cfg(old_loaded, old_data):
    config._loaded = old_loaded
    config._data = old_data


def test_buy_rehab_disabled_keeps_legacy_accept(monkeypatch):
    _patch_common(monkeypatch, volume_ok=False, displacement_ok=False, ctx_score=80.0)
    df = _sample_df()
    old_loaded, old_data = _set_cfg(
        {
            "mtf_enabled": True,
            "sell_signals_enabled": False,
            "score_threshold": 60,
            "local_score_gate_skip_when_context_available": True,
            "local_score_soft_pass_max_gap": 100.0,
            "local_score_soft_pass_min_context_final_score": 0.0,
            "local_score_soft_pass_require_context_allowed": True,
            "buy_rehab_enabled": False,
            "news_filter_enabled": False,
        }
    )
    try:
        sigs = sg.generate_signals("EURUSD", df)
    finally:
        _restore_cfg(old_loaded, old_data)
    assert any(str(s.direction).lower() == "buy" for s in sigs)
    assert int(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("buy_rehab_reject_count", 0)) == 0


def test_buy_rehab_blocks_missing_volume_when_required(monkeypatch):
    _patch_common(monkeypatch, volume_ok=False, displacement_ok=True, ctx_score=80.0)
    df = _sample_df()
    old_loaded, old_data = _set_cfg(
        {
            "mtf_enabled": True,
            "sell_signals_enabled": False,
            "score_threshold": 60,
            "buy_rehab_enabled": True,
            "buy_rehab_require_volume_confirmation": True,
            "news_filter_enabled": False,
        }
    )
    try:
        sigs = sg.generate_signals("EURUSD", df)
    finally:
        _restore_cfg(old_loaded, old_data)
    assert [s for s in sigs if str(s.direction).lower() == "buy"] == []
    assert int(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("buy_rehab_reject_count", 0)) >= 1
    assert int((sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("buy_rehab_reasons", {}) or {}).get("BUY_REHAB_VOLUME_REQUIRED", 0)) >= 1


def test_buy_rehab_blocks_low_context_score(monkeypatch):
    _patch_common(monkeypatch, volume_ok=True, displacement_ok=True, ctx_score=58.0)
    df = _sample_df()
    old_loaded, old_data = _set_cfg(
        {
            "mtf_enabled": True,
            "sell_signals_enabled": False,
            "score_threshold": 60,
            "buy_rehab_enabled": True,
            "buy_rehab_min_context_score": 65.0,
            "news_filter_enabled": False,
        }
    )
    try:
        sigs = sg.generate_signals("EURUSD", df)
    finally:
        _restore_cfg(old_loaded, old_data)
    assert [s for s in sigs if str(s.direction).lower() == "buy"] == []
    assert int((sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("buy_rehab_reasons", {}) or {}).get("BUY_REHAB_CONTEXT_SCORE_TOO_LOW", 0)) >= 1
