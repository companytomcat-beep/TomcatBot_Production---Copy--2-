from types import SimpleNamespace

import pandas as pd

import signal_layers.signal_generator as sg
from core.scoring_v2 import (
    ScoringV2Breakdown,
    V2_DROP_LOW_RANK,
    V2_DROP_MIN_QUALITY,
    select_signals_v2,
)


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
                "spread_points": 10.0,
            }
        )
    return pd.DataFrame(rows)


def _patch_signal_generator_common(monkeypatch, strategy_cfg):
    monkeypatch.setattr(
        sg.config,
        "load",
        lambda: {
            "strategy": dict(strategy_cfg),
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
                    "price_ratio": 1.0,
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


def _mk_signal(symbol: str, final_rank: float, quality: float, confidence: float):
    return SimpleNamespace(
        symbol=symbol,
        direction="buy",
        scoring_v2=ScoringV2Breakdown(
            quality_score_0_100=float(quality),
            confidence_0_1=float(confidence),
            final_rank_score_0_100=float(final_rank),
            components=[],
            confidence_factors=[],
            reason_codes=["SCORING_V2_COMPUTED"],
        ),
    )


def test_default_behavior_unchanged(monkeypatch):
    df = _mk_df()
    base_strategy = {
        "score_threshold": 60,
        "sell_signals_enabled": False,
        "mtf_enabled": True,
        "atr_window": 14,
    }
    _patch_signal_generator_common(monkeypatch, base_strategy)
    out_base = sg.generate_signals("EURUSD", df)

    with_select_keys_off = dict(base_strategy)
    with_select_keys_off.update(
        {
            "scoring_v2_selection_enabled": False,
            "scoring_v2_top_n_per_cycle": 1,
            "scoring_v2_min_quality": 0,
            "scoring_v2_min_confidence": 0.0,
            "scoring_v2_min_rank_score": 0.0,
            "scoring_v2_tiebreaker": "QUALITY",
            "scoring_v2_selection_scope": "PER_SYMBOL",
        }
    )
    _patch_signal_generator_common(monkeypatch, with_select_keys_off)
    out_off = sg.generate_signals("EURUSD", df)

    assert len(out_base) == len(out_off)
    assert [s.direction for s in out_base] == [s.direction for s in out_off]
    assert [round(float(s.entry_price), 8) for s in out_base] == [round(float(s.entry_price), 8) for s in out_off]
    assert [round(float(s.sl), 8) for s in out_base] == [round(float(s.sl), 8) for s in out_off]
    assert [round(float(s.tp), 8) for s in out_base] == [round(float(s.tp), 8) for s in out_off]


def test_selection_per_symbol_top1():
    signals = [
        _mk_signal("EURUSD", final_rank=30.0, quality=60.0, confidence=0.5),
        _mk_signal("EURUSD", final_rank=80.0, quality=90.0, confidence=0.89),
        _mk_signal("EURUSD", final_rank=55.0, quality=70.0, confidence=0.79),
    ]
    selected, dropped, summary = select_signals_v2(
        signals,
        cfg={
            "strategy": {
                "scoring_v2_selection_enabled": True,
                "scoring_v2_top_n_per_cycle": 1,
                "scoring_v2_selection_scope": "PER_SYMBOL",
                "scoring_v2_tiebreaker": "QUALITY",
            }
        },
    )
    assert summary["enabled"] is True
    assert len(selected) == 1
    assert float(selected[0].scoring_v2.final_rank_score_0_100) == 80.0
    assert any(str(d["reason_code"]) == V2_DROP_LOW_RANK for d in dropped)


def test_min_filters_apply_only_when_enabled():
    signals = [_mk_signal("EURUSD", final_rank=30.0, quality=20.0, confidence=0.4)]

    selected_disabled, dropped_disabled, _ = select_signals_v2(
        signals,
        cfg={"strategy": {"scoring_v2_selection_enabled": False, "scoring_v2_min_quality": 80}},
    )
    assert len(selected_disabled) == 1
    assert dropped_disabled == []

    selected_enabled, dropped_enabled, _ = select_signals_v2(
        signals,
        cfg={"strategy": {"scoring_v2_selection_enabled": True, "scoring_v2_min_quality": 80}},
    )
    assert selected_enabled == []
    assert len(dropped_enabled) == 1
    assert str(dropped_enabled[0]["reason_code"]) == V2_DROP_MIN_QUALITY


def test_rank_tiebreaker_quality():
    a = _mk_signal("EURUSD", final_rank=70.0, quality=85.0, confidence=0.70)
    b = _mk_signal("EURUSD", final_rank=70.0, quality=75.0, confidence=0.95)
    selected, dropped, _ = select_signals_v2(
        [a, b],
        cfg={
            "strategy": {
                "scoring_v2_selection_enabled": True,
                "scoring_v2_top_n_per_cycle": 1,
                "scoring_v2_selection_scope": "PER_SYMBOL",
                "scoring_v2_tiebreaker": "QUALITY",
            }
        },
    )
    assert len(selected) == 1
    assert selected[0] is a
    assert len(dropped) == 1
    assert str(dropped[0]["reason_code"]) == V2_DROP_LOW_RANK

