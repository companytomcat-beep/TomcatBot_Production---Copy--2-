"""Deterministic state transitions for Strategy Blueprint orchestration."""

from __future__ import annotations

from typing import Optional


STATE_OBSERVATION = "OBSERVATION"
STATE_SETUP_DETECTED = "SETUP_DETECTED"
STATE_ARMED = "ARMED"
STATE_EXECUTE_READY = "EXECUTE_READY"
STATE_NO_TRADE = "NO_TRADE"
STATE_IN_TRADE = "IN_TRADE"
STATE_COOLDOWN = "COOLDOWN"


def evaluate_unified_state(
    *,
    hard_veto: bool,
    avandra_score: int,
    avandra_status: str,
    itee_vetoed: bool,
    ghost_sl: Optional[float],
    ghost_risk_status: str,
    size_factor: float,
) -> str:
    if bool(hard_veto):
        return STATE_NO_TRADE

    status = str(avandra_status or "").upper()
    if status == "NO-TRADE":
        return STATE_NO_TRADE

    if status not in {"SET-READY", "CONDITIONAL"}:
        return STATE_OBSERVATION

    state = STATE_SETUP_DETECTED
    if not bool(itee_vetoed):
        state = STATE_ARMED

    risk_ok_or_reduced = str(ghost_risk_status or "OK").upper() == "OK" or float(size_factor) < 1.0
    if state == STATE_ARMED and ghost_sl is not None and risk_ok_or_reduced:
        state = STATE_EXECUTE_READY

    return state


__all__ = [
    "STATE_OBSERVATION",
    "STATE_SETUP_DETECTED",
    "STATE_ARMED",
    "STATE_EXECUTE_READY",
    "STATE_NO_TRADE",
    "STATE_IN_TRADE",
    "STATE_COOLDOWN",
    "evaluate_unified_state",
]
