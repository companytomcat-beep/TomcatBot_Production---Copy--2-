from __future__ import annotations

from typing import Any, Dict, Tuple

REGIME_GATE_ALLOWED = "REGIME_ALLOWED"
REGIME_GATE_DISABLED = "REGIME_GATE_DISABLED"
REGIME_GATE_BLOCKED_NONE = "REGIME_GATE_BLOCKED_NONE"
REGIME_GATE_BLOCKED_DIRECTION = "REGIME_GATE_BLOCKED_DIRECTION"

_DEFAULT_POLICY = {
    "QUIET": "BOTH",
    "NORMAL": "BOTH",
    "VOLATILE": "BOTH",
    "EXTREME": "NONE",
}


def _norm_regime(value: Any) -> str:
    raw = str(value or "").strip().upper()
    if raw in ("QUIET", "NORMAL", "VOLATILE", "EXTREME"):
        return raw
    return "NORMAL"


def _norm_direction(value: Any) -> str:
    raw = str(value or "").strip().upper()
    if raw.startswith("B"):
        return "BUY"
    if raw.startswith("S"):
        return "SELL"
    return ""


def _norm_policy(value: Any) -> str:
    raw = str(value or "").strip().upper()
    if raw in ("BOTH", "NONE", "BUY_ONLY", "SELL_ONLY"):
        return raw
    return "BOTH"


def _resolve_policy(strategy_cfg: Dict[str, Any], regime: str) -> str:
    policy_map = strategy_cfg.get("regime_allowed_directions", {})
    if isinstance(policy_map, dict):
        val = policy_map.get(regime)
        if val is None:
            val = policy_map.get(regime.lower())
        if val is not None:
            return _norm_policy(val)
    return _DEFAULT_POLICY.get(regime, "BOTH")


def _combine_policies(global_policy: str, regime_policy: str) -> str:
    gp = _norm_policy(global_policy)
    rp = _norm_policy(regime_policy)
    if gp == "NONE" or rp == "NONE":
        return "NONE"
    if gp == "BOTH":
        return rp
    if rp == "BOTH":
        return gp
    if gp == rp:
        return gp
    return "NONE"


def evaluate_regime_gate(
    *,
    regime: Any,
    direction: Any,
    strategy_cfg: Dict[str, Any],
) -> Tuple[bool, str, Dict[str, Any]]:
    enabled = bool((strategy_cfg or {}).get("regime_gate_enabled", False))
    if not enabled:
        return True, REGIME_GATE_DISABLED, {"enabled": False}

    regime_norm = _norm_regime(regime)
    direction_norm = _norm_direction(direction)
    regime_policy = _resolve_policy(strategy_cfg or {}, regime_norm)
    global_policy = _norm_policy((strategy_cfg or {}).get("direction_mode", "BOTH"))
    policy = _combine_policies(global_policy, regime_policy)

    if policy == "NONE":
        return False, REGIME_GATE_BLOCKED_NONE, {
            "enabled": True,
            "regime": regime_norm,
            "policy": policy,
            "global_policy": global_policy,
            "regime_policy": regime_policy,
            "direction": direction_norm,
        }
    if direction_norm == "BUY" and policy == "SELL_ONLY":
        return False, REGIME_GATE_BLOCKED_DIRECTION, {
            "enabled": True,
            "regime": regime_norm,
            "policy": policy,
            "global_policy": global_policy,
            "regime_policy": regime_policy,
            "direction": direction_norm,
        }
    if direction_norm == "SELL" and policy == "BUY_ONLY":
        return False, REGIME_GATE_BLOCKED_DIRECTION, {
            "enabled": True,
            "regime": regime_norm,
            "policy": policy,
            "global_policy": global_policy,
            "regime_policy": regime_policy,
            "direction": direction_norm,
        }
    return True, REGIME_GATE_ALLOWED, {
        "enabled": True,
        "regime": regime_norm,
        "policy": policy,
        "global_policy": global_policy,
        "regime_policy": regime_policy,
        "direction": direction_norm,
    }


def bump_regime_gate_reject_stats(runtime_stats: Dict[str, Any], reason_code: str, regime: str, symbol: str) -> None:
    runtime_stats["regime_gate_blocks"] = int(runtime_stats.get("regime_gate_blocks", 0) or 0) + 1

    reason_hist = runtime_stats.get("regime_gate_reasons", {})
    key = str(reason_code or REGIME_GATE_ALLOWED)
    reason_hist[key] = int(reason_hist.get(key, 0) or 0) + 1
    runtime_stats["regime_gate_reasons"] = reason_hist

    regime_hist = runtime_stats.get("regime_gate_regime_counts", {})
    rg = _norm_regime(regime)
    regime_hist[rg] = int(regime_hist.get(rg, 0) or 0) + 1
    runtime_stats["regime_gate_regime_counts"] = regime_hist

    by_symbol = runtime_stats.get("regime_gate_blocks_by_symbol", {})
    sym = str(symbol or "").strip().upper()
    if sym:
        by_symbol[sym] = int(by_symbol.get(sym, 0) or 0) + 1
    runtime_stats["regime_gate_blocks_by_symbol"] = by_symbol


__all__ = [
    "REGIME_GATE_ALLOWED",
    "REGIME_GATE_DISABLED",
    "REGIME_GATE_BLOCKED_NONE",
    "REGIME_GATE_BLOCKED_DIRECTION",
    "evaluate_regime_gate",
    "bump_regime_gate_reject_stats",
]
