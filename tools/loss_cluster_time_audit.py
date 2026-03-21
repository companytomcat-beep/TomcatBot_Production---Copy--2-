"""Build a focused markdown audit for loss clusters and time-management events."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List

import pandas as pd
from pandas.errors import EmptyDataError


def _canon_ticket(raw: object) -> str:
    if raw is None:
        return ""
    text = str(raw).strip()
    if not text or text.lower() == "nan":
        return ""
    try:
        num = float(text)
    except Exception:
        return text
    if num.is_integer():
        return str(int(num))
    return text


def _safe_read_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path)
    except FileNotFoundError:
        return pd.DataFrame()
    except EmptyDataError:
        return pd.DataFrame()


def _load_trades(run_dir: Path) -> pd.DataFrame:
    trades = _safe_read_csv(run_dir / "backtest_trades.csv")
    if trades.empty:
        return trades

    trades = trades.copy()
    trades["ticket_key"] = trades.get("ticket", pd.Series(dtype=object)).map(_canon_ticket)
    trades["entry_time_ts"] = pd.to_datetime(trades.get("entry_time"), utc=True, errors="coerce")
    trades["exit_time_ts"] = pd.to_datetime(trades.get("exit_time"), utc=True, errors="coerce")
    trades["net_pnl"] = pd.to_numeric(trades.get("net_pnl"), errors="coerce").fillna(0.0)
    trades["rr_realized"] = pd.to_numeric(trades.get("rr_realized"), errors="coerce")
    trades["duration_bars"] = pd.to_numeric(trades.get("duration_bars"), errors="coerce")
    trades["entry_day"] = trades["entry_time_ts"].dt.strftime("%Y-%m-%d").fillna("UNKNOWN")
    trades["entry_hour"] = trades["entry_time_ts"].dt.hour.fillna(-1).astype(int)
    trades["exit_reason"] = trades.get("exit_reason", pd.Series(dtype=object)).fillna("UNKNOWN").astype(str)
    trades["side"] = trades.get("side", pd.Series(dtype=object)).fillna("UNKNOWN").astype(str)

    initial_sl = pd.to_numeric(trades.get("initial_sl"), errors="coerce")
    final_sl = pd.to_numeric(trades.get("final_sl"), errors="coerce")
    both_nan = initial_sl.isna() & final_sl.isna()
    trades["sl_moved"] = (~both_nan) & (initial_sl.round(10) != final_sl.round(10))

    trades["be_updates_count"] = pd.to_numeric(trades.get("be_updates_count"), errors="coerce").fillna(0).astype(int)
    trades["trail_updates_count"] = pd.to_numeric(trades.get("trail_updates_count"), errors="coerce").fillna(0).astype(int)
    trades["partial_events_count"] = pd.to_numeric(trades.get("partial_events_count"), errors="coerce").fillna(0).astype(int)
    return trades


def _load_management(run_dir: Path) -> pd.DataFrame:
    mgmt = _safe_read_csv(run_dir / "management_events.csv")
    if mgmt.empty:
        return mgmt
    mgmt = mgmt.copy()
    mgmt["ticket_key"] = mgmt.get("ticket", pd.Series(dtype=object)).map(_canon_ticket)
    mgmt["time_ts"] = pd.to_datetime(mgmt.get("time"), utc=True, errors="coerce")
    mgmt["event_type"] = mgmt.get("event_type", pd.Series(dtype=object)).fillna("UNKNOWN").astype(str)
    mgmt["reason_code"] = mgmt.get("reason_code", pd.Series(dtype=object)).fillna("").astype(str)
    mgmt["age_bars"] = pd.to_numeric(mgmt.get("age_bars"), errors="coerce")
    mgmt["progress_r"] = pd.to_numeric(mgmt.get("progress_r"), errors="coerce")
    return mgmt


def _event_ticket_flags(mgmt: pd.DataFrame) -> pd.DataFrame:
    if mgmt.empty:
        return pd.DataFrame(columns=["ticket_key"])

    rows: List[Dict[str, object]] = []
    for ticket_key, grp in mgmt.groupby("ticket_key", dropna=False):
        if not str(ticket_key):
            continue
        event_types = grp["event_type"].astype(str)
        rows.append(
            {
                "ticket_key": str(ticket_key),
                "tm_protected": bool((event_types == "TIME_MGMT_EDGE_INVALID_PROTECTED").any()),
                "tm_close": bool(event_types.str.startswith("TIME_MGMT_CLOSE_").any()),
                "tm_protect_update": bool((event_types == "TIME_MGMT_PROTECT_UPDATE").any()),
                "tm_event_count": int(len(grp)),
                "tm_reason_codes": "|".join(sorted({x for x in grp["reason_code"].astype(str) if x})),
            }
        )
    return pd.DataFrame(rows)


def _attach_management_flags(trades: pd.DataFrame, mgmt: pd.DataFrame) -> pd.DataFrame:
    if trades.empty:
        return trades
    flags = _event_ticket_flags(mgmt)
    if flags.empty:
        out = trades.copy()
        out["tm_protected"] = False
        out["tm_close"] = False
        out["tm_protect_update"] = False
        out["tm_event_count"] = 0
        out["tm_reason_codes"] = ""
        return out
    out = trades.merge(flags, on="ticket_key", how="left")
    for col in ("tm_protected", "tm_close", "tm_protect_update"):
        out[col] = out[col].fillna(False).astype(bool)
    out["tm_event_count"] = pd.to_numeric(out["tm_event_count"], errors="coerce").fillna(0).astype(int)
    out["tm_reason_codes"] = out["tm_reason_codes"].fillna("").astype(str)
    return out


def _mix(series: pd.Series, limit: int = 3) -> str:
    if series.empty:
        return "-"
    vc = series.astype(str).replace("", pd.NA).dropna().value_counts().head(limit)
    if vc.empty:
        return "-"
    return ", ".join(f"{idx}:{int(val)}" for idx, val in vc.items())


def _format_num(value: object, digits: int = 2) -> str:
    try:
        return f"{float(value):.{digits}f}"
    except Exception:
        return "-"


def _build_loss_bursts(trades: pd.DataFrame, *, max_gap_minutes: int, top_n: int) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame()

    losing = trades[trades["net_pnl"] < 0].copy()
    losing = losing.sort_values(["entry_time_ts", "ticket_key"]).reset_index(drop=True)
    if losing.empty:
        return pd.DataFrame()

    burst_ids: List[int] = []
    current_burst = 0
    prev_time = None
    prev_day = None
    for _, row in losing.iterrows():
        now = row.get("entry_time_ts")
        now_day = row.get("entry_day")
        new_burst = False
        if prev_time is None or pd.isna(now):
            new_burst = True
        else:
            gap_minutes = (now - prev_time).total_seconds() / 60.0
            if gap_minutes > float(max_gap_minutes) or now_day != prev_day:
                new_burst = True
        if new_burst:
            current_burst += 1
        burst_ids.append(current_burst)
        prev_time = now
        prev_day = now_day

    losing["burst_id"] = burst_ids
    rows: List[Dict[str, object]] = []
    for burst_id, grp in losing.groupby("burst_id"):
        rows.append(
            {
                "burst_id": int(burst_id),
                "start": grp["entry_time_ts"].min(),
                "end": grp["entry_time_ts"].max(),
                "entry_day": grp["entry_day"].iloc[0],
                "trades": int(len(grp)),
                "net_pnl": float(grp["net_pnl"].sum()),
                "avg_rr": float(grp["rr_realized"].dropna().mean()) if grp["rr_realized"].notna().any() else None,
                "sides": _mix(grp["side"]),
                "exit_reasons": _mix(grp["exit_reason"]),
                "sl_moved_trades": int(grp["sl_moved"].astype(bool).sum()),
                "tm_protected_trades": int(grp["tm_protected"].astype(bool).sum()),
                "tm_close_trades": int(grp["tm_close"].astype(bool).sum()),
                "tm_protect_updates": int(grp["tm_protect_update"].astype(bool).sum()),
            }
        )
    out = pd.DataFrame(rows)
    return out.sort_values(["net_pnl", "trades"], ascending=[True, False]).head(max(1, top_n))


def _build_tm_trade_view(trades: pd.DataFrame) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame()
    subset = trades[(trades["tm_protected"]) | (trades["tm_close"]) | (trades["tm_protect_update"])].copy()
    if subset.empty:
        return pd.DataFrame()
    subset = subset.sort_values(["entry_time_ts", "ticket_key"])
    cols = [
        "ticket_key",
        "symbol",
        "side",
        "entry_time",
        "exit_time",
        "entry_day",
        "net_pnl",
        "rr_realized",
        "duration_bars",
        "exit_reason",
        "sl_moved",
        "tm_protected",
        "tm_close",
        "tm_protect_update",
        "tm_reason_codes",
    ]
    existing = [c for c in cols if c in subset.columns]
    return subset[existing].head(20)


def render_md(trades: pd.DataFrame, mgmt: pd.DataFrame, *, max_gap_minutes: int, top_n: int) -> str:
    lines = ["# Loss Cluster and Time-Management Audit", ""]

    if trades.empty:
        lines.append("- No `backtest_trades.csv` rows were found.")
        return "\n".join(lines) + "\n"

    total = int(len(trades))
    losses = trades[trades["net_pnl"] < 0]
    wins = trades[trades["net_pnl"] > 0]
    lines.append("## Headline")
    lines.append("")
    lines.append(f"- Trades: {total}")
    lines.append(f"- Net PnL: {_format_num(trades['net_pnl'].sum())}")
    lines.append(f"- Winning trades: {int(len(wins))}")
    lines.append(f"- Losing trades: {int(len(losses))}")
    lines.append(f"- Stop-loss exits: {int((trades['exit_reason'] == 'stop_loss').sum())}")
    lines.append("")

    lines.append("## Worst Loss Days")
    lines.append("")
    day_rows = (
        trades.groupby("entry_day", dropna=False)["net_pnl"]
        .agg(["count", "sum", "mean"])
        .sort_values(["sum", "count"], ascending=[True, False])
        .head(max(1, top_n))
    )
    lines.append("| Day | Trades | Net PnL | Mean PnL |")
    lines.append("|---|---:|---:|---:|")
    for day, row in day_rows.iterrows():
        lines.append(f"| {day} | {int(row['count'])} | {_format_num(row['sum'])} | {_format_num(row['mean'])} |")
    lines.append("")

    lines.append("## Worst Loss Hours (UTC)")
    lines.append("")
    hour_rows = (
        trades[trades["entry_hour"] >= 0]
        .groupby("entry_hour")["net_pnl"]
        .agg(["count", "sum", "mean"])
        .sort_values(["sum", "count"], ascending=[True, False])
        .head(max(1, top_n))
    )
    lines.append("| Hour | Trades | Net PnL | Mean PnL |")
    lines.append("|---|---:|---:|---:|")
    for hour, row in hour_rows.iterrows():
        lines.append(f"| {int(hour):02d}:00 | {int(row['count'])} | {_format_num(row['sum'])} | {_format_num(row['mean'])} |")
    lines.append("")

    lines.append("## Side Summary")
    lines.append("")
    side_rows = trades.groupby("side")["net_pnl"].agg(["count", "sum", "mean"]).sort_values("sum")
    lines.append("| Side | Trades | Net PnL | Mean PnL |")
    lines.append("|---|---:|---:|---:|")
    for side, row in side_rows.iterrows():
        lines.append(f"| {side} | {int(row['count'])} | {_format_num(row['sum'])} | {_format_num(row['mean'])} |")
    lines.append("")

    lines.append(f"## Loss Bursts (gap <= {int(max_gap_minutes)} minutes)")
    lines.append("")
    bursts = _build_loss_bursts(trades, max_gap_minutes=max_gap_minutes, top_n=top_n)
    if bursts.empty:
        lines.append("- No losing bursts were found.")
    else:
        lines.append("| Day | Start | End | Trades | Net PnL | Avg RR | Sides | Exit reasons | SL moved | TM protected | TM close | TM protect updates |")
        lines.append("|---|---|---|---:|---:|---:|---|---|---:|---:|---:|---:|")
        for _, row in bursts.iterrows():
            start = pd.to_datetime(row["start"], utc=True, errors="coerce")
            end = pd.to_datetime(row["end"], utc=True, errors="coerce")
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(row["entry_day"]),
                        start.isoformat() if pd.notna(start) else "-",
                        end.isoformat() if pd.notna(end) else "-",
                        str(int(row["trades"])),
                        _format_num(row["net_pnl"]),
                        _format_num(row["avg_rr"], 3),
                        str(row["sides"]),
                        str(row["exit_reasons"]),
                        str(int(row["sl_moved_trades"])),
                        str(int(row["tm_protected_trades"])),
                        str(int(row["tm_close_trades"])),
                        str(int(row["tm_protect_updates"])),
                    ]
                )
                + " |"
            )
    lines.append("")

    lines.append("## Stop-Loss With vs Without SL Move")
    lines.append("")
    stop_rows = trades[trades["exit_reason"] == "stop_loss"].copy()
    if stop_rows.empty:
        lines.append("- No stop-loss exits were found.")
    else:
        stop_summary = stop_rows.groupby("sl_moved")["net_pnl"].agg(["count", "sum", "mean"]).sort_index()
        lines.append("| SL moved | Trades | Net PnL | Mean PnL |")
        lines.append("|---|---:|---:|---:|")
        for sl_moved, row in stop_summary.iterrows():
            lines.append(
                f"| {bool(sl_moved)} | {int(row['count'])} | {_format_num(row['sum'])} | {_format_num(row['mean'])} |"
            )
    lines.append("")

    lines.append("## Time-Management Events")
    lines.append("")
    if mgmt.empty:
        lines.append("- No `management_events.csv` rows were found.")
    else:
        tm_rows = (
            mgmt.groupby(["event_type", "reason_code"], dropna=False)
            .size()
            .reset_index(name="count")
            .sort_values(["count", "event_type"], ascending=[False, True])
            .head(max(3, top_n * 2))
        )
        lines.append("| Event type | Reason code | Count |")
        lines.append("|---|---|---:|")
        for _, row in tm_rows.iterrows():
            lines.append(f"| {row['event_type']} | {row['reason_code'] or '-'} | {int(row['count'])} |")
    lines.append("")

    lines.append("## Time-Management Impacted Trades")
    lines.append("")
    tm_view = _build_tm_trade_view(trades)
    if tm_view.empty:
        lines.append("- No trade had time-management or protective-update linkage.")
    else:
        lines.append("| Ticket | Side | Entry day | Net PnL | RR | Duration bars | Exit reason | SL moved | Protected | TM close | Protect update | Reason codes |")
        lines.append("|---|---|---|---:|---:|---:|---|---|---|---|---|---|")
        for _, row in tm_view.iterrows():
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(row.get("ticket_key", "-")),
                        str(row.get("side", "-")),
                        str(row.get("entry_day", "-")),
                        _format_num(row.get("net_pnl")),
                        _format_num(row.get("rr_realized"), 3),
                        _format_num(row.get("duration_bars"), 0),
                        str(row.get("exit_reason", "-")),
                        str(bool(row.get("sl_moved", False))),
                        str(bool(row.get("tm_protected", False))),
                        str(bool(row.get("tm_close", False))),
                        str(bool(row.get("tm_protect_update", False))),
                        str(row.get("tm_reason_codes", "-") or "-"),
                    ]
                )
                + " |"
            )
    lines.append("")
    return "\n".join(lines) + "\n"


def build_report(run_dir: Path, *, max_gap_minutes: int = 90, top_n: int = 8) -> str:
    trades = _load_trades(run_dir)
    mgmt = _load_management(run_dir)
    trades = _attach_management_flags(trades, mgmt)
    return render_md(trades, mgmt, max_gap_minutes=max_gap_minutes, top_n=top_n)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build loss-cluster and time-management audit")
    parser.add_argument("--run-dir", required=True, help="Backtest output directory containing trades and management CSV files")
    parser.add_argument("--out-md", default="", help="Optional markdown output path")
    parser.add_argument("--gap-minutes", type=int, default=90, help="Max entry-time gap between losing trades inside one burst")
    parser.add_argument("--top-n", type=int, default=8, help="Number of top rows to keep in each summary section")
    args = parser.parse_args()

    run_dir = Path(args.run_dir).resolve()
    out_md = Path(args.out_md).resolve() if args.out_md else (run_dir / "loss_cluster_time_mgmt_audit.md")
    out_md.parent.mkdir(parents=True, exist_ok=True)

    report = build_report(run_dir, max_gap_minutes=max(1, args.gap_minutes), top_n=max(1, args.top_n))
    out_md.write_text(report, encoding="utf-8")

    print(f"Audit MD: {out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
