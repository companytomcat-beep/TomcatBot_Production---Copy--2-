from types import SimpleNamespace

import pandas as pd

import signal_layers.signal_generator as sg
import core.scoring_v2 as sv2
from core.scoring_v2 import ScoringV2Breakdown, safe_process_scoring_v2


def _mk_signal(symbol: str, final_rank: float, quality: float, confidence: float, setup_level: float):
    return SimpleNamespace(
        symbol=symbol,
        direction="buy",
        setup_type="TEST",
        setup_level=float(setup_level),
        entry_price=float(setup_level),
        scoring_v2=ScoringV2Breakdown(
            quality_score_0_100=float(quality),
            confidence_0_1=float(confidence),
            final_rank_score_0_100=float(final_rank),
            components=[],
            confidence_factors=[],
            reason_codes=["SCORING_V2_COMPUTED"],
        ),
    )


def _mk_df() -> pd.DataFrame:
    rows = []
    base = 1.0000
    for i in range(32):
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


def _patch_generator_for_two_signals(monkeypatch, strategy_cfg):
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
                    "swept_level_price": float(df["low"].iat[-3]),
                    "sweep_idx": len(df) - 3,
                    "return_idx": len(df) - 2,
                    "source": "TEST1",
                    "distance_to_level": 0.0,
                    "volume_confirmed": True,
                    "divergence": False,
                    "divergence_score": 0.0,
                    "price_ratio": 1.0,
                    "volume_ratio": 1.0,
                    "formed_idx": len(df) - 4,
                },
                {
                    "swept_level_price": float(df["low"].iat[-2]),
                    "sweep_idx": len(df) - 2,
                    "return_idx": len(df) - 1,
                    "source": "TEST2",
                    "distance_to_level": 0.0,
                    "volume_confirmed": True,
                    "divergence": False,
                    "divergence_score": 0.0,
                    "price_ratio": 1.0,
                    "volume_ratio": 1.0,
                    "formed_idx": len(df) - 3,
                },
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


def test_shadow_mode_keeps_legacy_and_marks_shadow_selected(monkeypatch):
    df = _mk_df()
    _patch_generator_for_two_signals(
        monkeypatch,
        {
            "score_threshold": 60,
            "sell_signals_enabled": False,
            "mtf_enabled": False,
            "atr_window": 14,
            "scoring_v2_selection_enabled": True,
            "scoring_v2_top_n_per_cycle": 1,
            "scoring_v2_selection_scope": "PER_SYMBOL",
            "scoring_v2_shadow_mode": True,
            "scoring_v2_production_enabled": False,
        },
    )
    out = sg.generate_signals("EURUSD", df)
    diag = dict(getattr(sg, "LAST_SCORING_V2_SELECTION_DIAGNOSTICS", {}) or {})
    rows = list(diag.get("rows", []) or [])

    assert len(out) >= 2  # shadow mode must keep legacy accepted candidates
    assert bool(diag.get("shadow_mode", False)) is True
    assert bool(diag.get("production_enabled_effective", False)) is False
    assert len(rows) >= 2
    shadow_true_count = sum(1 for r in rows if bool(r.get("shadow_selected", False)))
    assert shadow_true_count >= 1
    assert all(bool(r.get("selected", False)) for r in rows)


def test_production_mode_applies_v2_selection():
    signals = [
        _mk_signal("EURUSD", final_rank=30.0, quality=60.0, confidence=0.5, setup_level=1.1001),
        _mk_signal("EURUSD", final_rank=80.0, quality=90.0, confidence=0.89, setup_level=1.1002),
    ]
    runtime = {
        "symbol": "EURUSD",
        "current_bar_index": 20,
        "current_time": pd.Timestamp("2026-01-01T05:00:00Z"),
        "selection_state": {},
    }
    selected, meta = safe_process_scoring_v2(
        signals,
        {
            "strategy": {
                "scoring_v2_selection_enabled": True,
                "scoring_v2_production_enabled": True,
                "scoring_v2_shadow_mode": False,
                "scoring_v2_top_n_per_cycle": 1,
                "scoring_v2_selection_scope": "PER_SYMBOL",
            }
        },
        runtime,
    )
    assert len(selected) == 1
    assert float(selected[0].scoring_v2.final_rank_score_0_100) == 80.0
    assert bool(meta.get("production_enabled_effective", False)) is True


def test_fallback_on_error_returns_legacy(monkeypatch):
    signals = [
        _mk_signal("EURUSD", final_rank=30.0, quality=60.0, confidence=0.5, setup_level=1.1001),
        _mk_signal("EURUSD", final_rank=80.0, quality=90.0, confidence=0.89, setup_level=1.1002),
    ]
    runtime = {
        "symbol": "EURUSD",
        "current_bar_index": 21,
        "current_time": pd.Timestamp("2026-01-01T05:15:00Z"),
        "selection_state": {},
    }
    monkeypatch.setattr(sv2, "select_signals_v2", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("boom")))
    selected, meta = safe_process_scoring_v2(
        signals,
        {
            "strategy": {
                "scoring_v2_selection_enabled": True,
                "scoring_v2_production_enabled": True,
                "scoring_v2_shadow_mode": False,
                "scoring_v2_fallback_on_error": True,
                "scoring_v2_kill_switch_enabled": False,
            }
        },
        runtime,
    )
    assert selected == signals
    assert bool(meta.get("fallback_triggered", False)) is True
    assert int(meta.get("v2_error_count", 0)) == 1


def test_kill_switch_disables_v2_after_error_limit(monkeypatch):
    calls = {"n": 0}

    def _raise(*args, **kwargs):
        calls["n"] += 1
        raise RuntimeError("forced")

    monkeypatch.setattr(sv2, "select_signals_v2", _raise)
    signals = [
        _mk_signal("EURUSD", final_rank=70.0, quality=80.0, confidence=0.8, setup_level=1.1201),
        _mk_signal("EURUSD", final_rank=60.0, quality=75.0, confidence=0.7, setup_level=1.1202),
    ]
    runtime = {
        "symbol": "EURUSD",
        "current_bar_index": 30,
        "current_time": pd.Timestamp("2026-01-01T07:30:00Z"),
        "selection_state": {},
    }
    cfg = {
        "strategy": {
            "scoring_v2_selection_enabled": True,
            "scoring_v2_production_enabled": True,
            "scoring_v2_shadow_mode": False,
            "scoring_v2_fallback_on_error": True,
            "scoring_v2_kill_switch_enabled": True,
            "scoring_v2_kill_switch_error_limit": 2,
        }
    }

    _, meta1 = safe_process_scoring_v2(signals, cfg, runtime)
    assert bool(meta1.get("fallback_triggered", False)) is True
    assert int(runtime.get("error_count", 0)) == 1
    assert bool(runtime.get("production_enabled_effective", True)) is True

    _, meta2 = safe_process_scoring_v2(signals, cfg, runtime)
    assert bool(meta2.get("fallback_triggered", False)) is True
    assert int(runtime.get("error_count", 0)) == 2
    assert bool(runtime.get("production_enabled_effective", True)) is False
    assert bool(runtime.get("v2_disabled_runtime", False)) is True

    # After kill-switch, V2 path is skipped; no extra select call should happen.
    _, meta3 = safe_process_scoring_v2(signals, cfg, runtime)
    assert int(runtime.get("error_count", 0)) == 2
    assert bool(meta3.get("fallback_triggered", False)) is False
    assert calls["n"] == 2
