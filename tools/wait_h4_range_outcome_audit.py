"""Audit accepted WAIT_H4_RANGE clusters through execution and time-management outcomes."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from pandas.errors import EmptyDataError


def _safe_read_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path)
    except FileNotFoundError:
        return pd.DataFrame()
    except EmptyDataError:
        return pd.DataFrame()


def _canon_text(value: object) -> str:
    return str(value or "").strip().upper()


def _canon_side(value: object) -> str:
    text = _canon_text(value)
    if text.startswith("B"):
        return "BUY"
    if text.startswith("S"):
        return "SELL"
    return text


def _canon_ticket(value: object) -> str:
    raw = str(value or "").strip()
    if not raw or raw.lower() == "nan":
        return ""
    try:
        num = float(raw)
    except Exception:
        return raw
    return str(int(num)) if num.is_integer() else raw


def _to_num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def _to_float(value: object) -> float:
    try:
        num = float(value)
    except Exception:
        return float("nan")
    return num if math.isfinite(num) else float("nan")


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


def _load_blueprint_audit(run_dir: Path) -> pd.DataFrame:
    audit = _safe_read_csv(run_dir / "blueprint_candle_audit.csv")
    if audit.empty:
        return audit
    audit = audit.copy()
    audit["time_ts"] = pd.to_datetime(audit.get("time"), utc=True, errors="coerce")
    audit["symbol"] = audit.get("symbol", pd.Series(dtype=object)).fillna("").astype(str).str.upper()
    audit["final_reason_key"] = audit.get("final_reason", pd.Series(dtype=object)).map(_canon_text)
    audit["itee_entry_reason_key"] = audit.get("itee_entry_reason", pd.Series(dtype=object)).map(_canon_text)
    audit["avandra_killzone_key"] = audit.get("avandra_killzone", pd.Series(dtype=object)).map(_canon_text)
    audit["side_key"] = audit.get("avandra_side", pd.Series(dtype=object)).map(_canon_side)
    audit["rearm_key"] = (
        audit.get("emitted_signal_rearm_key", pd.Series(dtype=object))
        .fillna("")
        .astype(str)
        .map(lambda value: value.strip())
    )
    audit["emitted_signal_rr_num"] = _to_num(audit.get("emitted_signal_rr", pd.Series(dtype=object)))
    audit["emitted_signal_entry_num"] = _to_num(audit.get("emitted_signal_entry", pd.Series(dtype=object)))
    audit["emitted_signal_sl_num"] = _to_num(audit.get("emitted_signal_sl", pd.Series(dtype=object)))
    audit["emitted_signal_tp1_num"] = _to_num(audit.get("emitted_signal_tp1", pd.Series(dtype=object)))
    return audit


def _load_trades(run_dir: Path) -> pd.DataFrame:
    trades = _safe_read_csv(run_dir / "backtest_trades.csv")
    if trades.empty:
        return trades
    trades = trades.copy()
    trades["ticket_key"] = trades.get("ticket", pd.Series(dtype=object)).map(_canon_ticket)
    trades["symbol"] = trades.get("symbol", pd.Series(dtype=object)).fillna("").astype(str).str.upper()
    trades["side_key"] = trades.get("side", pd.Series(dtype=object)).map(_canon_side)
    trades["signal_time_ts"] = pd.to_datetime(trades.get("signal_time"), utc=True, errors="coerce")
    trades["entry_time_ts"] = pd.to_datetime(trades.get("entry_time"), utc=True, errors="coerce")
    trades["exit_time_ts"] = pd.to_datetime(trades.get("exit_time"), utc=True, errors="coerce")
    for col in (
        "entry_price",
        "initial_sl",
        "initial_tp",
        "rr_realized",
        "net_pnl",
        "mfe_price",
        "mae_price",
        "duration_bars",
        "trail_updates_count",
        "be_updates_count",
        "partial_events_count",
    ):
        trades[f"{col}_num"] = _to_num(trades.get(col, pd.Series(dtype=object)))
    return trades


def _load_management(run_dir: Path) -> pd.DataFrame:
    mgmt = _safe_read_csv(run_dir / "management_events.csv")
    if mgmt.empty:
        return mgmt
    mgmt = mgmt.copy()
    mgmt["time_ts"] = pd.to_datetime(mgmt.get("time"), utc=True, errors="coerce")
    mgmt["ticket_key"] = mgmt.get("ticket", pd.Series(dtype=object)).map(_canon_ticket)
    mgmt["key_text"] = mgmt.get("key", pd.Series(dtype=object)).fillna("").astype(str).str.strip()
    mgmt["key_text_norm"] = mgmt["key_text"].str.removeprefix("REARM|")
    mgmt["event_type_key"] = mgmt.get("event_type", pd.Series(dtype=object)).map(_canon_text)
    mgmt["reason_code_key"] = mgmt.get("reason_code", pd.Series(dtype=object)).map(_canon_text)
    mgmt["direction_key"] = mgmt.get("direction", pd.Series(dtype=object)).map(_canon_side)
    return mgmt


def _load_raw_timeframe(run_dir: Path, symbol: str, timeframe: str) -> pd.DataFrame:
    raw = _safe_read_csv(run_dir / "raw_data" / f"{symbol}_{timeframe}.csv")
    if raw.empty:
        return raw
    raw = raw.copy()
    raw["time_ts"] = pd.to_datetime(raw.get("time"), utc=True, errors="coerce")
    for col in ("open", "high", "low", "close"):
        raw[f"{col}_num"] = _to_num(raw.get(col, pd.Series(dtype=object)))
    return raw.sort_values("time_ts").reset_index(drop=True)


def _first_bar_touching_level(frame: pd.DataFrame, level: float) -> Optional[pd.Series]:
    if frame.empty or not math.isfinite(level):
        return None
    hits = frame[(frame["high_num"] >= level) & (frame["low_num"] <= level)]
    if hits.empty:
        return None
    return hits.iloc[0]


def _bar_hits_stop(bar: pd.Series, side: str, sl: float) -> bool:
    if bar is None or not math.isfinite(sl):
        return False
    if side == "SELL":
        return bool(_to_float(bar.get("high_num")) >= sl)
    if side == "BUY":
        return bool(_to_float(bar.get("low_num")) <= sl)
    return False


def _bar_hits_tp(bar: pd.Series, side: str, tp: float) -> bool:
    if bar is None or not math.isfinite(tp):
        return False
    if side == "SELL":
        return bool(_to_float(bar.get("low_num")) <= tp)
    if side == "BUY":
        return bool(_to_float(bar.get("high_num")) >= tp)
    return False


def _counterfactual_outcome(
    raw: pd.DataFrame,
    *,
    entry_time: pd.Timestamp,
    side: str,
    sl: float,
    tp: float,
) -> Dict[str, object]:
    future = raw[raw["time_ts"] >= entry_time].copy()
    if future.empty:
        return {
            "outcome": "NO_FUTURE_BARS",
            "first_sl_touch_time": None,
            "first_tp_touch_time": None,
        }
    first_bar = future.iloc[0]
    first_sl_bar = _first_bar_touching_level(future, sl)
    first_tp_bar = _first_bar_touching_level(future, tp)

    hit_sl_same = _bar_hits_stop(first_bar, side, sl)
    hit_tp_same = _bar_hits_tp(first_bar, side, tp)
    if hit_sl_same and hit_tp_same:
        outcome = "ENTRY_BAR_SL_TP_OVERLAP"
    elif hit_sl_same:
        outcome = "SL_BEFORE_TP"
    elif hit_tp_same:
        outcome = "TP_BEFORE_SL"
    else:
        later = future[future["time_ts"] > first_bar["time_ts"]]
        later_sl_bar = _first_bar_touching_level(later, sl)
        later_tp_bar = _first_bar_touching_level(later, tp)
        if later_sl_bar is None and later_tp_bar is None:
            outcome = "UNRESOLVED"
        elif later_sl_bar is None:
            outcome = "TP_BEFORE_SL"
        elif later_tp_bar is None:
            outcome = "SL_BEFORE_TP"
        elif later_tp_bar["time_ts"] < later_sl_bar["time_ts"]:
            outcome = "TP_BEFORE_SL"
        elif later_sl_bar["time_ts"] < later_tp_bar["time_ts"]:
            outcome = "SL_BEFORE_TP"
        else:
            outcome = "POST_ENTRY_BAR_SL_TP_OVERLAP"

    return {
        "outcome": outcome,
        "first_sl_touch_time": None if first_sl_bar is None else first_sl_bar.get("time_ts"),
        "first_tp_touch_time": None if first_tp_bar is None else first_tp_bar.get("time_ts"),
    }


def _target_rr(side: str, entry: float, sl: float, tp: float) -> float:
    if not all(math.isfinite(value) for value in (entry, sl, tp)):
        return float("nan")
    if side == "SELL":
        risk = sl - entry
        reward = entry - tp
    elif side == "BUY":
        risk = entry - sl
        reward = tp - entry
    else:
        return float("nan")
    if risk <= 0.0 or reward <= 0.0:
        return float("nan")
    return reward / risk


def _initial_risk(side: str, entry: float, sl: float) -> float:
    if not math.isfinite(entry) or not math.isfinite(sl):
        return float("nan")
    if side == "SELL":
        risk = sl - entry
    elif side == "BUY":
        risk = entry - sl
    else:
        return float("nan")
    return risk if risk > 0.0 else float("nan")


def _short_key(value: str) -> str:
    parts = [part for part in str(value or "").split("|") if part]
    if len(parts) < 10:
        return str(value or "-")
    return "|".join([parts[1], parts[5], parts[6], parts[7], parts[8]])


def _event_histogram(values: List[str]) -> str:
    if not values:
        return "-"
    counts = pd.Series(values).value_counts()
    return ", ".join(f"{idx}={int(val)}" for idx, val in counts.items())


def _assessment(
    *,
    exit_reason: str,
    counterfactual: str,
    protect_updates: int,
    left_grace: bool,
    duration_bars: int,
    grace_bars: int,
) -> str:
    exit_key = _canon_text(exit_reason)
    if counterfactual == "SL_BEFORE_TP" and exit_key == "EDGE_INVALID_AFTER_TIME" and protect_updates > 0:
        return "Time management salvaged a weak entry into a small gain."
    if counterfactual == "SL_BEFORE_TP" and exit_key == "STOP_LOSS" and duration_bars <= grace_bars:
        return "Stopped out before protection; management had no intervention window."
    if counterfactual == "TP_BEFORE_SL" and exit_key == "STOP_LOSS":
        return "Potential downstream-management issue; trade had TP-first path."
    if counterfactual == "SL_BEFORE_TP" and left_grace:
        return "Weak entry stayed alive long enough for management, but the raw path still favored stop-loss."
    return "Mixed evidence; inspect raw path and management trace together."


def _accepted_subset(
    audit: pd.DataFrame,
    *,
    symbol: str,
    entry_reason: str,
    killzone: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
) -> pd.DataFrame:
    if audit.empty:
        return audit
    subset = audit[
        (audit["symbol"] == str(symbol).upper())
        & (audit["time_ts"] >= start)
        & (audit["time_ts"] <= end)
        & (audit["final_reason_key"] == "SIGNAL_ACCEPTED")
        & (audit["itee_entry_reason_key"] == str(entry_reason).upper())
        & (audit["avandra_killzone_key"] == str(killzone).upper())
        & audit["time_ts"].notna()
    ].copy()
    subset["cluster_key"] = subset["rearm_key"].where(
        subset["rearm_key"].astype(str).str.len() > 0,
        subset["time_ts"].dt.strftime("UNKEYED|%Y-%m-%dT%H:%M:%SZ"),
    )
    return subset.sort_values(["time_ts", "cluster_key"]).reset_index(drop=True)


def build_report(
    run_dir: Path,
    *,
    symbol: str,
    timeframe: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
    entry_reason: str = "WAIT_H4_RANGE",
    killzone: str = "ASIA",
    grace_bars: int = 12,
) -> str:
    audit = _load_blueprint_audit(run_dir)
    trades = _load_trades(run_dir)
    mgmt = _load_management(run_dir)
    raw = _load_raw_timeframe(run_dir, str(symbol).upper(), str(timeframe).upper())
    accepted = _accepted_subset(
        audit,
        symbol=symbol,
        entry_reason=entry_reason,
        killzone=killzone,
        start=start,
        end=end,
    )

    lines = ["# WAIT_H4_RANGE Outcome Audit", "", "## Coverage", ""]
    lines.append(f"- Run directory: `{run_dir}`")
    lines.append(f"- Symbol/timeframe: `{str(symbol).upper()}` `{str(timeframe).upper()}`")
    lines.append(f"- Accepted-window filter: `{_fmt_ts(start)}` .. `{_fmt_ts(end)}`")
    lines.append(f"- Entry reason / killzone: `{str(entry_reason).upper()}` / `{str(killzone).upper()}`")
    lines.append(f"- Accepted rows found: `{len(accepted)}`")
    if accepted.empty:
        lines.append("")
        lines.append("No matching accepted rows were found.")
        return "\n".join(lines) + "\n"

    cluster_rows: List[Dict[str, object]] = []
    trade_rows: List[Dict[str, object]] = []
    cluster_order: Dict[str, str] = {}
    trade_issue_flags: List[str] = []

    for idx, (cluster_key, group) in enumerate(accepted.groupby("cluster_key", sort=True), start=1):
        cluster_id = f"C{idx}"
        cluster_order[cluster_key] = cluster_id
        side = _canon_side(group["side_key"].iloc[0])
        signal_times = group["time_ts"].tolist()
        signal_index = pd.Index(signal_times)
        cluster_trades = trades[
            (trades["symbol"] == str(symbol).upper())
            & (trades["side_key"] == side)
            & trades["signal_time_ts"].isin(signal_index)
        ].copy()
        dedup_events = mgmt[
            (mgmt["key_text_norm"] == str(cluster_key))
            & (mgmt["event_type_key"] == "SIGNAL_DEDUP_BLOCK")
        ].copy()
        same_bar_blocks = mgmt[
            (mgmt["time_ts"].isin(signal_index))
            & (mgmt["direction_key"] == side)
            & mgmt["event_type_key"].isin(["RR_QUALITY_BLOCK", "SIGNAL_BLOCK"])
        ].copy()

        cluster_rows.append(
            {
                "cluster_id": cluster_id,
                "date": group["time_ts"].min().strftime("%Y-%m-%d"),
                "side": side,
                "key_short": _short_key(cluster_key),
                "accepted_rows": int(len(group)),
                "executed_trades": int(len(cluster_trades)),
                "dedup_blocks": int(len(dedup_events)),
                "same_bar_blocks": _event_histogram(same_bar_blocks["event_type_key"].tolist()),
                "signal_window": f"{_fmt_ts(group['time_ts'].min())} .. {_fmt_ts(group['time_ts'].max())}",
                "trade_exits": _event_histogram(cluster_trades.get("exit_reason", pd.Series(dtype=object)).astype(str).tolist()),
            }
        )

        for _, trade in cluster_trades.sort_values("entry_time_ts").iterrows():
            ticket_key = str(trade.get("ticket_key") or "")
            trade_mgmt = mgmt[mgmt["ticket_key"] == ticket_key].copy()
            protect_updates = int((trade_mgmt["event_type_key"] == "TIME_MGMT_PROTECT_UPDATE").sum()) if not trade_mgmt.empty else 0
            close_events = trade_mgmt[trade_mgmt["event_type_key"].astype(str).str.startswith("TIME_MGMT_CLOSE_")].copy()
            close_reason_codes = close_events["reason_code_key"].tolist()
            initial_risk = _initial_risk(
                side,
                _to_float(trade.get("entry_price_num")),
                _to_float(trade.get("initial_sl_num")),
            )
            target_rr = _target_rr(
                side,
                _to_float(trade.get("entry_price_num")),
                _to_float(trade.get("initial_sl_num")),
                _to_float(trade.get("initial_tp_num")),
            )
            mfe_r = _to_float(trade.get("mfe_price_num")) / initial_risk if math.isfinite(initial_risk) and initial_risk > 0 else float("nan")
            mae_r = _to_float(trade.get("mae_price_num")) / initial_risk if math.isfinite(initial_risk) and initial_risk > 0 else float("nan")
            counterfactual = _counterfactual_outcome(
                raw,
                entry_time=trade.get("entry_time_ts"),
                side=side,
                sl=_to_float(trade.get("initial_sl_num")),
                tp=_to_float(trade.get("initial_tp_num")),
            )
            duration_bars = int(_to_float(trade.get("duration_bars_num")) or 0)
            left_grace = bool(duration_bars > int(grace_bars))
            assessment = _assessment(
                exit_reason=str(trade.get("exit_reason") or ""),
                counterfactual=str(counterfactual["outcome"]),
                protect_updates=protect_updates,
                left_grace=left_grace,
                duration_bars=duration_bars,
                grace_bars=grace_bars,
            )

            if "Potential downstream-management issue" in assessment:
                trade_issue_flags.append("downstream")
            elif "salvaged" in assessment.lower() or "Stopped out before protection" in assessment:
                trade_issue_flags.append("entry")
            else:
                trade_issue_flags.append("mixed")

            trade_rows.append(
                {
                    "cluster_id": cluster_id,
                    "ticket": ticket_key,
                    "side": side,
                    "signal_time": trade.get("signal_time_ts"),
                    "entry_time": trade.get("entry_time_ts"),
                    "exit_time": trade.get("exit_time_ts"),
                    "exit_reason": str(trade.get("exit_reason") or ""),
                    "target_rr": target_rr,
                    "realized_rr": _to_float(trade.get("rr_realized_num")),
                    "mfe_r": mfe_r,
                    "mae_r": mae_r,
                    "duration_bars": duration_bars,
                    "left_grace": left_grace,
                    "protect_updates": protect_updates,
                    "tm_close_reasons": _event_histogram(close_reason_codes),
                    "counterfactual": str(counterfactual["outcome"]),
                    "first_tp_touch_time": counterfactual["first_tp_touch_time"],
                    "first_sl_touch_time": counterfactual["first_sl_touch_time"],
                    "assessment": assessment,
                }
            )

    lines.append(f"- Distinct rearm clusters: `{len(cluster_rows)}`")
    lines.append(f"- Executed trades linked by `signal_time`: `{len(trade_rows)}`")
    lines.append("")

    lines.append("## Cluster Summary")
    lines.append("")
    lines.append("| Cluster | Date | Side | Key | Accepted | Executed | Dedup blocks | Same-bar blocks | Trade exits | Signal window |")
    lines.append("|---|---|---|---|---:|---:|---:|---|---|---|")
    for row in cluster_rows:
        lines.append(
            "| {cluster_id} | {date} | {side} | {key_short} | {accepted_rows} | {executed_trades} | {dedup_blocks} | {same_bar_blocks} | {trade_exits} | {signal_window} |".format(
                **row
            )
        )
    lines.append("")

    lines.append("## Executed Trade Detail")
    lines.append("")
    lines.append("| Cluster | Ticket | Signal | Exit reason | Target RR | Realized RR | MFE R | MAE R | Duration | Left grace | Protect updates | Counterfactual | Time-mgmt closes |")
    lines.append("|---|---:|---|---|---:|---:|---:|---:|---:|---|---:|---|---|")
    for row in trade_rows:
        lines.append(
            "| {cluster_id} | {ticket} | {signal_time} | {exit_reason} | {target_rr} | {realized_rr} | {mfe_r} | {mae_r} | {duration_bars} | {left_grace} | {protect_updates} | {counterfactual} | {tm_close_reasons} |".format(
                cluster_id=row["cluster_id"],
                ticket=row["ticket"],
                signal_time=_fmt_ts(row["signal_time"]),
                exit_reason=row["exit_reason"],
                target_rr=_fmt_num(row["target_rr"]),
                realized_rr=_fmt_num(row["realized_rr"]),
                mfe_r=_fmt_num(row["mfe_r"]),
                mae_r=_fmt_num(row["mae_r"]),
                duration_bars=int(row["duration_bars"]),
                left_grace="yes" if bool(row["left_grace"]) else "no",
                protect_updates=int(row["protect_updates"]),
                counterfactual=row["counterfactual"],
                tm_close_reasons=row["tm_close_reasons"],
            )
        )
    lines.append("")

    lines.append("## Trade Notes")
    lines.append("")
    for row in trade_rows:
        lines.append(f"- {row['cluster_id']} / ticket `{row['ticket']}`: {row['assessment']}")
        lines.append(
            f"  raw-path touch order `{row['counterfactual']}`; first TP touch `{_fmt_ts(row['first_tp_touch_time'])}`; first SL touch `{_fmt_ts(row['first_sl_touch_time'])}`."
        )
    lines.append("")

    salvage_count = sum(1 for row in trade_rows if "salvaged" in str(row["assessment"]).lower())
    pre_grace_stop_count = sum(
        1
        for row in trade_rows
        if "Stopped out before protection" in str(row["assessment"])
    )
    downstream_count = sum(1 for flag in trade_issue_flags if flag == "downstream")

    lines.append("## Interpretation")
    lines.append("")
    if len(trade_rows) and downstream_count == 0 and salvage_count + pre_grace_stop_count >= len(trade_rows):
        lines.append(
            "- Dominant issue: entry semantic quality dominates this family; downstream management is not the main failure driver on the executed sample."
        )
    elif downstream_count > 0:
        lines.append(
            "- Mixed result: at least one executed trade shows a `TP_BEFORE_SL` counterfactual, so downstream management still needs separate scrutiny."
        )
    else:
        lines.append(
            "- Evidence is mixed. The executed sample does not isolate a single dominant layer cleanly."
        )

    if salvage_count > 0:
        lines.append(
            f"- Time management helped on `{salvage_count}` trade(s), but only by converting otherwise `SL_BEFORE_TP` raw paths into small exits after grace."
        )
    if pre_grace_stop_count > 0:
        lines.append(
            f"- `{pre_grace_stop_count}` trade(s) hit stop-loss before leaving grace, so management never had a contractual chance to protect them."
        )
    lines.append(
        "- This report is read-only. It links accepted rows to realized trades by exact `signal_time` and uses the recorded trade levels for the raw-path counterfactual."
    )
    lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit accepted WAIT_H4_RANGE outcomes through execution and management.")
    parser.add_argument("--run-dir", required=True, help="Backtest output directory")
    parser.add_argument("--symbol", required=True, help="Symbol, for example USDJPY")
    parser.add_argument("--start", required=True, help="Accepted-window start timestamp")
    parser.add_argument("--end", required=True, help="Accepted-window end timestamp")
    parser.add_argument("--timeframe", default="M15", help="Raw timeframe file used for touch reconstruction")
    parser.add_argument("--entry-reason", default="WAIT_H4_RANGE", help="Blueprint entry reason filter")
    parser.add_argument("--killzone", default="ASIA", help="Killzone filter")
    parser.add_argument("--grace-bars", type=int, default=12, help="Time-management grace bars")
    parser.add_argument("--out-md", default="", help="Optional markdown output path")
    args = parser.parse_args()

    run_dir = Path(args.run_dir).resolve()
    start = pd.to_datetime(args.start, utc=True, errors="coerce")
    end = pd.to_datetime(args.end, utc=True, errors="coerce")
    if pd.isna(start) or pd.isna(end):
        raise SystemExit("Start/end timestamps could not be parsed.")

    report = build_report(
        run_dir,
        symbol=args.symbol,
        timeframe=args.timeframe,
        start=start,
        end=end,
        entry_reason=args.entry_reason,
        killzone=args.killzone,
        grace_bars=args.grace_bars,
    )
    out_path = Path(args.out_md).resolve() if args.out_md else (run_dir / "wait_h4_range_outcome_audit.md")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report, encoding="utf-8")
    print(f"report_md={out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
