"""Strategy Blueprint Orchestrator (skeleton, deterministic, side-effect safe)."""

from __future__ import annotations

from dataclasses import dataclass, replace
import logging
import time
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


def _bundle_counts(bundle: DataBundle) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for tf, candles in (bundle.timeframes or {}).items():
        out[str(tf)] = int(len(candles or []))
    return out


def _append_stage_trace(
    stage_trace: list[Dict[str, Any]],
    *,
    stage: str,
    started: float,
    status: str,
    detail: Optional[Dict[str, Any]] = None,
) -> None:
    row: Dict[str, Any] = {
        "stage": str(stage),
        "status": str(status),
        "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 3),
    }
    if isinstance(detail, dict) and detail:
        row["detail"] = detail
    stage_trace.append(row)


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
        "stage_trace_enabled": bool(src.get("stage_trace_enabled", False)),
        "runtime_profile_enabled": bool(src.get("runtime_profile_enabled", False)),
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
    collect_trace = bool(bp.get("stage_trace_enabled", False) or bp.get("runtime_profile_enabled", False))
    sanitize_started = time.perf_counter()
    clean = sanitize_data_bundle(data_bundle)
    stage_trace: list[Dict[str, Any]] = []
    clean_counts = _bundle_counts(clean)
    if collect_trace:
        _append_stage_trace(
            stage_trace,
            stage="sanitize_data_bundle",
            started=sanitize_started,
            status="OK",
            detail={
                "asset": str(clean.asset),
                "timeframes": clean_counts,
                "entry_price": None if clean.entry_price is None else float(clean.entry_price),
            },
        )

    itee_enabled = _module_enabled(cfg, "itee")
    avandra_enabled = _module_enabled(cfg, "avandra")
    wall_enabled = _module_enabled(cfg, "wall_hunter")
    ghost_enabled = _module_enabled(cfg, "ghost_sl")

    itee = neutral_itee_stub()
    itee_started = time.perf_counter()
    if itee_enabled and callable(runners.run_itee):
        itee = runners.run_itee(clean)
        itee_status = "OK"
    else:
        itee_status = "SKIPPED_DISABLED" if not itee_enabled else "SKIPPED_RUNNER_MISSING"
    if collect_trace:
        _append_stage_trace(
            stage_trace,
            stage="itee",
            started=itee_started,
            status=itee_status,
            detail={
                "phase": str(itee.phase),
                "tes": float(itee.tes),
                "labels": dict(itee.labels or {}),
                "data_error": bool(itee.data_error),
                "choppy": bool(itee.choppy),
                "uncertain_regime": bool(itee.uncertain_regime),
            },
        )

    avandra = neutral_avandra_stub()
    avandra_started = time.perf_counter()
    if avandra_enabled and callable(runners.run_avandra):
        avandra = runners.run_avandra(clean)
        avandra_status = "OK"
    else:
        avandra_status = "SKIPPED_DISABLED" if not avandra_enabled else "SKIPPED_RUNNER_MISSING"
    if collect_trace:
        _append_stage_trace(
            stage_trace,
            stage="avandra",
            started=avandra_started,
            status=avandra_status,
            detail={
                "status": str(avandra.status),
                "side": str(avandra.side),
                "score": int(avandra.score or 0),
                "killzone": str(avandra.killzone),
                "data_error": bool(avandra.data_error),
            },
        )

    score_ready = _avandra_supports_execution(avandra)

    wall = neutral_wall_hunter_stub()
    wall_started = time.perf_counter()
    if wall_enabled and score_ready and callable(runners.run_wall_hunter):
        wall = runners.run_wall_hunter(clean)
        wall_status = "OK"
    elif not wall_enabled:
        wall_status = "SKIPPED_DISABLED"
    elif not score_ready:
        wall_status = "SKIPPED_SCORE_NOT_READY"
    else:
        wall_status = "SKIPPED_RUNNER_MISSING"
    if collect_trace:
        _append_stage_trace(
            stage_trace,
            stage="wall_hunter",
            started=wall_started,
            status=wall_status,
            detail={
                "targets": int(len(wall.targets or [])),
                "pools": int(len(wall.pools or [])),
                "poi": int(len(wall.poi or [])),
                "data_error": bool(wall.data_error),
            },
        )

    ghost = neutral_ghost_sl_stub()
    ghost_started = time.perf_counter()
    if ghost_enabled and score_ready and callable(runners.run_ghost_sl):
        provisional_entry = _resolve_entry(clean, avandra)
        if provisional_entry is not None and clean.entry_price is None:
            ghost_bundle = replace(clean, entry_price=float(provisional_entry))
        else:
            ghost_bundle = clean
        ghost = runners.run_ghost_sl(ghost_bundle)
        ghost_status = "OK"
    elif not ghost_enabled:
        ghost_status = "SKIPPED_DISABLED"
    elif not score_ready:
        ghost_status = "SKIPPED_SCORE_NOT_READY"
    else:
        ghost_status = "SKIPPED_RUNNER_MISSING"
    if collect_trace:
        _append_stage_trace(
            stage_trace,
            stage="ghost_sl",
            started=ghost_started,
            status=ghost_status,
            detail={
                "sl": None if ghost.sl is None else float(ghost.sl),
                "risk_pct": None if ghost.risk_pct is None else float(ghost.risk_pct),
                "risk_status": str(ghost.risk_status),
                "data_error": bool(ghost.data_error),
            },
        )

    conflict_started = time.perf_counter()
    decision = apply_conflict_rules(
        itee=itee,
        avandra=avandra,
        ghost=ghost,
        mode=str(bp["mode"]),
        min_size_factor=float(bp["min_size_factor"]),
    )
    if collect_trace:
        _append_stage_trace(
            stage_trace,
            stage="conflict_rules",
            started=conflict_started,
            status="OK",
            detail={
                "hard_veto": bool(decision.hard_veto),
                "size_factor": float(decision.size_factor),
                "vetoes": dict(decision.vetoes or {}),
                "reasons": list(decision.reasons or []),
            },
        )

    side = _normalized_side(avandra.side)
    entry = _resolve_entry(clean, avandra)
    sl = float(ghost.sl) if ghost.sl is not None else (
        float(avandra.suggested_sl) if avandra.suggested_sl is not None else None
    )
    tp = _resolve_tp3(avandra)
    rr = compute_rr(side=side, entry=entry, sl=sl, tp1=tp[0])
    state_started = time.perf_counter()
    state = evaluate_unified_state(
        hard_veto=bool(decision.hard_veto),
        avandra_score=int(avandra.score or 0),
        avandra_status=str(avandra.status or ""),
        itee_vetoed=bool(decision.vetoes.get("data_error", False) or decision.vetoes.get("choppy", False)),
        ghost_sl=sl,
        ghost_risk_status=str(ghost.risk_status or "OK"),
        size_factor=float(decision.size_factor),
    )
    if collect_trace:
        _append_stage_trace(
            stage_trace,
            stage="state_machine",
            started=state_started,
            status="OK",
            detail={
                "state": str(state),
                "avandra_status": str(avandra.status),
                "side": str(side),
                "rr": None if rr is None else float(rr),
            },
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
        diagnostics={
            "stage_trace": stage_trace if collect_trace else [],
            "stage_timing_ms": {
                str(row.get("stage")): float(row.get("elapsed_ms", 0.0) or 0.0) for row in stage_trace
            } if collect_trace else {},
            "clean_timeframes": clean_counts,
        },
    )

    if bool(bp["shadow_mode"]):
        telemetry.dump_unified_setup(setup, bp, logger=lg)
        lg.info("%s", telemetry.build_summary(setup))

    return setup


__all__ = [
    "BlueprintRunners",
    "run_blueprint",
]
