"""Telemetry helpers for Strategy Blueprint shadow mode."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from .contracts import UnifiedSetup


def build_summary(setup: UnifiedSetup) -> str:
    reason = setup.reasons[0] if setup.reasons else "NONE"
    return (
        f"[BP] asset={setup.asset} ts={setup.ts_utc} state={setup.state} side={setup.side} "
        f"size={setup.size_factor:.3f} rr={setup.rr} reason={reason}"
    )


def build_dump_path(setup: UnifiedSetup, cfg: Dict[str, Any]) -> Path:
    base = Path(str(cfg.get("dump_path", "backtest/output")))
    dt = datetime.fromtimestamp(int(setup.ts_utc), tz=timezone.utc).strftime("%Y%m%d_%H%M%S")
    return base / "strategy_blueprint" / f"{setup.asset}_{dt}.json"


def dump_unified_setup(setup: UnifiedSetup, cfg: Dict[str, Any], logger: Optional[logging.Logger] = None) -> Optional[str]:
    if not bool(cfg.get("dump_json", True)):
        return None
    out_path = build_dump_path(setup, cfg)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = setup.to_dict()
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if logger is not None:
        logger.info("[BP] shadow dump saved: %s", out_path)
    return str(out_path)


def build_stage_trace_rows(
    diag: Dict[str, Any],
    *,
    bar_time: Optional[Any] = None,
    symbol: Optional[str] = None,
) -> list[Dict[str, Any]]:
    stage_trace = list(diag.get("stage_trace", []) or []) if isinstance(diag, dict) else []
    if not stage_trace:
        return []
    final_symbol = str(symbol or diag.get("symbol") or "").upper()
    final_time = bar_time if bar_time is not None else diag.get("bar_time")
    final_reason = str(diag.get("reason") or "")
    final_state = str(diag.get("state") or "")
    detected = int(diag.get("detected_count", 0) or 0)
    accepted = int(diag.get("accepted_count", 0) or 0)
    generation_elapsed_ms = float(diag.get("generation_elapsed_ms", 0.0) or 0.0)

    rows: list[Dict[str, Any]] = []
    for idx, stage in enumerate(stage_trace, start=1):
        detail = stage.get("detail", {}) if isinstance(stage, dict) else {}
        detail_json = json.dumps(detail, ensure_ascii=False, sort_keys=True) if isinstance(detail, dict) else ""
        rows.append(
            {
                "time": final_time,
                "symbol": final_symbol,
                "final_state": final_state,
                "final_reason": final_reason,
                "detected_count": detected,
                "accepted_count": accepted,
                "generation_elapsed_ms": generation_elapsed_ms,
                "stage_index": int(idx),
                "stage": str(stage.get("stage") or ""),
                "stage_status": str(stage.get("status") or ""),
                "stage_elapsed_ms": float(stage.get("elapsed_ms", 0.0) or 0.0),
                "stage_detail_json": detail_json,
            }
        )
    return rows


def _json_cell(value: Any) -> str:
    if value is None:
        return ""
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def build_candle_audit_row(
    diag: Dict[str, Any],
    *,
    bar_time: Optional[Any] = None,
    symbol: Optional[str] = None,
) -> Dict[str, Any]:
    if not isinstance(diag, dict) or not diag:
        return {}

    module_snapshots = diag.get("module_snapshots", {})
    if not isinstance(module_snapshots, dict):
        module_snapshots = {}
    orchestrator_snapshot = diag.get("orchestrator_snapshot", {})
    if not isinstance(orchestrator_snapshot, dict):
        orchestrator_snapshot = {}
    final_decision = diag.get("final_decision_snapshot", {})
    if not isinstance(final_decision, dict):
        final_decision = {}
    emitted_signal = diag.get("emitted_signal_snapshot", {})
    if not isinstance(emitted_signal, dict):
        emitted_signal = {}
    final_decision_emitted = final_decision.get("emitted_signal", {})
    if not isinstance(final_decision_emitted, dict):
        final_decision_emitted = {}
    if not emitted_signal and final_decision_emitted:
        emitted_signal = final_decision_emitted

    itee = module_snapshots.get("itee", {})
    avandra = module_snapshots.get("avandra", {})
    ghost_sl = module_snapshots.get("ghost_sl", module_snapshots.get("ghost", {}))
    wall_hunter = module_snapshots.get("wall_hunter", module_snapshots.get("wall", {}))
    if not isinstance(itee, dict):
        itee = {}
    if not isinstance(avandra, dict):
        avandra = {}
    if not isinstance(ghost_sl, dict):
        ghost_sl = {}
    if not isinstance(wall_hunter, dict):
        wall_hunter = {}
    shadow_v1 = diag.get("shadow_v1", {})
    shadow_v2 = diag.get("shadow_v2", {})
    shadow_diff = diag.get("shadow_diff", {})
    if not isinstance(shadow_v1, dict):
        shadow_v1 = {}
    if not isinstance(shadow_v2, dict):
        shadow_v2 = {}
    if not isinstance(shadow_diff, dict):
        shadow_diff = {}

    final_symbol = str(symbol or diag.get("symbol") or "").upper()
    final_time = bar_time if bar_time is not None else diag.get("bar_time")
    final_reason = str(diag.get("reason") or "")
    final_state = str(diag.get("state") or "")
    final_direction = str(diag.get("direction") or "")
    detected = int(diag.get("detected_count", 0) or 0)
    accepted = int(diag.get("accepted_count", 0) or 0)
    generation_elapsed_ms = float(diag.get("generation_elapsed_ms", 0.0) or 0.0)
    itee_entry_ready = itee.get("entry_ready")
    if itee_entry_ready is None:
        itee_entry_ready = ""
    ghost_coherence_failed = ghost_sl.get("coherence_failed")
    if ghost_coherence_failed is None:
        ghost_coherence_failed = ""

    return {
        "time": final_time,
        "symbol": final_symbol,
        "engine_version": str(diag.get("engine_version") or ""),
        "final_state": final_state,
        "final_reason": final_reason,
        "final_direction": final_direction,
        "detected_count": detected,
        "accepted_count": accepted,
        "generation_elapsed_ms": generation_elapsed_ms,
        "itee_cache_hit": bool(diag.get("itee_cache_hit", False)),
        "orchestrator_state": str(orchestrator_snapshot.get("state") or orchestrator_snapshot.get("status") or ""),
        "orchestrator_side": str(orchestrator_snapshot.get("side") or ""),
        "orchestrator_rr": orchestrator_snapshot.get("rr"),
        "orchestrator_size_factor": orchestrator_snapshot.get("size_factor"),
        "orchestrator_entry": orchestrator_snapshot.get("entry"),
        "orchestrator_sl": orchestrator_snapshot.get("sl"),
        "orchestrator_tp1": (
            list(orchestrator_snapshot.get("tp", []) or [None])[0]
            if isinstance(orchestrator_snapshot.get("tp"), list)
            else None
        ),
        "emitted_signal_direction": str(emitted_signal.get("direction") or ""),
        "emitted_signal_entry": emitted_signal.get("entry"),
        "emitted_signal_sl": emitted_signal.get("sl"),
        "emitted_signal_tp1": emitted_signal.get("tp1"),
        "emitted_signal_rr": emitted_signal.get("rr"),
        "emitted_signal_setup_rr": emitted_signal.get("setup_rr"),
        "emitted_signal_risk_scale_factor": emitted_signal.get("risk_scale_factor"),
        "emitted_signal_confidence_score": emitted_signal.get("confidence_score"),
        "emitted_signal_id": str(emitted_signal.get("signal_id") or ""),
        "emitted_signal_rearm_key": str(emitted_signal.get("rearm_key") or ""),
        "emitted_signal_setup_family_key": str(emitted_signal.get("setup_family_key") or ""),
        "emitted_signal_setup_type": str(emitted_signal.get("setup_type") or ""),
        "emitted_signal_entry_anchor_mode": str(emitted_signal.get("entry_anchor_mode") or ""),
        "emitted_signal_blueprint_killzone": str(emitted_signal.get("blueprint_killzone") or ""),
        "emitted_signal_blueprint_bias": str(emitted_signal.get("blueprint_bias") or ""),
        "itee_phase": str(itee.get("phase") or itee.get("trend_phase") or ""),
        "itee_combined_bias": str(itee.get("combined_bias") or ""),
        "itee_entry_ready": itee_entry_ready,
        "itee_entry_reason": str(itee.get("entry_reason") or ""),
        "avandra_status": str(avandra.get("status") or ""),
        "avandra_side": str(avandra.get("side") or ""),
        "avandra_score": avandra.get("score"),
        "avandra_bias": str(avandra.get("bias") or ""),
        "avandra_h4_zone": str(avandra.get("h4_zone") or ""),
        "avandra_trap_type": str(avandra.get("trap_type") or ""),
        "avandra_flags_reason": str(avandra.get("flags_reason") or ""),
        "avandra_killzone": str(avandra.get("killzone") or ""),
        "ghost_sl": ghost_sl.get("sl", ghost_sl.get("selected_sl")),
        "ghost_risk_status": str(ghost_sl.get("risk_status") or ghost_sl.get("blocking_reason") or ""),
        "ghost_coherence_failed": ghost_coherence_failed,
        "wall_targets_count": int(len(wall_hunter.get("targets", []) or [])),
        "wall_poi_count": int(len(wall_hunter.get("poi", []) or [])),
        "wall_pools_count": int(len(wall_hunter.get("pools", []) or [])),
        "shadow_v1_state": str(shadow_diff.get("v1_state") or ""),
        "shadow_v2_state": str(shadow_diff.get("v2_state") or ""),
        "shadow_v1_count": shadow_diff.get("v1_count"),
        "shadow_v2_count": shadow_diff.get("v2_count"),
        "shadow_accepted_changed": shadow_diff.get("accepted_changed"),
        "shadow_direction_changed": shadow_diff.get("direction_changed"),
        "shadow_entry_delta": shadow_diff.get("entry_delta"),
        "shadow_sl_delta": shadow_diff.get("sl_delta"),
        "shadow_tp_delta": shadow_diff.get("tp_delta"),
        "reasons_json": _json_cell(diag.get("reasons", [])),
        "module_snapshots_json": _json_cell(module_snapshots),
        "orchestrator_json": _json_cell(orchestrator_snapshot),
        "final_decision_json": _json_cell(final_decision),
        "emitted_signal_json": _json_cell(emitted_signal),
        "shadow_diff_json": _json_cell(shadow_diff),
        "shadow_v1_json": _json_cell(shadow_v1),
        "shadow_v2_json": _json_cell(shadow_v2),
        "itee_json": _json_cell(itee),
        "avandra_json": _json_cell(avandra),
        "ghost_sl_json": _json_cell(ghost_sl),
        "wall_hunter_json": _json_cell(wall_hunter),
    }


__all__ = [
    "build_candle_audit_row",
    "build_summary",
    "build_stage_trace_rows",
    "build_dump_path",
    "dump_unified_setup",
]
