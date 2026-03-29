"""Telemetry helpers for ITEE (JSON dump + concise summary)."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from pathlib import Path
from typing import Optional

from .models import ITEEResult


def _resolve_dump_path(base_path: str, symbol: str) -> Path:
    root = Path(base_path)
    now = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return root / "itee" / f"{symbol}_{now}.json"


def dump_itee_result(result: ITEEResult, *, base_path: str, symbol: str) -> Optional[str]:
    try:
        path = _resolve_dump_path(base_path, symbol)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(result.to_json(), encoding="utf-8")
        return str(path)
    except Exception:
        return None


def build_summary(symbol: str, result: ITEEResult) -> str:
    return (
        f"[ITEE] symbol={symbol} tes={result.trend_exhaustion_score:.2f} "
        f"phase={result.trend_phase} bias={result.mtf_bias.combined_bias} "
        f"side={getattr(result.mtf_bias, 'direction_side', 'NONE')} "
        f"labels(D1/H4/H1)={result.mtf_bias.D1}/{result.mtf_bias.H4}/{result.mtf_bias.H1} "
        f"no_trade={result.flags.no_trade} uncertain={result.flags.uncertain} choppy={result.flags.choppy}"
    )


def emit_summary(logger: logging.Logger, symbol: str, result: ITEEResult) -> None:
    logger.info("%s", build_summary(symbol, result))
