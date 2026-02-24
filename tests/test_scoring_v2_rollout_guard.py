from types import SimpleNamespace

import pandas as pd

from core.scoring_v2 import ScoringV2Breakdown, safe_process_scoring_v2


def _mk_signal(final_rank: float, setup_level: float):
    return SimpleNamespace(
        symbol="EURUSD",
        direction="buy",
        setup_type="TEST",
        setup_level=float(setup_level),
        entry_price=float(setup_level),
        scoring_v2=ScoringV2Breakdown(
            quality_score_0_100=float(final_rank),
            confidence_0_1=0.8,
            final_rank_score_0_100=float(final_rank),
            components=[],
            confidence_factors=[],
            reason_codes=["SCORING_V2_COMPUTED"],
        ),
    )


def test_rollout_guard_forces_shadow_before_min_cycles():
    signals = [_mk_signal(80.0, 1.1002), _mk_signal(40.0, 1.1001)]
    runtime = {
        "symbol": "EURUSD",
        "current_bar_index": 10,
        "current_time": pd.Timestamp("2026-01-01T02:30:00Z"),
        "selection_state": {},
    }
    cfg = {
        "strategy": {
            "scoring_v2_selection_enabled": True,
            "scoring_v2_production_enabled": True,
            "scoring_v2_shadow_mode": False,
            "scoring_v2_top_n_per_cycle": 1,
            "scoring_v2_selection_scope": "PER_SYMBOL",
            "scoring_v2_rollout_guard_enabled": True,
            "scoring_v2_rollout_shadow_min_cycles": 5,
            "scoring_v2_rollout_min_v2_selected": 1,
            "scoring_v2_rollout_max_fallback_rate": 1.0,
        }
    }
    selected, meta = safe_process_scoring_v2(signals, cfg, runtime)
    assert selected == signals
    assert bool(meta.get("shadow_mode", False)) is True
    assert bool(meta.get("rollout_guard_forced_shadow", False)) is True


def test_rollout_guard_allows_production_after_requirements_met():
    signals = [_mk_signal(90.0, 1.1003), _mk_signal(50.0, 1.1001)]
    runtime = {
        "symbol": "EURUSD",
        "current_bar_index": 11,
        "current_time": pd.Timestamp("2026-01-01T02:45:00Z"),
        "selection_state": {},
        "rollout_cycles": 10,
        "rollout_v2_selected": 10,
        "rollout_fallback_count": 0,
    }
    cfg = {
        "strategy": {
            "scoring_v2_selection_enabled": True,
            "scoring_v2_production_enabled": True,
            "scoring_v2_shadow_mode": False,
            "scoring_v2_top_n_per_cycle": 1,
            "scoring_v2_selection_scope": "PER_SYMBOL",
            "scoring_v2_rollout_guard_enabled": True,
            "scoring_v2_rollout_shadow_min_cycles": 5,
            "scoring_v2_rollout_min_v2_selected": 3,
            "scoring_v2_rollout_max_fallback_rate": 0.5,
        }
    }
    selected, meta = safe_process_scoring_v2(signals, cfg, runtime)
    assert len(selected) == 1
    assert float(selected[0].scoring_v2.final_rank_score_0_100) == 90.0
    assert bool(meta.get("production_enabled_effective", False)) is True
