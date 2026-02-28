"""Strategy Blueprint Orchestrator (skeleton, deterministic, side-effect safe)."""

from __future__ import annotations

from dataclasses import dataclass, replace
import logging
from typing import Any, Callable, Dict, Optional

from . import telemetry
from .conflict_rules import apply_conflict_rules, compute_rr
from .contracts import (
    AvandraResultStub,
    DataBundle,
    GhostSLResultStub,
    ITEEResultStub,
    UnifiedSetup,
    WallHunterResultStub,
    neutral_avandra_stub,
    neutral_ghost_sl_stub,
    neutral_itee_stub,
    neutral_wall_hunter_stub,
)
from .state_machine import evaluate_unified_state
from .validation import sanitize_data_bundle


@dataclass(slots=True)
class BlueprintRunners:
    run_itee: Optional[Callable[[DataBundle], ITEEResultStub]] = None
    run_avandra: Optional[Callable[[DataBundle], AvandraResultStub]] = None
    run_ghost_sl: Optional[Callable[[DataBundle], GhostSLResultStub]] = None
    run_wall_hunter: Optional[Callable[[DataBundle], WallHunterResultStub]] = None


def _bp_cfg(cfg: Dict[str, Any]) -> Dict[str, Any]:
    src = cfg.get("strategy_blueprint", {}) if isinstance(cfg, dict) else {}
    if not isinstance(src, dict):
        src = {}
    return {
        "enabled": bool(src.get("enabled", False)),
        "shadow_mode": bool(src.get("shadow_mode", True)),
        "dump_json": bool(src.get("dump_json", True)),
        "dump_path": str(src.get("dump_path", "backtest/output")),
        "min_size_factor": float(src.get("min_size_factor", 0.25)),
        "mode": str(src.get("mode", "conservative")),
    }


def _module_enabled(cfg: Dict[str, Any], name: str) -> bool:
    mods = cfg.get("modules", {}) if isinstance(cfg, dict) else {}
    if not isinstance(mods, dict):
        return False
    node = mods.get(name, {})
    return bool(isinstance(node, dict) and node.get("enabled", False))


def _normalized_side(raw: str) -> str:
    d = str(raw or "NONE").upper()
    if d.startswith("B"):
        return "BUY"
    if d.startswith("S"):
        return "SELL"
    return "NONE"


def _resolve_entry(bundle: DataBundle, avandra: AvandraResultStub) -> Optional[float]:
    if bundle.entry_price is not None:
        return float(bundle.entry_price)
    zone = avandra.entry_zone
    if not isinstance(zone, dict):
        return None
    try:
        top = float(zone.get("top"))
        bottom = float(zone.get("bottom"))
        return (top + bottom) / 2.0
    except (TypeError, ValueError):
        return None


def _resolve_tp3(avandra: AvandraResultStub) -> list[Optional[float]]:
    raw = list(avandra.tp or [])
    out: list[Optional[float]] = []
    for item in raw[:3]:
        try:
            out.append(float(item))
        except (TypeError, ValueError):
            out.append(None)
    while len(out) < 3:
        out.append(None)
    return out


def _avandra_supports_execution(avandra: AvandraResultStub) -> bool:
    return str(avandra.status or "").upper() in {"SET-READY", "CONDITIONAL"}


def _resolve_ts_utc(bundle: DataBundle) -> int:
    best = 0
    for candles in (bundle.timeframes or {}).values():
        if candles:
            best = max(best, int(candles[-1].ts_utc))
    return int(best)


def run_blueprint(
    data_bundle: DataBundle,
    runners: BlueprintRunners,
    cfg: Dict[str, Any],
    *,
    logger: Optional[logging.Logger] = None,
) -> Optional[UnifiedSetup]:
    bp = _bp_cfg(cfg)
    if not bool(bp["enabled"]):
        return None

    lg = logger or logging.getLogger(__name__)
    clean = sanitize_data_bundle(data_bundle)

    itee_enabled = _module_enabled(cfg, "itee")
    avandra_enabled = _module_enabled(cfg, "avandra")
    wall_enabled = _module_enabled(cfg, "wall_hunter")
    ghost_enabled = _module_enabled(cfg, "ghost_sl")

    itee = neutral_itee_stub()
    if itee_enabled and callable(runners.run_itee):
        itee = runners.run_itee(clean)

    avandra = neutral_avandra_stub()
    if avandra_enabled and callable(runners.run_avandra):
        avandra = runners.run_avandra(clean)

    score_ready = _avandra_supports_execution(avandra)

    wall = neutral_wall_hunter_stub()
    if wall_enabled and score_ready and callable(runners.run_wall_hunter):
        wall = runners.run_wall_hunter(clean)

    ghost = neutral_ghost_sl_stub()
    if ghost_enabled and score_ready and callable(runners.run_ghost_sl):
        provisional_entry = _resolve_entry(clean, avandra)
        if provisional_entry is not None and clean.entry_price is None:
            ghost_bundle = replace(clean, entry_price=float(provisional_entry))
        else:
            ghost_bundle = clean
        ghost = runners.run_ghost_sl(ghost_bundle)

    decision = apply_conflict_rules(
        itee=itee,
        avandra=avandra,
        ghost=ghost,
        mode=str(bp["mode"]),
        min_size_factor=float(bp["min_size_factor"]),
    )

    side = _normalized_side(avandra.side)
    entry = _resolve_entry(clean, avandra)
    sl = float(ghost.sl) if ghost.sl is not None else (
        float(avandra.suggested_sl) if avandra.suggested_sl is not None else None
    )
    tp = _resolve_tp3(avandra)
    rr = compute_rr(side=side, entry=entry, sl=sl, tp1=tp[0])
    state = evaluate_unified_state(
        hard_veto=bool(decision.hard_veto),
        avandra_score=int(avandra.score or 0),
        avandra_status=str(avandra.status or ""),
        itee_vetoed=bool(decision.vetoes.get("data_error", False) or decision.vetoes.get("choppy", False)),
        ghost_sl=sl,
        ghost_risk_status=str(ghost.risk_status or "OK"),
        size_factor=float(decision.size_factor),
    )

    setup = UnifiedSetup(
        asset=clean.asset,
        ts_utc=_resolve_ts_utc(clean),
        state=state,
        side=side,
        entry=entry,
        entry_zone=avandra.entry_zone,
        sl=sl,
        tp=tp,
        rr=rr,
        size_factor=float(decision.size_factor),
        modules={
            "itee": itee,
            "avandra": avandra,
            "ghost_sl": ghost,
            "wall_hunter": wall,
        },
        vetoes=decision.vetoes,
        reasons=decision.reasons,
    )

    if bool(bp["shadow_mode"]):
        telemetry.dump_unified_setup(setup, bp, logger=lg)
        lg.info("%s", telemetry.build_summary(setup))

    return setup


__all__ = [
    "BlueprintRunners",
    "run_blueprint",
]
