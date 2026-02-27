"""Telemetry helpers for Ghost v4.0."""

from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Optional

from .models import GhostSLResult


def make_verification_hash(tf: str, bias: str, anchor_type: str, price: float) -> str:
    prefix = f"{str(tf).upper()}-{str(bias).upper()}-{str(anchor_type).upper()}-{float(price):.5f}"
    chk = sha256(prefix.encode("utf-8")).hexdigest()[:3].upper()
    return f"{prefix}-{chk}"


def _resolve_dump_path(base_path: str, symbol: str) -> Path:
    now = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return Path(base_path) / "ghost_sl" / f"{symbol}_{now}.json"


def dump_ghost_result(result: GhostSLResult, *, base_path: str, symbol: str) -> Optional[str]:
    try:
        path = _resolve_dump_path(base_path, symbol)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(result.to_json(), encoding="utf-8")
        return str(path)
    except Exception:
        return None


def build_summary(symbol: str, result: GhostSLResult) -> str:
    return (
        f"[GHOST] symbol={symbol} risk={result.risk_dist_pct:.4f}% risk_status={result.risk_status} "
        f"H4={result.H4.status} H1={result.H1.status} M15={result.M15.status} "
        f"hash={result.verification_hash}"
    )
