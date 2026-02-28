from core.adaptive_strictness import update_adaptive_strictness


def test_adaptive_strictness_disabled_keeps_base_threshold():
    cfg = {
        "strategy": {
            "adaptive_strictness_enabled": False,
            "score_threshold": 70,
            "score_threshold_runtime_override": 65,
        }
    }
    state = {}
    out = update_adaptive_strictness(cfg, cycle_detected=10, cycle_accepted=1, state=state)
    assert out["enabled"] is False
    assert cfg["strategy"].get("score_threshold_runtime_override") is None


def test_adaptive_strictness_relaxes_threshold_on_low_accept_rate():
    cfg = {
        "strategy": {
            "adaptive_strictness_enabled": True,
            "score_threshold": 70,
            "adaptive_strictness_window_cycles": 10,
            "adaptive_strictness_low_accept_rate": 0.2,
            "adaptive_strictness_high_accept_rate": 0.8,
            "adaptive_strictness_relax_step": 3,
            "adaptive_strictness_tighten_step": 2,
            "adaptive_strictness_min_score_threshold": 50,
            "adaptive_strictness_max_score_threshold": 90,
        }
    }
    state = {}
    out = update_adaptive_strictness(cfg, cycle_detected=20, cycle_accepted=1, state=state)
    assert out["enabled"] is True
    assert out["changed"] is True
    assert out["threshold_after"] == 67
    assert cfg["strategy"].get("score_threshold_runtime_override") == 67


def test_adaptive_strictness_tightens_threshold_on_high_accept_rate():
    cfg = {
        "strategy": {
            "adaptive_strictness_enabled": True,
            "score_threshold": 60,
            "adaptive_strictness_window_cycles": 10,
            "adaptive_strictness_low_accept_rate": 0.1,
            "adaptive_strictness_high_accept_rate": 0.2,
            "adaptive_strictness_relax_step": 2,
            "adaptive_strictness_tighten_step": 4,
            "adaptive_strictness_min_score_threshold": 45,
            "adaptive_strictness_max_score_threshold": 90,
        }
    }
    state = {}
    out = update_adaptive_strictness(cfg, cycle_detected=10, cycle_accepted=8, state=state)
    assert out["enabled"] is True
    assert out["changed"] is True
    assert out["threshold_after"] == 64
    assert cfg["strategy"].get("score_threshold_runtime_override") == 64


def test_adaptive_strictness_rebuilds_history_when_window_changes():
    cfg = {
        "strategy": {
            "adaptive_strictness_enabled": True,
            "score_threshold": 70,
            "adaptive_strictness_window_cycles": 5,
            "adaptive_strictness_low_accept_rate": 0.2,
            "adaptive_strictness_high_accept_rate": 0.8,
            "adaptive_strictness_relax_step": 1,
            "adaptive_strictness_tighten_step": 1,
            "adaptive_strictness_min_score_threshold": 45,
            "adaptive_strictness_max_score_threshold": 90,
        }
    }
    state = {}
    update_adaptive_strictness(cfg, cycle_detected=10, cycle_accepted=1, state=state)
    cfg["strategy"]["adaptive_strictness_window_cycles"] = 8
    out = update_adaptive_strictness(cfg, cycle_detected=10, cycle_accepted=1, state=state)
    assert out["enabled"] is True
    assert state["history"].maxlen == 8
