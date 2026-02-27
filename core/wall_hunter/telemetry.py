"""Telemetry helpers for Wall Hunter."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .models import WallHunterResult


def _resolve_dump_path(base_path: str, symbol: str) -> Path:
    now = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return Path(base_path) / "wall_hunter" / f"{symbol}_{now}.json"


def dump_wall_hunter_result(
    result: WallHunterResult,
    *,
    base_path: str,
    symbol: str,
) -> Optional[str]:
    try:
        out = _resolve_dump_path(base_path, symbol)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(result.to_json(), encoding="utf-8")
        return str(out)
    except Exception:
        return None


def build_summary(symbol: str, result: WallHunterResult) -> str:
    meta = result.meta or {}
    trend = str(meta.get("trend_state", "UNKNOWN"))
    last_dir = str(meta.get("last_confirmed_direction", "UNKNOWN"))
    last_ev = result.structure_events[-1].type if result.structure_events else "NONE"
    active_obs = sum(1 for x in result.order_blocks if str(x.status) == "ACTIVE")
    active_fvgs = sum(1 for x in result.fvg_zones if str(x.status) in {"UNMITIGATED", "PARTIAL"})
    last_sweep = result.sweeps[-1].direction if result.sweeps else "NONE"
    target = result.projected_path.target_level
    return (
        f"[WALL_HUNTER] symbol={symbol} trend={trend} last_dir={last_dir} "
        f"last_event={last_ev} active_ob={active_obs} active_fvg={active_fvgs} "
        f"last_sweep={last_sweep} target={target}"
    )

