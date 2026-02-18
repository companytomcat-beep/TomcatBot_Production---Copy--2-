from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd


ALLOWED_STATES = {"BULLISH", "BEARISH", "NEUTRAL"}


def _coerce_state(raw: Any) -> str:
    try:
        state = str(raw).strip().upper()
    except Exception:
        return "NEUTRAL"
    return state if state in ALLOWED_STATES else "NEUTRAL"


def _norm_side(raw: Any) -> str:
    try:
        side = str(raw).strip().upper()
    except Exception:
        return ""
    if side in {"BUY", "LONG"}:
        return "BUY"
    if side in {"SELL", "SHORT"}:
        return "SELL"
    return ""


def _safe_float(raw: Any, default: float = 0.0) -> float:
    try:
        return float(raw)
    except Exception:
        return float(default)


def _resolve_entry_price(trade: Dict[str, Any]) -> float:
    return _safe_float(trade.get("entry", trade.get("entry_price", 0.0)), 0.0)


def _resolve_initial_risk(trade: Dict[str, Any], side: str, entry: float) -> Optional[float]:
    try:
        v = trade.get("_tm_initial_risk")
        if v is not None and float(v) > 0:
            return float(v)
    except Exception:
        pass

    for key in ("initial_sl", "sl"):
        try:
            raw_sl = trade.get(key)
            if raw_sl is None:
                continue
            sl = float(raw_sl)
            if side == "BUY" and entry > sl:
                return float(entry - sl)
            if side == "SELL" and sl > entry:
                return float(sl - entry)
        except Exception:
            continue
    return None


def _resolve_entry_time(trade: Dict[str, Any]) -> Optional[pd.Timestamp]:
    for key in ("entry_time", "timestamp", "opened_at", "signal_time"):
        raw = trade.get(key)
        if raw is None:
            continue
        t = pd.to_datetime(raw, utc=True, errors="coerce")
        if pd.notna(t):
            return t
    return None


def _resolve_age_and_start_pos(trade: Dict[str, Any], df_entry_window: pd.DataFrame) -> Tuple[int, int]:
    if df_entry_window is None or df_entry_window.empty:
        return 0, 0

    total = int(len(df_entry_window))
    if total <= 1:
        return 0, 0

    try:
        if "entry_bar_index" in trade and trade.get("entry_bar_index") is not None:
            entry_bar_idx = int(trade.get("entry_bar_index"))
            try:
                current_abs_idx = int(df_entry_window.index[-1])
                age = max(0, current_abs_idx - entry_bar_idx)
                for pos, idx_val in enumerate(df_entry_window.index.tolist()):
                    try:
                        if int(idx_val) >= entry_bar_idx:
                            return age, int(pos)
                    except Exception:
                        continue
                return age, max(0, total - 1 - age)
            except Exception:
                pass
    except Exception:
        pass

    if "time" in df_entry_window.columns:
        entry_time = _resolve_entry_time(trade)
        if entry_time is not None:
            ts = pd.to_datetime(df_entry_window["time"], utc=True, errors="coerce")
            valid = ts >= entry_time
            if bool(valid.any()):
                start_pos = int(valid[valid].index[0])
                age = max(0, total - 1 - start_pos)
                return age, start_pos

    return max(0, total - 1), 0


def evaluate_trade_time_state(
    trade: Dict[str, Any],
    df_entry_window: pd.DataFrame,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Evaluate time/edge validity for an open trade using only past+current bars."""
    out: Dict[str, Any] = {
        "age_bars": 0,
        "progress_r": 0.0,
        "is_edge_invalid": False,
        "invalid_reasons": [],
        "is_stalled": False,
    }
    if trade is None or df_entry_window is None or df_entry_window.empty:
        return out

    side = _norm_side(trade.get("type"))
    if not side:
        side = _norm_side(trade.get("direction"))
    if not side:
        return out

    age_bars, start_pos = _resolve_age_and_start_pos(trade, df_entry_window)
    out["age_bars"] = int(age_bars)

    entry = _resolve_entry_price(trade)
    current_close = _safe_float(df_entry_window.get("close").iat[-1], entry)
    initial_risk = _resolve_initial_risk(trade, side, entry)
    if initial_risk is not None and initial_risk > 0:
        if side == "BUY":
            progress_r = (current_close - entry) / float(initial_risk)
        else:
            progress_r = (entry - current_close) / float(initial_risk)
    else:
        progress_r = 0.0
    out["progress_r"] = float(progress_r)

    hard_reasons: List[str] = []
    weakening_reasons: List[str] = []
    row = df_entry_window.iloc[-1]

    if "trend_state" in df_entry_window.columns:
        trend_state = _coerce_state(row.get("trend_state"))
        if side == "BUY" and trend_state != "BULLISH":
            hard_reasons.append("TREND_MISALIGNED")
        elif side == "SELL" and trend_state != "BEARISH":
            hard_reasons.append("TREND_MISALIGNED")

    if "entry_structure_state" in df_entry_window.columns:
        st = _coerce_state(row.get("entry_structure_state"))
        if side == "BUY" and st == "BEARISH":
            hard_reasons.append("ENTRY_STRUCTURE_OPPOSITE")
        if side == "SELL" and st == "BULLISH":
            hard_reasons.append("ENTRY_STRUCTURE_OPPOSITE")

    if {
        "entry_structure_event_type",
        "entry_structure_event_direction",
    }.issubset(set(df_entry_window.columns)):
        start = max(0, int(start_pos))
        ev = df_entry_window.iloc[start:]
        evt_type = ev["entry_structure_event_type"].astype(str).str.upper()
        evt_dir = ev["entry_structure_event_direction"].astype(str).str.upper()
        if side == "BUY":
            opp_break = ((evt_type.isin({"BOS", "CHOCH"})) & (evt_dir == "BEARISH")).any()
        else:
            opp_break = ((evt_type.isin({"BOS", "CHOCH"})) & (evt_dir == "BULLISH")).any()
        if bool(opp_break):
            hard_reasons.append("OPPOSITE_STRUCTURE_BREAK")

    sweep_dir_cols = [
        c
        for c in ("recent_sweep_direction", "sweep_direction", "sweep_candidate_direction")
        if c in df_entry_window.columns
    ]
    if sweep_dir_cols:
        window = df_entry_window.iloc[max(0, len(df_entry_window) - 3) :]
        for col in sweep_dir_cols:
            s = window[col].astype(str).str.upper()
            if side == "BUY" and (s == "BEARISH").any():
                weakening_reasons.append("OPPOSITE_SWEEP_RECENT_WEAKENING")
                break
            if side == "SELL" and (s == "BULLISH").any():
                weakening_reasons.append("OPPOSITE_SWEEP_RECENT_WEAKENING")
                break

    invalid_reasons = list(dict.fromkeys(hard_reasons + weakening_reasons))
    out["invalid_reasons"] = invalid_reasons
    out["is_edge_invalid"] = bool(len(hard_reasons) > 0)

    min_progress_r = _safe_float(config.get("time_mgmt_min_progress_r", 0.2), 0.2)
    out["is_stalled"] = bool(progress_r < float(min_progress_r))
    return out

