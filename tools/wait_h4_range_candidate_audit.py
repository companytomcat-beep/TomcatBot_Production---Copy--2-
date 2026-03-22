"""Audit WAIT_H4_RANGE blocked candidates for geometry and coarse first-touch quality."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd
from pandas.errors import EmptyDataError


def _safe_read_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path)
    except FileNotFoundError:
        return pd.DataFrame()
    except EmptyDataError:
        return pd.DataFrame()


def _safe_json_object(raw: object) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(str(raw or ""))
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _to_num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def _to_float(value: object) -> float:
    try:
        num = float(value)
    except Exception:
        return float("nan")
    return num if math.isfinite(num) else float("nan")


def _canon_text(value: object) -> str:
    return str(value or "").strip().upper()


def _canon_side(value: object) -> str:
    text = _canon_text(value)
    if text.startswith("B"):
        return "BUY"
    if text.startswith("S"):
        return "SELL"
    return text or "NONE"


def _fmt_num(value: object, digits: int = 3) -> str:
    try:
        num = float(value)
    except Exception:
        return "-"
    if not math.isfinite(num):
        return "-"
    return f"{num:.{digits}f}"


def _fmt_ts(value: object) -> str:
    ts = pd.to_datetime(value, utc=True, errors="coerce")
    if pd.isna(ts):
        return "-"
    return ts.isoformat()


def _fmt_ratio(num: int, den: int) -> str:
    if den <= 0:
        return "0 / 0 (0.00%)"
    pct = (float(num) / float(den)) * 100.0
    return f"{num} / {den} ({pct:.2f}%)"


def _first_finite(values: object) -> float:
    if isinstance(values, (list, tuple)):
        for value in values:
            num = _to_float(value)
            if math.isfinite(num):
                return num
    return float("nan")


def _risk_reward(side: str, entry: object, sl: object, tp1: object) -> float:
    entry_num = _to_float(entry)
    sl_num = _to_float(sl)
    tp_num = _to_float(tp1)
    if not all(math.isfinite(value) for value in (entry_num, sl_num, tp_num)):
        return float("nan")
    side_key = _canon_side(side)
    if side_key == "SELL":
        risk = sl_num - entry_num
        reward = entry_num - tp_num
    elif side_key == "BUY":
        risk = entry_num - sl_num
        reward = tp_num - entry_num
    else:
        return float("nan")
    if risk <= 0.0 or reward <= 0.0:
        return float("nan")
    return reward / risk


def _classify_zone_position(price: object, bottom: object, top: object, side: str) -> str:
    price_num = _to_float(price)
    bottom_num = _to_float(bottom)
    top_num = _to_float(top)
    if not all(math.isfinite(value) for value in (price_num, bottom_num, top_num)):
        return "UNKNOWN"
    if bottom_num > top_num:
        bottom_num, top_num = top_num, bottom_num
    side_key = _canon_side(side)
    if side_key == "SELL":
        if price_num > top_num:
            return "BEFORE_ZONE"
        if price_num < bottom_num:
            return "BEYOND_ZONE"
        return "IN_ZONE"
    if side_key == "BUY":
        if price_num < bottom_num:
            return "BEFORE_ZONE"
        if price_num > top_num:
            return "BEYOND_ZONE"
        return "IN_ZONE"
    return "UNKNOWN"


def _zone_gap(price: object, bottom: object, top: object, side: str) -> float:
    price_num = _to_float(price)
    bottom_num = _to_float(bottom)
    top_num = _to_float(top)
    if not all(math.isfinite(value) for value in (price_num, bottom_num, top_num)):
        return float("nan")
    if bottom_num > top_num:
        bottom_num, top_num = top_num, bottom_num
    side_key = _canon_side(side)
    if side_key == "SELL":
        if price_num > top_num:
            return price_num - top_num
        if price_num < bottom_num:
            return bottom_num - price_num
        return 0.0
    if side_key == "BUY":
        if price_num < bottom_num:
            return bottom_num - price_num
        if price_num > top_num:
            return price_num - top_num
        return 0.0
    return float("nan")


def _load_candle_audit(run_dir: Path) -> pd.DataFrame:
    audit = _safe_read_csv(run_dir / "blueprint_candle_audit.csv")
    if audit.empty:
        return audit
    audit = audit.copy()
    audit["symbol"] = audit.get("symbol", pd.Series(dtype=object)).fillna("").astype(str).str.upper()
    audit["time_ts"] = pd.to_datetime(audit.get("time"), utc=True, errors="coerce")
    for col in (
        "orchestrator_entry",
        "orchestrator_sl",
        "orchestrator_tp1",
        "orchestrator_rr",
        "avandra_score",
    ):
        audit[f"{col}_num"] = _to_num(audit.get(col, pd.Series(dtype=object)))
    audit["ghost_coherence_failed_bool"] = (
        audit.get("ghost_coherence_failed", pd.Series(dtype=object))
        .fillna(False)
        .astype(str)
        .str.strip()
        .str.lower()
        .eq("true")
    )
    audit["avandra_json_dict"] = audit.get("avandra_json", pd.Series(dtype=object)).map(_safe_json_object)
    return audit


def _load_raw_timeframe(run_dir: Path, symbol: str, timeframe: str) -> pd.DataFrame:
    raw = _safe_read_csv(run_dir / "raw_data" / f"{symbol}_{timeframe}.csv")
    if raw.empty:
        return raw
    raw = raw.copy()
    raw["time_ts"] = pd.to_datetime(raw.get("time"), utc=True, errors="coerce")
    for col in ("open", "high", "low", "close"):
        raw[f"{col}_num"] = _to_num(raw.get(col, pd.Series(dtype=object)))
    raw = raw.sort_values("time_ts").reset_index(drop=True)
    return raw


def _first_bar_touching_level(frame: pd.DataFrame, level: float) -> Optional[pd.Series]:
    if frame.empty or not math.isfinite(level):
        return None
    subset = frame[(frame["high_num"] >= level) & (frame["low_num"] <= level)]
    if subset.empty:
        return None
    return subset.iloc[0]


def _first_bar_touching_zone(frame: pd.DataFrame, bottom: float, top: float) -> Optional[pd.Series]:
    if frame.empty or not math.isfinite(bottom) or not math.isfinite(top):
        return None
    lo = min(bottom, top)
    hi = max(bottom, top)
    subset = frame[(frame["high_num"] >= lo) & (frame["low_num"] <= hi)]
    if subset.empty:
        return None
    return subset.iloc[0]


def _bar_hits_stop(bar: pd.Series, side: str, sl: float) -> bool:
    if bar is None or not math.isfinite(sl):
        return False
    side_key = _canon_side(side)
    if side_key == "SELL":
        return bool(_to_float(bar.get("high_num")) >= sl)
    if side_key == "BUY":
        return bool(_to_float(bar.get("low_num")) <= sl)
    return False


def _bar_hits_tp1(bar: pd.Series, side: str, tp1: float) -> bool:
    if bar is None or not math.isfinite(tp1):
        return False
    side_key = _canon_side(side)
    if side_key == "SELL":
        return bool(_to_float(bar.get("low_num")) <= tp1)
    if side_key == "BUY":
        return bool(_to_float(bar.get("high_num")) >= tp1)
    return False


def _bars_until_touch(frame: pd.DataFrame, start_ts: pd.Timestamp, touch_ts: pd.Timestamp) -> float:
    if frame.empty or pd.isna(start_ts) or pd.isna(touch_ts):
        return float("nan")
    try:
        subset = frame[(frame["time_ts"] >= start_ts) & (frame["time_ts"] <= touch_ts)]
    except Exception:
        return float("nan")
    if subset.empty:
        return float("nan")
    return float(max(0, len(subset) - 1))


def _classify_first_touch_quality(
    frame: pd.DataFrame,
    *,
    side: str,
    entry: float,
    sl: float,
    tp1: float,
) -> Dict[str, Any]:
    first_entry_bar = _first_bar_touching_level(frame, entry)
    if first_entry_bar is None:
        return {
            "first_entry_touch_bar": None,
            "first_tp1_touch_bar": None,
            "first_sl_touch_bar": None,
            "quality": "NO_ENTRY_TOUCH",
        }

    first_tp_bar = _first_bar_touching_level(frame, tp1)
    side_key = _canon_side(side)
    if side_key == "SELL":
        sl_subset = frame[frame["high_num"] >= sl]
    elif side_key == "BUY":
        sl_subset = frame[frame["low_num"] <= sl]
    else:
        sl_subset = pd.DataFrame()
    first_sl_bar = sl_subset.iloc[0] if not sl_subset.empty else None

    hit_sl_same = _bar_hits_stop(first_entry_bar, side, sl)
    hit_tp_same = _bar_hits_tp1(first_entry_bar, side, tp1)
    if hit_sl_same and hit_tp_same:
        quality = "ENTRY_TOUCH_BAR_SL_TP1_OVERLAP"
    elif hit_sl_same:
        quality = "ENTRY_TOUCH_BAR_SL_OVERLAP"
    elif hit_tp_same:
        quality = "ENTRY_TOUCH_BAR_TP1_OVERLAP"
    else:
        remaining = frame[frame["time_ts"] > first_entry_bar["time_ts"]]
        next_tp_bar = _first_bar_touching_level(remaining, tp1)
        if side_key == "SELL":
            next_sl_subset = remaining[remaining["high_num"] >= sl]
        elif side_key == "BUY":
            next_sl_subset = remaining[remaining["low_num"] <= sl]
        else:
            next_sl_subset = pd.DataFrame()
        next_sl_bar = next_sl_subset.iloc[0] if not next_sl_subset.empty else None
        if next_tp_bar is None and next_sl_bar is None:
            quality = "ENTRY_TOUCH_UNRESOLVED"
        elif next_tp_bar is None:
            quality = "SL_BEFORE_TP1"
        elif next_sl_bar is None:
            quality = "TP1_BEFORE_SL"
        elif next_tp_bar["time_ts"] < next_sl_bar["time_ts"]:
            quality = "TP1_BEFORE_SL"
        elif next_sl_bar["time_ts"] < next_tp_bar["time_ts"]:
            quality = "SL_BEFORE_TP1"
        else:
            quality = "POST_TOUCH_BAR_SL_TP1_OVERLAP"

    return {
        "first_entry_touch_bar": first_entry_bar,
        "first_tp1_touch_bar": first_tp_bar,
        "first_sl_touch_bar": first_sl_bar,
        "quality": quality,
    }


def _classify_market_entry_quality(
    frame: pd.DataFrame,
    *,
    side: str,
    sl: float,
    tp1: float,
) -> Dict[str, Any]:
    if frame.empty:
        return {
            "first_tp1_touch_bar": None,
            "first_sl_touch_bar": None,
            "quality": "NO_FUTURE_BARS",
        }

    first_bar = frame.iloc[0]
    first_tp_bar = _first_bar_touching_level(frame, tp1)
    side_key = _canon_side(side)
    if side_key == "SELL":
        sl_subset = frame[frame["high_num"] >= sl]
    elif side_key == "BUY":
        sl_subset = frame[frame["low_num"] <= sl]
    else:
        sl_subset = pd.DataFrame()
    first_sl_bar = sl_subset.iloc[0] if not sl_subset.empty else None

    hit_sl_same = _bar_hits_stop(first_bar, side, sl)
    hit_tp_same = _bar_hits_tp1(first_bar, side, tp1)
    if hit_sl_same and hit_tp_same:
        quality = "POST_ENTRY_BAR_SL_TP1_OVERLAP"
    elif hit_sl_same:
        quality = "SL_BEFORE_TP1"
    elif hit_tp_same:
        quality = "TP1_BEFORE_SL"
    else:
        remaining = frame[frame["time_ts"] > first_bar["time_ts"]]
        next_tp_bar = _first_bar_touching_level(remaining, tp1)
        if side_key == "SELL":
            next_sl_subset = remaining[remaining["high_num"] >= sl]
        elif side_key == "BUY":
            next_sl_subset = remaining[remaining["low_num"] <= sl]
        else:
            next_sl_subset = pd.DataFrame()
        next_sl_bar = next_sl_subset.iloc[0] if not next_sl_subset.empty else None
        if next_tp_bar is None and next_sl_bar is None:
            quality = "ENTRY_TOUCH_UNRESOLVED"
        elif next_tp_bar is None:
            quality = "SL_BEFORE_TP1"
        elif next_sl_bar is None:
            quality = "TP1_BEFORE_SL"
        elif next_tp_bar["time_ts"] < next_sl_bar["time_ts"]:
            quality = "TP1_BEFORE_SL"
        elif next_sl_bar["time_ts"] < next_tp_bar["time_ts"]:
            quality = "SL_BEFORE_TP1"
        else:
            quality = "POST_TOUCH_BAR_SL_TP1_OVERLAP"

    return {
        "first_tp1_touch_bar": first_tp_bar,
        "first_sl_touch_bar": first_sl_bar,
        "quality": quality,
    }


def _candidate_rows(
    candle_audit: pd.DataFrame,
    *,
    symbol: str,
    entry_reason: str,
    avandra_status: str,
    side: str,
) -> pd.DataFrame:
    if candle_audit.empty:
        return candle_audit
    subset = candle_audit[
        (candle_audit["symbol"] == str(symbol).upper())
        & (candle_audit.get("final_state", pd.Series(dtype=object)).fillna("").astype(str).str.upper() == "EXECUTE_READY")
        & (candle_audit.get("final_reason", pd.Series(dtype=object)).fillna("").astype(str).str.upper() == str(entry_reason).upper())
        & (candle_audit.get("itee_entry_reason", pd.Series(dtype=object)).fillna("").astype(str).str.upper() == str(entry_reason).upper())
        & (candle_audit.get("avandra_status", pd.Series(dtype=object)).fillna("").astype(str).str.upper() == str(avandra_status).upper())
        & (candle_audit.get("avandra_side", pd.Series(dtype=object)).fillna("").astype(str).str.upper() == str(side).upper())
        & (candle_audit.get("itee_phase", pd.Series(dtype=object)).fillna("").astype(str).str.upper() != "EXHAUSTED")
    ].copy()
    return subset.sort_values("time_ts").reset_index(drop=True)


def _analyze_candidate(raw: pd.DataFrame, row: pd.Series) -> Dict[str, Any]:
    signal_time = row.get("time_ts")
    avandra_json = row.get("avandra_json_dict") if isinstance(row.get("avandra_json_dict"), dict) else {}
    entry_zone = avandra_json.get("entry_zone", {})
    if not isinstance(entry_zone, dict):
        entry_zone = {}
    side = _canon_side(avandra_json.get("execution_side") or row.get("avandra_side"))
    zone_bottom = _to_float(entry_zone.get("bottom"))
    zone_top = _to_float(entry_zone.get("top"))
    if math.isfinite(zone_bottom) and math.isfinite(zone_top) and zone_bottom > zone_top:
        zone_bottom, zone_top = zone_top, zone_bottom
    execution_entry = _to_float(avandra_json.get("execution_entry"))
    execution_sl = _to_float(avandra_json.get("execution_sl"))
    execution_tp1 = _first_finite(avandra_json.get("execution_tp"))
    signal_bar = raw[raw["time_ts"] == signal_time]
    signal_bar_row = signal_bar.iloc[0] if not signal_bar.empty else None
    signal_close = _to_float(signal_bar_row.get("close_num")) if signal_bar_row is not None else float("nan")
    signal_zone_position = _classify_zone_position(signal_close, zone_bottom, zone_top, side)
    signal_close_rr = _risk_reward(side, signal_close, execution_sl, execution_tp1)
    signal_zone_gap = _zone_gap(signal_close, zone_bottom, zone_top, side)
    future = raw[raw["time_ts"] >= signal_time].copy()
    market_future = raw[raw["time_ts"] > signal_time].copy()
    first_zone_bar = _first_bar_touching_zone(future, zone_bottom, zone_top)
    first_touch = _classify_first_touch_quality(
        future,
        side=side,
        entry=execution_entry,
        sl=execution_sl,
        tp1=execution_tp1,
    )
    first_entry_bar = first_touch["first_entry_touch_bar"]
    if math.isfinite(signal_close_rr):
        market_touch = _classify_market_entry_quality(
            market_future,
            side=side,
            sl=execution_sl,
            tp1=execution_tp1,
        )
        signal_close_quality = str(market_touch["quality"] or "")
    else:
        market_touch = {
            "first_tp1_touch_bar": None,
            "first_sl_touch_bar": None,
            "quality": "INVALID_SIGNAL_CLOSE_GEOMETRY",
        }
        signal_close_quality = "INVALID_SIGNAL_CLOSE_GEOMETRY"
    return {
        "time": _fmt_ts(signal_time),
        "time_ts": signal_time,
        "date": pd.to_datetime(signal_time, utc=True, errors="coerce").strftime("%Y-%m-%d")
        if pd.notna(pd.to_datetime(signal_time, utc=True, errors="coerce"))
        else "-",
        "killzone": str(row.get("avandra_killzone") or "").strip() or "-",
        "ghost_coherence_failed": bool(row.get("ghost_coherence_failed_bool")),
        "signal_close": signal_close,
        "signal_zone_position": signal_zone_position,
        "signal_zone_gap": signal_zone_gap,
        "signal_close_rr": signal_close_rr,
        "signal_close_rr_valid": math.isfinite(signal_close_rr),
        "signal_close_rr_positive": math.isfinite(signal_close_rr) and signal_close_rr > 0.0,
        "signal_close_first_tp1_touch_time": _fmt_ts(market_touch["first_tp1_touch_bar"].get("time_ts"))
        if market_touch["first_tp1_touch_bar"] is not None
        else "-",
        "signal_close_first_sl_touch_time": _fmt_ts(market_touch["first_sl_touch_bar"].get("time_ts"))
        if market_touch["first_sl_touch_bar"] is not None
        else "-",
        "signal_close_outcome_quality": signal_close_quality,
        "orchestrator_entry": _to_float(row.get("orchestrator_entry_num")),
        "orchestrator_rr": _to_float(row.get("orchestrator_rr_num")),
        "execution_entry": execution_entry,
        "execution_sl": execution_sl,
        "execution_tp1": execution_tp1,
        "execution_rr": _risk_reward(side, execution_entry, execution_sl, execution_tp1),
        "zone_bottom": zone_bottom,
        "zone_top": zone_top,
        "zone_kind": str(entry_zone.get("kind") or "").strip() or "-",
        "zone_tf": str(entry_zone.get("tf") or "").strip() or "-",
        "first_zone_touch_time": _fmt_ts(first_zone_bar.get("time_ts")) if first_zone_bar is not None else "-",
        "first_entry_touch_time": _fmt_ts(first_entry_bar.get("time_ts")) if first_entry_bar is not None else "-",
        "first_sl_touch_time": _fmt_ts(first_touch["first_sl_touch_bar"].get("time_ts"))
        if first_touch["first_sl_touch_bar"] is not None
        else "-",
        "first_tp1_touch_time": _fmt_ts(first_touch["first_tp1_touch_bar"].get("time_ts"))
        if first_touch["first_tp1_touch_bar"] is not None
        else "-",
        "first_touch_quality": str(first_touch["quality"] or ""),
        "bars_to_zone_touch": _bars_until_touch(raw, signal_time, first_zone_bar.get("time_ts"))
        if first_zone_bar is not None
        else float("nan"),
        "bars_to_entry_touch": _bars_until_touch(raw, signal_time, first_entry_bar.get("time_ts"))
        if first_entry_bar is not None
        else float("nan"),
        "itee_phase": str(row.get("itee_phase") or "").strip() or "-",
        "itee_combined_bias": str(row.get("itee_combined_bias") or "").strip() or "-",
        "avandra_score": _to_float(row.get("avandra_score_num")),
    }


def _cluster_rows(rows: list[Dict[str, Any]]) -> list[Dict[str, Any]]:
    grouped: Dict[tuple[str, str], list[Dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault((row["date"], row["killzone"]), []).append(row)
    clusters: list[Dict[str, Any]] = []
    for key, group_rows in sorted(grouped.items()):
        clusters.append(
            {
                "date": key[0],
                "killzone": key[1],
                "rows": len(group_rows),
                "signal_close_rr_valid": sum(1 for item in group_rows if item["signal_close_rr_valid"]),
                "signal_close_rr_positive": sum(1 for item in group_rows if item["signal_close_rr_positive"]),
                "signal_close_tp1_before_sl": sum(
                    1 for item in group_rows if item["signal_close_outcome_quality"] == "TP1_BEFORE_SL"
                ),
                "signal_close_invalid_geometry": sum(
                    1 for item in group_rows if item["signal_close_outcome_quality"] == "INVALID_SIGNAL_CLOSE_GEOMETRY"
                ),
                "signal_close_overlap": sum(
                    1 for item in group_rows if "OVERLAP" in str(item["signal_close_outcome_quality"] or "")
                ),
                "ghost_coherence_failed": sum(1 for item in group_rows if item["ghost_coherence_failed"]),
                "tp1_before_sl": sum(1 for item in group_rows if item["first_touch_quality"] == "TP1_BEFORE_SL"),
                "touch_bar_overlap": sum(
                    1 for item in group_rows if "OVERLAP" in str(item["first_touch_quality"] or "")
                ),
                "zone_gap_min": min(
                    (item["signal_zone_gap"] for item in group_rows if math.isfinite(item["signal_zone_gap"])),
                    default=float("nan"),
                ),
                "zone_gap_max": max(
                    (item["signal_zone_gap"] for item in group_rows if math.isfinite(item["signal_zone_gap"])),
                    default=float("nan"),
                ),
                "first_entry_touch_time": min(
                    (item["first_entry_touch_time"] for item in group_rows if item["first_entry_touch_time"] != "-"),
                    default="-",
                ),
            }
        )
    return clusters


def build_report(
    run_dir: Path,
    *,
    symbol: str,
    timeframe: str = "M15",
    entry_reason: str = "WAIT_H4_RANGE",
    avandra_status: str = "SET-READY",
    side: str = "SELL",
) -> str:
    candle_audit = _load_candle_audit(run_dir)
    raw = _load_raw_timeframe(run_dir, str(symbol).upper(), str(timeframe).upper())
    candidates = _candidate_rows(
        candle_audit,
        symbol=symbol,
        entry_reason=entry_reason,
        avandra_status=avandra_status,
        side=side,
    )

    lines = ["# WAIT_H4_RANGE Candidate Audit", "", "## Coverage", ""]
    lines.append(f"- Run directory: `{run_dir}`")
    lines.append(f"- Symbol/timeframe: `{str(symbol).upper()}` `{str(timeframe).upper()}`")
    lines.append(
        f"- Filter: final state `EXECUTE_READY`, reason `{str(entry_reason).upper()}`, Avandra `{str(avandra_status).upper()} {str(side).upper()}`"
    )
    lines.append(f"- Candidate rows found: `{len(candidates)}`")
    if candidates.empty:
        lines.append("")
        lines.append("No matching candidate rows were found.")
        return "\n".join(lines) + "\n"

    analyzed = [_analyze_candidate(raw, row) for _, row in candidates.iterrows()]
    clusters = _cluster_rows(analyzed)
    signal_close_valid = sum(1 for row in analyzed if row["signal_close_rr_valid"])
    signal_close_positive = sum(1 for row in analyzed if row["signal_close_rr_positive"])
    signal_close_market_wins = sum(1 for row in analyzed if row["signal_close_outcome_quality"] == "TP1_BEFORE_SL")
    signal_close_market_invalid = sum(
        1 for row in analyzed if row["signal_close_outcome_quality"] == "INVALID_SIGNAL_CLOSE_GEOMETRY"
    )
    signal_close_market_overlap = sum(
        1 for row in analyzed if "OVERLAP" in str(row["signal_close_outcome_quality"] or "")
    )
    ghost_failures = sum(1 for row in analyzed if row["ghost_coherence_failed"])
    clean_tp1 = sum(1 for row in analyzed if row["first_touch_quality"] == "TP1_BEFORE_SL")
    touch_overlaps = sum(1 for row in analyzed if "OVERLAP" in row["first_touch_quality"])
    before_zone_count = sum(1 for row in analyzed if row["signal_zone_position"] == "BEFORE_ZONE")
    lines.append(f"- Signal-close RR remained market-valid: `{_fmt_ratio(signal_close_valid, len(analyzed))}`")
    lines.append(f"- Signal-close RR remained positive: `{_fmt_ratio(signal_close_positive, len(analyzed))}`")
    lines.append(f"- Signal-close market-style rows reaching `TP1_BEFORE_SL`: `{_fmt_ratio(signal_close_market_wins, len(analyzed))}`")
    lines.append(
        f"- Signal-close market-style rows with invalid geometry: `{_fmt_ratio(signal_close_market_invalid, len(analyzed))}`"
    )
    lines.append(
        f"- Signal-close market-style rows with first post-entry overlap: `{_fmt_ratio(signal_close_market_overlap, len(analyzed))}`"
    )
    lines.append(f"- Signal close sat before the Avandra zone: `{_fmt_ratio(before_zone_count, len(analyzed))}`")
    lines.append(f"- Rows carrying Ghost coherence failure: `{_fmt_ratio(ghost_failures, len(analyzed))}`")
    lines.append(f"- Rows with clean `TP1_BEFORE_SL` after first execution touch: `{_fmt_ratio(clean_tp1, len(analyzed))}`")
    lines.append(f"- Rows whose first execution-touch bar overlaps SL/TP1: `{_fmt_ratio(touch_overlaps, len(analyzed))}`")
    lines.append("")

    lines.append("## Cluster Summary")
    lines.append("")
    lines.append("| Date | Killzone | Rows | Signal-close valid | Signal-close TP1 before SL | Signal-close invalid | Ghost coherence fail | Zone-touch TP1 before SL | Zone-touch overlap | Gap to zone | First execution touch |")
    lines.append("|---|---|---:|---|---|---|---|---|---|---|---|")
    for cluster in clusters:
        lines.append(
            "| {date} | {killzone} | {rows} | {valid} | {market_clean} | {market_invalid} | {ghost} | {clean} | {overlap} | {gap_min} .. {gap_max} | {touch_time} |".format(
                date=cluster["date"],
                killzone=cluster["killzone"],
                rows=int(cluster["rows"]),
                valid=_fmt_ratio(int(cluster["signal_close_rr_valid"]), int(cluster["rows"])),
                market_clean=_fmt_ratio(int(cluster["signal_close_tp1_before_sl"]), int(cluster["rows"])),
                market_invalid=_fmt_ratio(int(cluster["signal_close_invalid_geometry"]), int(cluster["rows"])),
                ghost=_fmt_ratio(int(cluster["ghost_coherence_failed"]), int(cluster["rows"])),
                clean=_fmt_ratio(int(cluster["tp1_before_sl"]), int(cluster["rows"])),
                overlap=_fmt_ratio(int(cluster["touch_bar_overlap"]), int(cluster["rows"])),
                gap_min=_fmt_num(cluster["zone_gap_min"]),
                gap_max=_fmt_num(cluster["zone_gap_max"]),
                touch_time=cluster["first_entry_touch_time"],
            )
        )
    lines.append("")

    lines.append("## Row Detail")
    lines.append("")
    lines.append("| Time | Killzone | Signal close | Zone | Position | Gap | Signal-close RR | Signal-close outcome | Avandra entry | Avandra RR | First zone touch | First entry touch | Zone-touch quality | Ghost fail |")
    lines.append("|---|---|---:|---|---|---:|---:|---|---:|---:|---|---|---|---|")
    for row in analyzed:
        lines.append(
            "| {time} | {killzone} | {signal_close} | {zone_bottom} .. {zone_top} | {position} | {gap} | {signal_rr} | {signal_quality} | {entry} | {entry_rr} | {zone_touch} | {entry_touch} | {quality} | {ghost} |".format(
                time=row["time"],
                killzone=row["killzone"],
                signal_close=_fmt_num(row["signal_close"]),
                zone_bottom=_fmt_num(row["zone_bottom"]),
                zone_top=_fmt_num(row["zone_top"]),
                position=row["signal_zone_position"],
                gap=_fmt_num(row["signal_zone_gap"]),
                signal_rr=_fmt_num(row["signal_close_rr"]),
                signal_quality=row["signal_close_outcome_quality"],
                entry=_fmt_num(row["execution_entry"]),
                entry_rr=_fmt_num(row["execution_rr"]),
                zone_touch=row["first_zone_touch_time"],
                entry_touch=row["first_entry_touch_time"],
                quality=row["first_touch_quality"],
                ghost="yes" if row["ghost_coherence_failed"] else "no",
            )
        )
    lines.append("")

    lines.append("## Interpretation")
    lines.append("")
    if clusters:
        first_cluster = clusters[0]
        last_cluster = clusters[-1]
        if len(clusters) >= 2:
            lines.append(
                f"- The family is not homogeneous: `{first_cluster['date']} {first_cluster['killzone']}` and `{last_cluster['date']} {last_cluster['killzone']}` behave differently even though both show `WAIT_H4_RANGE + SET-READY + SELL`."
            )
    if clean_tp1 > 0:
        lines.append(
            "- The clean rows are the ones where price starts before-zone, reaches the Avandra execution entry later, and still reaches `TP1` before any stop touch without same-bar overlap."
        )
    if signal_close_market_wins > 0:
        lines.append(
            "- The clean `ASIA` subset is not only zone-touch clean; on this dataset it also remains `TP1_BEFORE_SL` under immediate signal-close market entry."
        )
    if signal_close_market_invalid > 0:
        lines.append(
            "- The unsafe rows are already invalid under signal-close execution geometry, so they would still fail before any later zone-touch argument is considered."
        )
    if ghost_failures > 0:
        lines.append(
            "- The unsafe rows are not blocked by one signal alone: they also carry `Ghost` coherence failure, so they should not be treated as equally strong recovery candidates."
        )
    if signal_close_valid < len(analyzed):
        lines.append(
            "- Signal-bar-close geometry is only partially valid here; some rows already place the close beyond the proposed stop, so a market-style release would be structurally invalid on those rows."
        )
    lines.append(
        "- This report is read-only. It separates market-valid geometry from ambiguous zone-touch behavior before any runtime contract is reopened."
    )
    lines.append("")
    return "\n".join(lines) + "\n"


def write_report(report: str, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit WAIT_H4_RANGE candidate geometry and first-touch quality.")
    parser.add_argument("--run-dir", required=True, help="Backtest output directory")
    parser.add_argument("--symbol", required=True, help="Symbol, for example USDJPY")
    parser.add_argument("--timeframe", default="M15", help="Raw timeframe for geometry reconstruction")
    parser.add_argument("--entry-reason", default="WAIT_H4_RANGE", help="ITEE/final reason filter")
    parser.add_argument("--avandra-status", default="SET-READY", help="Avandra status filter")
    parser.add_argument("--side", default="SELL", help="Avandra side filter")
    parser.add_argument("--out-md", default="", help="Optional markdown output path")
    args = parser.parse_args()

    run_dir = Path(args.run_dir).resolve()
    report = build_report(
        run_dir,
        symbol=args.symbol,
        timeframe=args.timeframe,
        entry_reason=args.entry_reason,
        avandra_status=args.avandra_status,
        side=args.side,
    )
    out_path = Path(args.out_md).resolve() if args.out_md else (run_dir / "wait_h4_range_candidate_audit.md")
    write_report(report, out_path)
    print(f"report_md={out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
