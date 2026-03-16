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


__all__ = [
    "build_summary",
    "build_stage_trace_rows",
    "build_dump_path",
    "dump_unified_setup",
]
