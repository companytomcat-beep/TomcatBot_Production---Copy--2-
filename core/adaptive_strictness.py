"""Adaptive strictness regulator for signal threshold (opt-in).

Purpose:
- Keep signal acceptance rate in a target band by nudging runtime score threshold.
- Never changes behavior unless explicitly enabled in config.
"""

from __future__ import annotations

from collections import deque
from typing import Any, Deque, Dict, Tuple


def _to_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _to_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except Exception:
        return float(default)


def update_adaptive_strictness(
    cfg: Dict[str, Any],
    *,
    cycle_detected: int,
    cycle_accepted: int,
    state: Dict[str, Any],
) -> Dict[str, Any]:
    """Update runtime score-threshold override using acceptance-rate feedback.

    Returns summary dict with fields:
      enabled, changed, threshold_before, threshold_after, accept_rate, reason
    """
    strategy_cfg = cfg.get("strategy", {}) if isinstance(cfg, dict) else {}
    enabled = bool(strategy_cfg.get("adaptive_strictness_enabled", False))

    base_threshold = _to_int(strategy_cfg.get("score_threshold", 70), 70)
    min_threshold = _to_int(strategy_cfg.get("adaptive_strictness_min_score_threshold", 45), 45)
    max_threshold = _to_int(strategy_cfg.get("adaptive_strictness_max_score_threshold", 85), 85)
    window_cycles = max(5, _to_int(strategy_cfg.get("adaptive_strictness_window_cycles", 100), 100))
    low_accept = max(0.0, min(1.0, _to_float(strategy_cfg.get("adaptive_strictness_low_accept_rate", 0.02), 0.02)))
    high_accept = max(low_accept, min(1.0, _to_float(strategy_cfg.get("adaptive_strictness_high_accept_rate", 0.12), 0.12)))
    relax_step = max(0, _to_int(strategy_cfg.get("adaptive_strictness_relax_step", 2), 2))
    tighten_step = max(0, _to_int(strategy_cfg.get("adaptive_strictness_tighten_step", 2), 2))

    # Ensure state containers.
    hist: Deque[Tuple[int, int]]
    if isinstance(state.get("history"), deque):
        hist = state["history"]
        if int(getattr(hist, "maxlen", 0) or 0) != int(window_cycles):
            hist = deque(hist, maxlen=window_cycles)
            state["history"] = hist
    else:
        hist = deque(maxlen=window_cycles)
        state["history"] = hist

    if not enabled:
        # Preserve legacy behavior by clearing any runtime override.
        strategy_cfg["score_threshold_runtime_override"] = None
        if isinstance(cfg, dict):
            cfg["strategy"] = strategy_cfg
        state["current_threshold"] = int(base_threshold)
        return {
            "enabled": False,
            "changed": False,
            "threshold_before": int(base_threshold),
            "threshold_after": int(base_threshold),
            "accept_rate": None,
            "reason": "DISABLED",
        }

    detected = max(0, int(cycle_detected or 0))
    accepted = max(0, int(cycle_accepted or 0))
    hist.append((detected, accepted))

    total_detected = 0
    total_accepted = 0
    for d, a in hist:
        total_detected += int(d)
        total_accepted += int(a)

    current_threshold = state.get("current_threshold")
    if current_threshold is None:
        override_cfg = strategy_cfg.get("score_threshold_runtime_override")
        if override_cfg is None:
            current_threshold = int(base_threshold)
        else:
            current_threshold = _to_int(override_cfg, base_threshold)
    current_threshold = max(min_threshold, min(max_threshold, int(current_threshold)))

    new_threshold = int(current_threshold)
    reason = "STABLE"
    accept_rate = None
    if total_detected > 0:
        accept_rate = float(total_accepted) / float(total_detected)
        if accept_rate < low_accept and relax_step > 0:
            new_threshold = max(min_threshold, int(current_threshold) - int(relax_step))
            reason = "RELAX_LOW_ACCEPT_RATE"
        elif accept_rate > high_accept and tighten_step > 0:
            new_threshold = min(max_threshold, int(current_threshold) + int(tighten_step))
            reason = "TIGHTEN_HIGH_ACCEPT_RATE"
    else:
        reason = "NO_DETECTED_SIGNALS"

    changed = bool(new_threshold != int(current_threshold))
    state["current_threshold"] = int(new_threshold)
    state["last_accept_rate"] = accept_rate
    state["last_reason"] = str(reason)

    # Keep override only when it differs from base; otherwise fall back to base config.
    if int(new_threshold) == int(base_threshold):
        strategy_cfg["score_threshold_runtime_override"] = None
    else:
        strategy_cfg["score_threshold_runtime_override"] = int(new_threshold)
    if isinstance(cfg, dict):
        cfg["strategy"] = strategy_cfg

    return {
        "enabled": True,
        "changed": bool(changed),
        "threshold_before": int(current_threshold),
        "threshold_after": int(new_threshold),
        "accept_rate": accept_rate,
        "reason": str(reason),
        "window_cycles": int(window_cycles),
        "low_accept_rate": float(low_accept),
        "high_accept_rate": float(high_accept),
        "detected_window": int(total_detected),
        "accepted_window": int(total_accepted),
    }
