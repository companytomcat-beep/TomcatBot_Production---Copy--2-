"""Telemetry helpers for blueprint v2."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .fusion_contracts import FusionDiagnostics, FusionSetup


def build_emitted_signal_snapshot(signal: Optional[Any]) -> Dict[str, Any]:
    if signal is None:
        return {}
    tp_targets = []
    for value in list(getattr(signal, "tp_targets", []) or []):
        if value is None:
            tp_targets.append(None)
            continue
        tp_targets.append(float(value))
    return {
        "direction": str(getattr(signal, "direction", "") or ""),
        "entry": float(getattr(signal, "entry_price", 0.0) or 0.0),
        "sl": float(getattr(signal, "sl", 0.0) or 0.0),
        "tp1": float(getattr(signal, "tp", 0.0) or 0.0),
        "tp_targets": tp_targets,
        "rr": float(getattr(signal, "blueprint_rr", 0.0) or 0.0),
        "setup_rr": float(getattr(signal, "blueprint_rr", 0.0) or 0.0),
        "confidence_score": float(getattr(signal, "confidence_score", 0.0) or 0.0),
        "risk_scale_factor": float(getattr(signal, "risk_scale_factor", 0.0) or 0.0),
        "setup_type": str(getattr(signal, "setup_type", "") or ""),
        "signal_id": str(getattr(signal, "signal_id", "") or ""),
        "rearm_key": str(getattr(signal, "rearm_key", "") or ""),
        "setup_family_key": str(getattr(signal, "setup_family_key", "") or ""),
        "entry_anchor_mode": str(getattr(signal, "entry_anchor_mode", "") or ""),
        "blueprint_engine_version": str(getattr(signal, "blueprint_engine_version", "") or ""),
        "sl_source": str(getattr(signal, "sl_source", "") or ""),
        "tp_sources": [str(x) for x in list(getattr(signal, "tp_sources", []) or [])],
    }


def build_shadow_diff(
    *,
    v1_signals: List[Any],
    v2_signals: List[Any],
    v1_state: Optional[str],
    v2_setup: FusionSetup,
) -> Dict[str, Any]:
    v1_sig = v1_signals[0] if v1_signals else None
    v2_sig = v2_signals[0] if v2_signals else None
    diff: Dict[str, Any] = {
        "v1_count": int(len(v1_signals or [])),
        "v2_count": int(len(v2_signals or [])),
        "v1_state": str(v1_state or ""),
        "v2_state": str(v2_setup.status or ""),
        "v2_reasons": list(getattr(v2_setup, "reasons", []) or []),
        "accepted_changed": bool(len(v1_signals or []) != len(v2_signals or [])),
        "v1_signal_snapshot": build_emitted_signal_snapshot(v1_sig),
        "v2_signal_snapshot": build_emitted_signal_snapshot(v2_sig),
    }
    if v1_sig is not None and v2_sig is not None:
        diff["direction_changed"] = str(getattr(v1_sig, "direction", "") or "") != str(getattr(v2_sig, "direction", "") or "")
        diff["entry_delta"] = abs(float(getattr(v1_sig, "entry_price", 0.0) or 0.0) - float(getattr(v2_sig, "entry_price", 0.0) or 0.0))
        diff["sl_delta"] = abs(float(getattr(v1_sig, "sl", 0.0) or 0.0) - float(getattr(v2_sig, "sl", 0.0) or 0.0))
        diff["tp_delta"] = abs(float(getattr(v1_sig, "tp", 0.0) or 0.0) - float(getattr(v2_sig, "tp", 0.0) or 0.0))
    return diff


def diagnostics_to_dict(diag: FusionDiagnostics) -> Dict[str, Any]:
    return diag.to_dict()
