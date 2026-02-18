import math

import pandas as pd

import signal_layers.signal_generator as sg
from core.scoring_v2 import ScoringV2Breakdown, build_scoring_v2_breakdown


def _mk_df() -> pd.DataFrame:
    rows = []
    base = 1.0000
    for i in range(24):
        close = base + (i * 0.0010)
        rows.append(
            {
                "time": pd.Timestamp("2026-01-01", tz="UTC") + pd.Timedelta(minutes=15 * i),
                "open": close - 0.0005,
                "high": close + 0.0008,
                "low": close - 0.0008,
                "close": close,
                "tick_volume": 100 + i,
                "spread_points": 12.0,
            }
        )
    return pd.DataFrame(rows)


def _patch_common(monkeypatch, *, weights=None):
    strategy_cfg = {
        "score_threshold": 60,
        "sell_signals_enabled": False,
        "mtf_enabled": True,
        "atr_window": 14,
    }
    if weights is not None:
        strategy_cfg["scoring_v2_quality_weights"] = dict(weights)
    monkeypatch.setattr(
        sg.config,
        "load",
        lambda: {
            "strategy": strategy_cfg,
            "risk": {"max_spread_points": 40.0},
        },
    )
    monkeypatch.setattr(sg, "identify_swings", lambda _df: [])
    monkeypatch.setattr(sg, "detect_structure", lambda _df, _sw: {"state": "bullish"})
    monkeypatch.setattr(sg, "is_trading_allowed", lambda: True)
    monkeypatch.setattr(
        sg,
        "evaluate_news_filter",
        lambda **_kwargs: {
            "blocked": False,
            "unavailable": False,
            "reason": "NO_HIGH_IMPACT_EVENT",
            "fail_mode": "ALLOW",
            "enabled": True,
            "window_minutes": 30,
        },
    )
    monkeypatch.setattr(sg, "analyze_volatility", lambda _df: {"atr": 0.0010, "regime": "NORMAL"})
    monkeypatch.setattr(
        sg,
        "find_equal_levels",
        lambda _df, _sw: {"eqh": [], "eql": [{"indices": [12], "price": 1.0120}], "inducements": [], "tolerance": 0.0005},
    )
    monkeypatch.setattr(
        sg,
        "collect_sweep_candidates",
        lambda df, **_kwargs: {
            "counters": {},
            "rejected_reasons": {},
            "candidates": [
                {
                    "swept_level_price": float(df["low"].iat[-2]),
                    "sweep_idx": len(df) - 2,
                    "return_idx": len(df) - 1,
                    "source": "TEST",
                    "distance_to_level": 0.0,
                    "volume_confirmed": True,
                    "divergence": False,
                    "divergence_score": 0.0,
                    "price_ratio": 1.1,
                    "volume_ratio": 1.0,
                    "formed_idx": len(df) - 3,
                }
            ],
        },
    )
    monkeypatch.setattr(sg, "calculate_displacement_velocity", lambda _df, _idx, return_idx=None: {"displacement": False, "ratio": 1.0})
    monkeypatch.setattr(sg.gap_engine, "detect_fvg", lambda _df: [])
    monkeypatch.setattr(sg.gap_engine, "rank_fvgs", lambda _fvgs, liquidity_levels=None: [])
    monkeypatch.setattr(
        sg,
        "apply_contextual_scoring",
        lambda score, symbol, direction, **kwargs: {
            "allowed": True,
            "final_score": float(score),
            "sl_buffer_multiplier": 1.0,
        },
    )


def test_scoring_v2_breakdown_presence(monkeypatch):
    df = _mk_df()
    _patch_common(monkeypatch)
    signals = sg.generate_signals("EURUSD", df)
    assert len(signals) >= 1
    sig = signals[0]
    assert isinstance(sig.scoring_v2, ScoringV2Breakdown)
    assert 0.0 <= float(sig.scoring_v2.quality_score_0_100) <= 100.0
    assert 0.0 <= float(sig.scoring_v2.confidence_0_1) <= 1.0
    assert 0.0 <= float(sig.scoring_v2.final_rank_score_0_100) <= 100.0
    assert isinstance(sig.scoring_v2.components, list) and sig.scoring_v2.components
    assert isinstance(sig.scoring_v2.confidence_factors, list) and sig.scoring_v2.confidence_factors


def test_scoring_v2_regression_accept_reject_unchanged(monkeypatch):
    df = _mk_df()
    _patch_common(monkeypatch, weights={"base_sweep": 1.0, "volume_confirmation": 0.0})
    sigs_a = sg.generate_signals("EURUSD", df)
    _patch_common(
        monkeypatch,
        weights={
            "base_sweep": 5.0,
            "volume_confirmation": 2.0,
            "displacement_velocity": 1.0,
            "fvg_overlap": 1.0,
            "divergence": 1.0,
            "inducement_swept": 1.0,
        },
    )
    sigs_b = sg.generate_signals("EURUSD", df)

    assert len(sigs_a) == len(sigs_b)
    assert [s.direction for s in sigs_a] == [s.direction for s in sigs_b]
    assert [round(float(s.entry_price), 8) for s in sigs_a] == [round(float(s.entry_price), 8) for s in sigs_b]
    assert [round(float(s.sl), 8) for s in sigs_a] == [round(float(s.sl), 8) for s in sigs_b]
    assert [round(float(s.tp), 8) for s in sigs_a] == [round(float(s.tp), 8) for s in sigs_b]


def test_scoring_v2_weight_normalization():
    breakdown = build_scoring_v2_breakdown(
        symbol="EURUSD",
        direction="BUY",
        feature_inputs={
            "base_sweep_score": 40.0,
            "volume_confirmed": True,
            "displacement": True,
            "displacement_ratio": 1.7,
            "fvg_overlap": False,
            "divergence": False,
            "divergence_score": 0.1,
            "inducement_swept": False,
            "trend_state": "BULLISH",
            "confirm_state": "BULLISH",
            "structure_state": "BULLISH",
        },
        df_entry=_mk_df(),
        decision_idx=23,
        cfg={
            "strategy": {
                "scoring_v2_quality_weights": {
                    "base_sweep": 3.0,
                    "volume_confirmation": 3.0,
                    "displacement_velocity": 3.0,
                    "fvg_overlap": 0.0,
                    "divergence": 0.0,
                    "inducement_swept": 0.0,
                }
            },
            "risk": {"max_spread_points": 40.0},
        },
    )
    assert 0.0 <= breakdown.quality_score_0_100 <= 100.0
    assert 0.0 <= breakdown.confidence_0_1 <= 1.0
    assert 0.0 <= breakdown.final_rank_score_0_100 <= 100.0
    weights_sum = sum(float(c.weight) for c in breakdown.components)
    assert math.isclose(weights_sum, 1.0, rel_tol=0.0, abs_tol=1e-9)
    assert "WEIGHTS_RENORMALIZED" in breakdown.reason_codes

