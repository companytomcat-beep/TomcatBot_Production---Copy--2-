"""Blueprint runtime entry point (v2 only)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from core.exception_hygiene import record_exception
from core.strategy_blueprint.fusion_runtime import generate_blueprint_signals_v2

from .data_bundle import (
    LAST_BLUEPRINT_DIAGNOSTICS,
    build_data_bundle,
    is_primary_strategy_enabled,
    module_toggle_enabled,
    signal_effective_risk_percent,
    slice_frames_to_time,
    snapshot_blueprint_diagnostics,
)

def _set_blueprint_diag(**kwargs: Any) -> None:
    LAST_BLUEPRINT_DIAGNOSTICS.clear()
    LAST_BLUEPRINT_DIAGNOSTICS.update(kwargs)


def generate_runtime_signals(
    *,
    symbol: str,
    frames_by_tf: Dict[str, pd.DataFrame],
    cfg: Dict[str, Any],
    symbol_info: Optional[Dict[str, Any]] = None,
    logger: Optional[logging.Logger] = None,
    bar_time: Optional[Any] = None,
) -> Tuple[List[Any], Optional[Any]]:
    lg = logger or logging.getLogger(__name__)
    if not is_primary_strategy_enabled(cfg):
        _set_blueprint_diag(
            detected_count=0,
            accepted_count=0,
            state="DISABLED",
            reason="BLUEPRINT_DISABLED",
            symbol=str(symbol),
        )
        lg.warning("[BLUEPRINT] symbol=%s strategy disabled", symbol)
        return [], None

    bp_cfg = cfg.get("strategy_blueprint", {}) if isinstance(cfg, dict) else {}
    engine_version = str(bp_cfg.get("engine_version", "v2_active") or "v2_active").strip().lower()
    if engine_version in {"v1", "v2_shadow"}:
        lg.warning(
            "[BLUEPRINT] engine_version=%s is removed; using v2_active",
            engine_version,
        )
        engine_version = "v2_active"

    try:
        v2_signals, v2_setup, v2_diag = generate_blueprint_signals_v2(
            symbol=symbol,
            frames_by_tf=frames_by_tf,
            cfg=cfg,
            symbol_info=symbol_info,
            logger=lg,
            bar_time=bar_time,
        )
    except Exception:
        record_exception(
            "core.strategy_blueprint.runtime_bridge.generate_runtime_signals",
            operation="generate_blueprint_signals_v2",
            logger=lg,
            symbol=str(symbol),
            timeframe="M15",
            recoverable=True,
        )
        _set_blueprint_diag(
            detected_count=0,
            accepted_count=0,
            state="ERROR",
            reason="BLUEPRINT_V2_EXCEPTION",
            symbol=str(symbol),
            engine_version=engine_version,
        )
        return [], None

    _set_blueprint_diag(
        detected_count=1 if v2_setup is not None else 0,
        accepted_count=len(v2_signals or []),
        state=str(getattr(v2_setup, "status", "NO_TRADE") or "NO_TRADE"),
        reason="SIGNAL_ACCEPTED"
        if v2_signals
        else ",".join(list(getattr(v2_setup, "reasons", []) or [])[:3]) or "NO_TRADE",
        symbol=str(symbol),
        engine_version=engine_version,
        fusion=v2_diag,
        module_snapshots=(v2_diag or {}).get("context", {}),
        fusion_setup_snapshot=(v2_diag or {}).get("setup", {}),
        orchestrator_snapshot=(v2_diag or {}).get("setup", {}),
        emitted_signal_snapshot=(v2_diag or {}).get("emitted_signal_snapshot", {}),
        final_decision_snapshot=(v2_diag or {}).get("setup", {}),
    )
    return v2_signals, v2_setup


__all__ = [
    "LAST_BLUEPRINT_DIAGNOSTICS",
    "build_data_bundle",
    "generate_runtime_signals",
    "is_primary_strategy_enabled",
    "module_toggle_enabled",
    "signal_effective_risk_percent",
    "slice_frames_to_time",
    "snapshot_blueprint_diagnostics",
    "_set_blueprint_diag",
]
