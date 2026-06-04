"""Daily reject root-cause reporter (opt-in, runtime)."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, Optional


def _to_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_day_state(state: Dict[str, Any], day_key: str) -> None:
    if state.get("day_key") == day_key:
        return
    state["day_key"] = day_key
    state["reject_reasons"] = {}
    state["rejects_by_symbol"] = {}
    state["total_rejected"] = 0
    state["total_detected"] = 0
    state["last_flush_at"] = None


def _merge_hist(dst: Dict[str, Any], src: Dict[str, Any]) -> None:
    if not isinstance(src, dict):
        return
    for k, v in src.items():
        key = str(k)
        try:
            dst[key] = int(dst.get(key, 0) or 0) + int(v or 0)
        except Exception:
            continue


def _write_report(path: str, payload: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, default=str)


def update_reject_report(
    cfg: Dict[str, Any],
    *,
    state: Dict[str, Any],
    symbol: str,
    signal_log_diag: Optional[Dict[str, Any]],
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    execution_cfg = cfg.get("execution", {}) if isinstance(cfg, dict) else {}
    enabled = bool(execution_cfg.get("reject_report_enabled", False))

    now = now_utc if isinstance(now_utc, datetime) else _utc_now()
    day_key = now.strftime("%Y-%m-%d")
    _ensure_day_state(state, day_key)

    if not enabled:
        return {
            "enabled": False,
            "flushed": False,
            "path": None,
            "reason": "DISABLED",
        }

    diag = signal_log_diag if isinstance(signal_log_diag, dict) else {}
    detected = _to_int(diag.get("detected_count", 0), 0)
    rejected = _to_int(diag.get("rejected_count", 0), 0)

    state["total_detected"] = int(state.get("total_detected", 0) or 0) + max(0, detected)
    state["total_rejected"] = int(state.get("total_rejected", 0) or 0) + max(0, rejected)

    rr_hist = state.get("reject_reasons", {})
    if not isinstance(rr_hist, dict):
        rr_hist = {}
    _merge_hist(rr_hist, diag.get("reject_reasons", {}))
    state["reject_reasons"] = rr_hist

    by_symbol = state.get("rejects_by_symbol", {})
    if not isinstance(by_symbol, dict):
        by_symbol = {}
    sym = str(symbol or "").upper()
    sym_row = by_symbol.get(sym, {})
    if not isinstance(sym_row, dict):
        sym_row = {}
    _merge_hist(sym_row, diag.get("reject_reasons", {}))
    by_symbol[sym] = sym_row
    state["rejects_by_symbol"] = by_symbol

    flush_minutes = max(1, _to_int(execution_cfg.get("reject_report_flush_minutes", 60), 60))
    top_n = max(1, _to_int(execution_cfg.get("reject_report_top_n", 20), 20))
    output_dir = str(execution_cfg.get("reject_report_output_dir", "runtime/reports") or "runtime/reports")

    last_flush_at = state.get("last_flush_at")
    should_flush = False
    if last_flush_at is None:
        should_flush = True
    elif isinstance(last_flush_at, datetime):
        should_flush = (now - last_flush_at) >= timedelta(minutes=flush_minutes)
    else:
        should_flush = True

    if not should_flush:
        return {
            "enabled": True,
            "flushed": False,
            "path": None,
            "reason": "BUFFERING",
        }

    sorted_reasons = sorted(
        ((str(k), int(v)) for k, v in (state.get("reject_reasons", {}) or {}).items()),
        key=lambda x: (-x[1], x[0]),
    )
    sorted_symbols = sorted(
        ((str(k), sum(int(vv or 0) for vv in (v or {}).values())) for k, v in (state.get("rejects_by_symbol", {}) or {}).items()),
        key=lambda x: (-x[1], x[0]),
    )

    payload = {
        "day": str(day_key),
        "generated_at": now.isoformat(),
        "total_detected": int(state.get("total_detected", 0) or 0),
        "total_rejected": int(state.get("total_rejected", 0) or 0),
        "reject_rate": (
            float(state.get("total_rejected", 0) or 0) / float(state.get("total_detected", 1) or 1)
            if int(state.get("total_detected", 0) or 0) > 0
            else 0.0
        ),
        "top_reject_reasons": [{"reason": k, "count": c} for k, c in sorted_reasons[:top_n]],
        "top_symbols_by_rejects": [{"symbol": k, "count": c} for k, c in sorted_symbols[:top_n]],
        "rejects_by_symbol": state.get("rejects_by_symbol", {}),
    }

    path = os.path.join(output_dir, f"reject_report_{day_key.replace('-', '')}.json")
    _write_report(path, payload)
    state["last_flush_at"] = now

    return {
        "enabled": True,
        "flushed": True,
        "path": path,
        "reason": "FLUSHED",
    }
