import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.config_loader import config
from signal_layers import signal_generator as sg
from signal_layers.sweep_detector import collect_sweep_candidates


def _df_for_bearish_sweep() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "open": [1.04, 1.03, 1.02, 1.01, 1.01, 1.02],
            "high": [1.05, 1.04, 1.03, 1.02, 1.02, 1.03],
            "low": [1.03, 1.01, 1.01, 1.00, 0.98, 1.00],
            "close": [1.04, 1.02, 1.02, 1.01, 1.005, 1.02],
            "volume": [100, 110, 115, 120, 260, 150],
            "tick_volume": [100, 110, 115, 120, 260, 150],
        }
    )


def _patch_signal_dependencies(monkeypatch):
    monkeypatch.setattr(sg, "is_high_impact_within", lambda symbol, window_minutes=30: False)
    monkeypatch.setattr(sg, "is_trading_allowed", lambda: True)
    monkeypatch.setattr(sg, "analyze_volatility", lambda df: {"regime": "NORMAL", "atr": 0.0015})
    monkeypatch.setattr(sg.gap_engine, "detect_fvg", lambda df: [])
    monkeypatch.setattr(sg.gap_engine, "rank_fvgs", lambda fvgs, liquidity_levels=None: [])
    monkeypatch.setattr(sg, "calculate_displacement_velocity", lambda df, sweep_idx, return_idx=None: {"displacement": True})
    monkeypatch.setattr(
        sg,
        "apply_contextual_scoring",
        lambda score, symbol, direction, vol_info=None, inducement_swept=False, factor_scores=None: {
            "allowed": True,
            "final_score": 90.0,
            "sl_buffer_multiplier": 1.0,
        },
    )


def test_sweep_detected_and_used_when_eql_idx_none(monkeypatch):
    _patch_signal_dependencies(monkeypatch)
    df = _df_for_bearish_sweep()

    monkeypatch.setattr(
        sg,
        "identify_swings",
        lambda _df: [
            {"type": "low", "idx": 1, "price": 1.01},
            {"type": "high", "idx": 0, "price": 1.05},
        ],
    )
    monkeypatch.setattr(sg, "detect_structure", lambda _df, _sw: {"state": "bullish"})
    monkeypatch.setattr(
        sg,
        "find_equal_levels",
        lambda _df, _sw: {
            "eqh": [],
            "eql": [{"price": 1.0, "indices": None}],  # critical case: no eql_idx
            "inducements": [],
            "tolerance": 0.005,
        },
    )

    old_loaded = config._loaded
    old_data = dict(config._data) if isinstance(config._data, dict) else config._data
    try:
        config._loaded = True
        config._data = {
            "strategy": {
                "mtf_enabled": True,
                "sweep_anchor_lookback_bars": 50,
                "sweep_max_candidates": 8,
                "rr_target": 2.0,
                "sl_atr_buffer_mult": 0.2,
                "atr_window": 14,
            }
        }
        sigs = sg.generate_signals("TEST", df)
    finally:
        config._loaded = old_loaded
        config._data = old_data

    assert any(s.direction == "buy" for s in sigs)


def test_post_formation_sweep_detected_later():
    df = _df_for_bearish_sweep()
    out = collect_sweep_candidates(
        df,
        direction="bearish",
        level_groups=[{"price": 1.0, "indices": [1]}],  # level forms early
        swings=[],
        tolerance=0.003,
        lookback_bars=100,
        max_candidates=8,
    )
    cands = out.get("candidates", [])
    assert cands, "Expected at least one sweep candidate"
    c = cands[0]
    assert int(c["sweep_idx"]) >= 2
    assert int(c["return_idx"]) >= int(c["sweep_idx"])
    assert int(c["formed_idx"]) == 1


def test_sweep_candidate_no_lookahead_stable_on_overlap():
    df_a = pd.DataFrame(
        {
            "open": [1.04, 1.03, 1.02, 1.01, 1.01, 0.995],
            "high": [1.05, 1.04, 1.03, 1.02, 1.02, 1.005],
            "low": [1.03, 1.01, 1.01, 1.00, 0.98, 0.99],
            "close": [1.04, 1.02, 1.02, 1.01, 0.995, 1.005],
            "volume": [100, 110, 115, 120, 220, 230],
            "tick_volume": [100, 110, 115, 120, 220, 230],
        }
    )
    df_b = pd.concat(
        [
            df_a,
            pd.DataFrame(
                {
                    "open": [1.01, 1.02],
                    "high": [1.03, 1.04],
                    "low": [1.00, 1.01],
                    "close": [1.02, 1.03],
                    "volume": [130, 140],
                    "tick_volume": [130, 140],
                }
            ),
        ],
        ignore_index=True,
    )

    params = {
        "direction": "bearish",
        "level_groups": [{"price": 1.0, "indices": [1]}],
        "swings": [],
        "tolerance": 0.003,
        "lookback_bars": 100,
        "max_candidates": 8,
    }
    out_a = collect_sweep_candidates(df_a, **params)
    out_b = collect_sweep_candidates(df_b, **params)

    def _freeze(cands, max_decision_idx):
        res = []
        for c in cands:
            d = int(c.get("decision_idx", c.get("return_idx", c.get("sweep_idx", -1))))
            if d < max_decision_idx:
                res.append(
                    (
                        int(c.get("sweep_idx")),
                        int(c.get("return_idx")),
                        round(float(c.get("swept_level_price", 0.0)), 6),
                    )
                )
        return sorted(res)

    lhs = _freeze(out_a.get("candidates", []), len(df_a))
    rhs = _freeze(out_b.get("candidates", []), len(df_a))
    assert lhs == rhs


def test_decision_min_idx_keeps_recent_candidate_only():
    df = pd.DataFrame(
        {
            "open": [1.03, 1.02, 1.01, 1.02, 1.01, 1.005, 1.01],
            "high": [1.04, 1.03, 1.02, 1.03, 1.02, 1.015, 1.02],
            "low": [1.01, 1.00, 0.98, 1.00, 0.99, 0.97, 1.00],
            "close": [1.02, 1.01, 1.005, 1.01, 1.005, 1.002, 1.01],
            "volume": [120, 130, 220, 140, 135, 240, 150],
            "tick_volume": [120, 130, 220, 140, 135, 240, 150],
        }
    )
    out = collect_sweep_candidates(
        df,
        direction="bearish",
        level_groups=[{"price": 1.0, "indices": [1]}],
        swings=[],
        tolerance=0.002,
        lookback_bars=100,
        max_candidates=8,
        decision_min_idx=5,
    )
    cands = out.get("candidates", [])
    assert cands, "Expected recent sweep candidate after min decision index filter"
    assert int(cands[0]["decision_idx"]) >= 5
