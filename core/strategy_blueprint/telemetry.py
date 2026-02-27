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


__all__ = [
    "build_summary",
    "build_dump_path",
    "dump_unified_setup",
]
