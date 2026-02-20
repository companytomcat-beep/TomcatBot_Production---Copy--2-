import pandas as pd

import signal_layers.signal_generator as sg


def _mk_df() -> pd.DataFrame:
    rows = []
    t0 = pd.Timestamp("2026-01-01T00:00:00Z")
    for i in range(12):
        base = 1.1000 + (i * 0.0001)
        rows.append(
            {
                "time": t0 + pd.Timedelta(minutes=15 * i),
                "open": base - 0.0001,
                "high": base + 0.0002,
                "low": base - 0.0002,
                "close": base,
                "tick_volume": 120 + i,
            }
        )
    return pd.DataFrame(rows)


def _patch_common(monkeypatch):
    monkeypatch.setattr(sg, "identify_swings", lambda _df: [{"type": "high", "idx": 2, "price": 1.2000}])
    monkeypatch.setattr(sg, "detect_structure", lambda _df, _sw: {"state": "neutral"})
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
            "cache_hit": False,
            "cache_miss": False,
            "fetch_failure": False,
            "cache_age_seconds": 0,
            "cache_ttl_seconds": 3600,
        },
    )
    monkeypatch.setattr(sg, "is_trading_allowed", lambda **_kwargs: True)
    monkeypatch.setattr(sg, "analyze_volatility", lambda _df: {"regime": "NORMAL", "atr": 0.0010})
    monkeypatch.setattr(
        sg,
        "find_equal_levels",
        lambda _df, _sw: {
            "eqh": [],
            "eql": [{"price": 1.0990, "indices": [8]}],
            "inducements": [],
            "tolerance": 0.0001,
        },
    )
    monkeypatch.setattr(
        sg,
        "collect_sweep_candidates",
        lambda *_args, **_kwargs: (
            {
                "candidates": [
                    {
                        "source": "EQL",
                        "swept_level_price": 1.0990,
                        "sweep_idx": 10,
                        "return_idx": 11,
                        "formed_idx": 8,
                        "distance_to_level": 0.00005,
                        "volume_confirmed": True,
                        "divergence": False,
                        "divergence_score": 0.0,
                        "price_ratio": 1.0,
                        "volume_ratio": 1.3,
                    }
                ],
                "counters": {"sweep_candidates_found": 1},
                "rejected_reasons": {},
            }
            if list((_kwargs.get("level_groups") or []))
            else {"candidates": [], "counters": {"sweep_candidates_found": 0}, "rejected_reasons": {}}
        ),
    )
    monkeypatch.setattr(sg, "calculate_displacement_velocity", lambda *_args, **_kwargs: {"displacement": True, "ratio": 2.0})
    monkeypatch.setattr(
        sg,
        "apply_contextual_scoring",
        lambda *_args, **_kwargs: {
            "allowed": True,
            "final_score": 85.0,
            "sl_buffer_multiplier": 1.0,
            "dxy_context": {"applied": False, "unavailable": False},
        },
    )


def test_local_structure_gate_strict_blocks_when_state_not_bullish(monkeypatch):
    _patch_common(monkeypatch)
    monkeypatch.setattr(
        sg.config,
        "load",
        lambda: {
            "strategy": {
                "score_threshold": 60,
                "sell_signals_enabled": False,
                "mtf_enabled": True,
                "local_structure_gate_enabled": True,
                "local_structure_gate_skip_when_mtf_enabled": False,
            }
        },
    )
    df = _mk_df()
    signals = sg.generate_signals("EURUSD", df)

    assert signals == []
    assert bool(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("local_structure_gate_applied", False)) is True
    assert bool(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("local_structure_gate_bypassed_due_to_mtf", False)) is False


def test_local_structure_gate_can_be_bypassed_in_mtf_mode(monkeypatch):
    _patch_common(monkeypatch)
    monkeypatch.setattr(
        sg.config,
        "load",
        lambda: {
            "strategy": {
                "score_threshold": 60,
                "sell_signals_enabled": False,
                "mtf_enabled": True,
                "local_structure_gate_enabled": True,
                "local_structure_gate_skip_when_mtf_enabled": True,
            }
        },
    )
    df = _mk_df()
    signals = sg.generate_signals("EURUSD", df)

    assert len(signals) >= 1
    assert str(signals[0].direction).lower() == "buy"
    assert bool(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("local_structure_gate_applied", True)) is False
    assert bool(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("local_structure_gate_bypassed_due_to_mtf", False)) is True


def test_local_score_gate_strict_rejects_low_score(monkeypatch):
    _patch_common(monkeypatch)
    monkeypatch.setattr(sg, "detect_structure", lambda _df, _sw: {"state": "bullish"})
    monkeypatch.setattr(
        sg,
        "collect_sweep_candidates",
        lambda *_args, **_kwargs: {
            "candidates": [
                {
                    "source": "EQL",
                    "swept_level_price": 1.0990,
                    "sweep_idx": 10,
                    "return_idx": 11,
                    "formed_idx": 8,
                    "distance_to_level": 0.00005,
                    "volume_confirmed": False,
                    "divergence": False,
                    "divergence_score": 0.0,
                    "price_ratio": 1.0,
                    "volume_ratio": 1.0,
                }
            ],
            "counters": {"sweep_candidates_found": 1},
            "rejected_reasons": {},
        },
    )
    monkeypatch.setattr(sg, "calculate_displacement_velocity", lambda *_args, **_kwargs: {"displacement": False, "ratio": 0.9})
    monkeypatch.setattr(
        sg.config,
        "load",
        lambda: {
            "strategy": {
                "score_threshold": 60,
                "sell_signals_enabled": False,
                "local_structure_gate_enabled": True,
                "local_score_gate_skip_when_context_available": False,
            }
        },
    )
    df = _mk_df()
    signals = sg.generate_signals("EURUSD", df)

    assert signals == []
    assert int(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("local_score_gate_reject_count", 0)) >= 1
    assert int(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("local_score_gate_soft_pass_count", 0)) == 0


def test_local_score_gate_can_soft_pass_with_context(monkeypatch):
    _patch_common(monkeypatch)
    monkeypatch.setattr(sg, "detect_structure", lambda _df, _sw: {"state": "bullish"})
    monkeypatch.setattr(
        sg,
        "collect_sweep_candidates",
        lambda *_args, **_kwargs: {
            "candidates": [
                {
                    "source": "EQL",
                    "swept_level_price": 1.0990,
                    "sweep_idx": 10,
                    "return_idx": 11,
                    "formed_idx": 8,
                    "distance_to_level": 0.00005,
                    "volume_confirmed": False,
                    "divergence": False,
                    "divergence_score": 0.0,
                    "price_ratio": 1.0,
                    "volume_ratio": 1.0,
                }
            ],
            "counters": {"sweep_candidates_found": 1},
            "rejected_reasons": {},
        },
    )
    monkeypatch.setattr(sg, "calculate_displacement_velocity", lambda *_args, **_kwargs: {"displacement": False, "ratio": 0.9})
    monkeypatch.setattr(
        sg,
        "apply_contextual_scoring",
        lambda *_args, **_kwargs: {
            "allowed": True,
            "final_score": 75.0,
            "sl_buffer_multiplier": 1.0,
            "dxy_context": {"applied": False, "unavailable": False},
        },
    )
    monkeypatch.setattr(
        sg.config,
        "load",
        lambda: {
            "strategy": {
                "score_threshold": 60,
                "sell_signals_enabled": False,
                "local_structure_gate_enabled": True,
                "local_score_gate_skip_when_context_available": True,
            }
        },
    )
    df = _mk_df()
    signals = sg.generate_signals("EURUSD", df)

    assert len(signals) >= 1
    assert int(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("local_score_gate_soft_pass_count", 0)) >= 1


def test_local_score_soft_pass_blocked_by_max_gap(monkeypatch):
    _patch_common(monkeypatch)
    monkeypatch.setattr(sg, "detect_structure", lambda _df, _sw: {"state": "bullish"})
    monkeypatch.setattr(
        sg,
        "collect_sweep_candidates",
        lambda *_args, **_kwargs: {
            "candidates": [
                {
                    "source": "EQL",
                    "swept_level_price": 1.0990,
                    "sweep_idx": 10,
                    "return_idx": 11,
                    "formed_idx": 8,
                    "distance_to_level": 0.00005,
                    "volume_confirmed": False,
                    "divergence": False,
                    "divergence_score": 0.0,
                    "price_ratio": 1.0,
                    "volume_ratio": 1.0,
                }
            ],
            "counters": {"sweep_candidates_found": 1},
            "rejected_reasons": {},
        },
    )
    monkeypatch.setattr(sg, "calculate_displacement_velocity", lambda *_args, **_kwargs: {"displacement": False, "ratio": 0.9})
    monkeypatch.setattr(
        sg,
        "apply_contextual_scoring",
        lambda *_args, **_kwargs: {
            "allowed": True,
            "final_score": 90.0,
            "sl_buffer_multiplier": 1.0,
            "dxy_context": {"applied": False, "unavailable": False},
        },
    )
    monkeypatch.setattr(
        sg.config,
        "load",
        lambda: {
            "strategy": {
                "score_threshold": 60,
                "sell_signals_enabled": False,
                "local_structure_gate_enabled": True,
                "local_score_gate_skip_when_context_available": True,
                "local_score_soft_pass_max_gap": 5,  # score=40 -> gap=20, must block
            }
        },
    )
    df = _mk_df()
    signals = sg.generate_signals("EURUSD", df)

    assert signals == []
    assert int(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("local_score_gate_soft_gap_block_count", 0)) >= 1


def test_local_score_soft_pass_blocked_by_min_context_score(monkeypatch):
    _patch_common(monkeypatch)
    monkeypatch.setattr(sg, "detect_structure", lambda _df, _sw: {"state": "bullish"})
    monkeypatch.setattr(
        sg,
        "collect_sweep_candidates",
        lambda *_args, **_kwargs: {
            "candidates": [
                {
                    "source": "EQL",
                    "swept_level_price": 1.0990,
                    "sweep_idx": 10,
                    "return_idx": 11,
                    "formed_idx": 8,
                    "distance_to_level": 0.00005,
                    "volume_confirmed": False,
                    "divergence": False,
                    "divergence_score": 0.0,
                    "price_ratio": 1.0,
                    "volume_ratio": 1.0,
                }
            ],
            "counters": {"sweep_candidates_found": 1},
            "rejected_reasons": {},
        },
    )
    monkeypatch.setattr(sg, "calculate_displacement_velocity", lambda *_args, **_kwargs: {"displacement": False, "ratio": 0.9})
    monkeypatch.setattr(
        sg,
        "apply_contextual_scoring",
        lambda *_args, **_kwargs: {
            "allowed": True,
            "final_score": 65.0,  # below min_context_final_score
            "sl_buffer_multiplier": 1.0,
            "dxy_context": {"applied": False, "unavailable": False},
        },
    )
    monkeypatch.setattr(
        sg.config,
        "load",
        lambda: {
            "strategy": {
                "score_threshold": 60,
                "sell_signals_enabled": False,
                "local_structure_gate_enabled": True,
                "local_score_gate_skip_when_context_available": True,
                "local_score_soft_pass_max_gap": 100,
                "local_score_soft_pass_min_context_final_score": 70,
            }
        },
    )
    df = _mk_df()
    signals = sg.generate_signals("EURUSD", df)

    assert signals == []
    assert int(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("local_score_gate_soft_context_block_count", 0)) >= 1


def test_dynamic_local_threshold_disabled_uses_base_threshold(monkeypatch):
    _patch_common(monkeypatch)
    monkeypatch.setattr(sg, "detect_structure", lambda _df, _sw: {"state": "bullish"})
    monkeypatch.setattr(sg, "analyze_volatility", lambda _df: {"regime": "QUIET", "atr": 0.0010})
    monkeypatch.setattr(
        sg,
        "collect_sweep_candidates",
        lambda *_args, **_kwargs: {
            "candidates": [
                {
                    "source": "EQL",
                    "swept_level_price": 1.0990,
                    "sweep_idx": 10,
                    "return_idx": 11,
                    "formed_idx": 8,
                    "distance_to_level": 0.00005,
                    "volume_confirmed": False,
                    "divergence": True,  # score=45
                    "divergence_score": 0.8,
                    "price_ratio": 1.0,
                    "volume_ratio": 1.0,
                }
            ],
            "counters": {"sweep_candidates_found": 1},
            "rejected_reasons": {},
        },
    )
    monkeypatch.setattr(sg, "calculate_displacement_velocity", lambda *_args, **_kwargs: {"displacement": False, "ratio": 0.9})
    monkeypatch.setattr(
        sg.config,
        "load",
        lambda: {
            "strategy": {
                "score_threshold": 50,
                "sell_signals_enabled": False,
                "local_structure_gate_enabled": True,
                "local_score_gate_skip_when_context_available": False,
                "local_score_dynamic_threshold_enabled": False,
                "local_score_threshold_adjust_quiet": -10,
            }
        },
    )
    df = _mk_df()
    signals = sg.generate_signals("EURUSD", df)

    assert signals == []
    assert int(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("local_score_threshold_effective", -1)) == 50
    assert str(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("local_score_threshold_regime", "")) == "QUIET"


def test_dynamic_local_threshold_enabled_applies_quiet_adjust(monkeypatch):
    _patch_common(monkeypatch)
    monkeypatch.setattr(sg, "detect_structure", lambda _df, _sw: {"state": "bullish"})
    monkeypatch.setattr(sg, "analyze_volatility", lambda _df: {"regime": "QUIET", "atr": 0.0010})
    monkeypatch.setattr(
        sg,
        "collect_sweep_candidates",
        lambda *_args, **_kwargs: {
            "candidates": [
                {
                    "source": "EQL",
                    "swept_level_price": 1.0990,
                    "sweep_idx": 10,
                    "return_idx": 11,
                    "formed_idx": 8,
                    "distance_to_level": 0.00005,
                    "volume_confirmed": False,
                    "divergence": True,  # score=45
                    "divergence_score": 0.8,
                    "price_ratio": 1.0,
                    "volume_ratio": 1.0,
                }
            ],
            "counters": {"sweep_candidates_found": 1},
            "rejected_reasons": {},
        },
    )
    monkeypatch.setattr(sg, "calculate_displacement_velocity", lambda *_args, **_kwargs: {"displacement": False, "ratio": 0.9})
    monkeypatch.setattr(
        sg.config,
        "load",
        lambda: {
            "strategy": {
                "score_threshold": 50,
                "sell_signals_enabled": False,
                "local_structure_gate_enabled": True,
                "local_score_gate_skip_when_context_available": False,
                "local_score_dynamic_threshold_enabled": True,
                "local_score_threshold_adjust_quiet": -10,
            }
        },
    )
    df = _mk_df()
    signals = sg.generate_signals("EURUSD", df)

    assert len(signals) >= 1
    assert int(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("local_score_threshold_effective", -1)) == 40
    assert int(sg.LAST_STRATEGY_GATE_DIAGNOSTICS.get("local_score_threshold_adjust", 0)) == -10
