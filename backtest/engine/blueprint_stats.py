"""Blueprint diagnostics aggregation for backtest runtime stats."""
from __future__ import annotations

from typing import Any, Dict


def accumulate_blueprint_stage_profile(runtime_stats: Dict[str, Any], bp_diag: Dict[str, Any]) -> None:
    if not isinstance(runtime_stats, dict) or not isinstance(bp_diag, dict):
        return
    profile = runtime_stats.get("blueprint_stage_profile", {})
    if not isinstance(profile, dict):
        profile = {}
    stage_trace = list(bp_diag.get("stage_trace", []) or [])
    if not stage_trace:
        runtime_stats["blueprint_stage_profile"] = profile
        return

    runtime_stats["blueprint_generation_calls"] = int(runtime_stats.get("blueprint_generation_calls", 0) or 0) + 1
    total_elapsed = float(bp_diag.get("generation_elapsed_ms", 0.0) or 0.0)
    runtime_stats["blueprint_generation_elapsed_ms_total"] = float(
        runtime_stats.get("blueprint_generation_elapsed_ms_total", 0.0) or 0.0
    ) + total_elapsed
    runtime_stats["blueprint_generation_elapsed_ms_max"] = max(
        float(runtime_stats.get("blueprint_generation_elapsed_ms_max", 0.0) or 0.0),
        total_elapsed,
    )
    calls = int(runtime_stats.get("blueprint_generation_calls", 0) or 0)
    runtime_stats["blueprint_generation_elapsed_ms_avg"] = (
        float(runtime_stats.get("blueprint_generation_elapsed_ms_total", 0.0) or 0.0) / float(calls)
        if calls > 0
        else 0.0
    )

    for stage in stage_trace:
        if not isinstance(stage, dict):
            continue
        stage_name = str(stage.get("stage") or "").strip() or "UNKNOWN"
        stage_status = str(stage.get("status") or "").strip() or "UNKNOWN"
        elapsed_ms = float(stage.get("elapsed_ms", 0.0) or 0.0)
        node = profile.get(stage_name, {})
        if not isinstance(node, dict):
            node = {}
        node["count"] = int(node.get("count", 0) or 0) + 1
        node["total_elapsed_ms"] = float(node.get("total_elapsed_ms", 0.0) or 0.0) + elapsed_ms
        node["max_elapsed_ms"] = max(float(node.get("max_elapsed_ms", 0.0) or 0.0), elapsed_ms)
        node["avg_elapsed_ms"] = float(node["total_elapsed_ms"]) / float(node["count"])
        status_hist = node.get("status_histogram", {})
        if not isinstance(status_hist, dict):
            status_hist = {}
        status_hist[stage_status] = int(status_hist.get(stage_status, 0) or 0) + 1
        node["status_histogram"] = status_hist
        profile[stage_name] = node
    runtime_stats["blueprint_stage_profile"] = profile
