"""Telemetry helpers for AVANDRA v9.1."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .models import AvandraResult


def _resolve_dump_path(base_path: str, symbol: str) -> Path:
    root = Path(base_path)
    now = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return root / "avandra_v9" / f"{symbol}_{now}.json"


def dump_avandra_result(result: AvandraResult, *, base_path: str, symbol: str) -> Optional[str]:
    try:
        path = _resolve_dump_path(base_path, symbol)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(result.to_json(), encoding="utf-8")
        return str(path)
    except Exception:
        return None


def build_summary(symbol: str, result: AvandraResult) -> str:
    return (
        f"[AVANDRA] symbol={symbol} score={result.trap_info.confidence_score} "
        f"status={result.execution.status} side={result.execution.side} "
        f"killzone={result.killzone} bias={result.bias} reason={result.flags.reason}"
    )

