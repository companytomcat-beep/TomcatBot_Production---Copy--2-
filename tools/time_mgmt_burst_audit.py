"""Render a focused markdown audit for time-management behavior inside a burst window."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import pandas as pd
from pandas.errors import EmptyDataError

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from execution_layer.time_management import evaluate_trade_time_state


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
    trades["symbol"] = trades.get("symbol", pd.Series(dtype=object)).fillna("").astype(str)
    trades["side"] = trades.get("side", pd.Series(dtype=object)).fillna("").astype(str).str.upper()
    trades["entry_time_ts"] = pd.to_datetime(trades.get("entry_time"), utc=True, errors="coerce")
    trades["exit_time_ts"] = pd.to_datetime(trades.get("exit_time"), utc=True, errors="coerce")
    trades["duration_bars"] = pd.to_numeric(trades.get("duration_bars"), errors="coerce").fillna(0).astype(int)
    trades["entry_price_num"] = pd.to_numeric(trades.get("entry_price"), errors="coerce")
    trades["initial_sl_num"] = pd.to_numeric(trades.get("initial_sl"), errors="coerce")
    return trades


def _load_management(run_dir: Path) -> pd.DataFrame:
    mgmt = _safe_read_csv(run_dir / "management_events.csv")
    if mgmt.empty:
        return mgmt

    mgmt = mgmt.copy()
    mgmt["ticket_key"] = mgmt.get("ticket", pd.Series(dtype=object)).map(_canon_ticket)
    mgmt["time_ts"] = pd.to_datetime(mgmt.get("time"), utc=True, errors="coerce")
    mgmt["event_type"] = mgmt.get("event_type", pd.Series(dtype=object)).fillna("").astype(str)
    mgmt["reason_code"] = mgmt.get("reason_code", pd.Series(dtype=object)).fillna("").astype(str)
    return mgmt


def _load_raw_timeframe(run_dir: Path, symbol: str, timeframe: str) -> pd.DataFrame:
    path = run_dir / "raw_data" / f"{symbol}_{timeframe}.csv"
    raw = _safe_read_csv(path)
    if raw.empty:
        return raw
    raw = raw.copy()
    raw["time_ts"] = pd.to_datetime(raw.get("time"), utc=True, errors="coerce")
    return raw


def _find_raw_index(raw: pd.DataFrame, ts: pd.Timestamp) -> Optional[int]:
    if raw.empty or pd.isna(ts):
        return None
    exact = raw.index[raw["time_ts"] == ts]
    if len(exact):
        return int(exact[0])
    before = raw.index[raw["time_ts"] <= ts]
    if len(before):
        return int(before[-1])
    return None


def _resolve_entry_bar_index(trade: pd.Series, raw: pd.DataFrame) -> Optional[int]:
    existing = pd.to_numeric(pd.Series([trade.get("entry_bar_index")]), errors="coerce").iloc[0]
    if pd.notna(existing):
        return int(existing)

    exit_idx = _find_raw_index(raw, trade.get("exit_time_ts"))
    if exit_idx is None:
        return None
    duration = int(trade.get("duration_bars", 0) or 0)
    return max(0, int(exit_idx) - duration)


def _phase(age_bars: int, *, grace_bars: int, protection_bars: int, hard_bars: int) -> str:
    if age_bars <= grace_bars:
        return "GRACE"
    if age_bars <= protection_bars:
        return "PROTECTION"
    if age_bars <= hard_bars:
        return "HARD"
    return "POST_HARD"


def _trace_trade(
    trade: pd.Series,
    raw: pd.DataFrame,
    mgmt: pd.DataFrame,
    *,
    grace_bars: int,
    protection_bars: int,
    hard_bars: int,
    min_progress_r: float,
) -> pd.DataFrame:
    entry_time_ts = trade.get("entry_time_ts")
    exit_time_ts = trade.get("exit_time_ts")
    entry_bar_index = _resolve_entry_bar_index(trade, raw)
    if entry_bar_index is None or pd.isna(entry_time_ts) or pd.isna(exit_time_ts):
        return pd.DataFrame()

    ticket_key = str(trade.get("ticket_key") or "")
    current_rows = raw[(raw["time_ts"] >= entry_time_ts) & (raw["time_ts"] <= exit_time_ts)].copy()
    if current_rows.empty:
        return pd.DataFrame()

    mgmt_by_time: Dict[pd.Timestamp, List[str]] = {}
    mgmt_for_ticket = mgmt[mgmt["ticket_key"] == ticket_key].copy()
    for time_ts, grp in mgmt_for_ticket.groupby("time_ts", dropna=False):
        if pd.isna(time_ts):
            continue
        parts: List[str] = []
        for _, row in grp.iterrows():
            evt = str(row.get("event_type") or "").strip()
            reason = str(row.get("reason_code") or "").strip()
            if evt and reason:
                parts.append(f"{evt}:{reason}")
            elif evt:
                parts.append(evt)
        mgmt_by_time[time_ts] = parts

    trade_payload = {
        "type": trade.get("side"),
        "entry_price": trade.get("entry_price_num"),
        "initial_sl": trade.get("initial_sl_num"),
        "entry_time": trade.get("entry_time"),
        "entry_bar_index": entry_bar_index,
    }
    cfg = {
        "time_mgmt_min_progress_r": float(min_progress_r),
        "time_mgmt_grace_bars": int(grace_bars),
        "time_mgmt_protection_bars": int(protection_bars),
        "time_mgmt_hard_bars": int(hard_bars),
        "time_mgmt_allow_loss_exit": False,
    }

    rows: List[Dict[str, object]] = []
    for raw_idx, row in current_rows.iterrows():
        hist = raw.iloc[: int(raw_idx) + 1].copy()
        state = evaluate_trade_time_state(trade_payload, hist, cfg)
        age_bars = int(state.get("age_bars", 0) or 0)
        progress_r = float(state.get("progress_r", 0.0) or 0.0)
        phase = _phase(
            age_bars,
            grace_bars=grace_bars,
            protection_bars=protection_bars,
            hard_bars=hard_bars,
        )
        within_band = bool(abs(progress_r) < float(min_progress_r))
        would_tighten = bool(phase == "PROTECTION" and within_band)
        time_ts = row.get("time_ts")
        rows.append(
            {
                "ticket_key": ticket_key,
                "time_ts": time_ts,
                "age_bars": age_bars,
                "phase": phase,
                "progress_r": progress_r,
                "stalled": bool(state.get("is_stalled", False)),
                "edge_invalid": bool(state.get("is_edge_invalid", False)),
                "invalid_reasons": "|".join(str(x) for x in (state.get("invalid_reasons") or []) if str(x).strip()),
                "within_protect_band": within_band,
                "would_tighten": would_tighten,
                "events": " | ".join(mgmt_by_time.get(time_ts, [])),
            }
        )
    return pd.DataFrame(rows)


def _fmt_ts(value: object) -> str:
    if value is None or pd.isna(value):
        return "-"
    try:
        return pd.Timestamp(value).isoformat()
    except Exception:
        return str(value)


def _fmt_num(value: object, digits: int = 3) -> str:
    try:
        return f"{float(value):.{digits}f}"
    except Exception:
        return "-"


def _trade_initial_risk(trade: pd.Series) -> Optional[float]:
    try:
        entry = float(trade.get("entry_price_num"))
        sl = float(trade.get("initial_sl_num"))
    except Exception:
        return None
    side = str(trade.get("side") or "").upper()
    if side == "BUY" and entry > sl:
        return float(entry - sl)
    if side == "SELL" and sl > entry:
        return float(sl - entry)
    return None


def _build_trade_summary(
    trade: pd.Series,
    trace_df: pd.DataFrame,
    mgmt: pd.DataFrame,
    *,
    grace_bars: int,
    min_progress_r: float,
) -> Dict[str, object]:
    ticket_key = str(trade.get("ticket_key") or "")
    mgmt_ticket = mgmt[mgmt["ticket_key"] == ticket_key].copy()
    protect_updates = int((mgmt_ticket["event_type"] == "TIME_MGMT_PROTECT_UPDATE").sum()) if not mgmt_ticket.empty else 0
    close_events = (
        int(mgmt_ticket["event_type"].astype(str).str.startswith("TIME_MGMT_CLOSE_").sum()) if not mgmt_ticket.empty else 0
    )

    initial_risk = _trade_initial_risk(trade)
    summary: Dict[str, object] = {
        "ticket_key": ticket_key,
        "entry_time": trade.get("entry_time"),
        "exit_time": trade.get("exit_time"),
        "duration_bars": int(trade.get("duration_bars", 0) or 0),
        "initial_risk": initial_risk,
        "protect_updates": protect_updates,
        "close_events": close_events,
        "max_age_bars": None,
        "left_grace": False,
        "first_protection_time": None,
        "eligible_protection_bars": 0,
        "first_eligible_time": None,
        "explanation": "missing trace rows",
    }
    if trace_df.empty:
        return summary

    max_age = int(trace_df["age_bars"].max())
    left_grace = bool(max_age > grace_bars)
    protection_rows = trace_df[trace_df["phase"] == "PROTECTION"].copy()
    eligible_rows = protection_rows[protection_rows["would_tighten"]].copy()
    first_protection_time = protection_rows["time_ts"].iloc[0] if not protection_rows.empty else None
    first_eligible_time = eligible_rows["time_ts"].iloc[0] if not eligible_rows.empty else None

    explanation: str
    if not left_grace:
        explanation = "Never left the grace window."
    elif protect_updates > 0:
        explanation = (
            f"Protection updated on {_fmt_ts(mgmt_ticket[mgmt_ticket['event_type'] == 'TIME_MGMT_PROTECT_UPDATE']['time_ts'].iloc[0])} "
            f"after entering protection on {_fmt_ts(first_protection_time)}."
        )
    elif protection_rows.empty:
        explanation = "Closed before any protection-phase bar was reached."
    elif eligible_rows.empty:
        first_row = protection_rows.iloc[0]
        explanation = (
            f"Entered protection on {_fmt_ts(first_protection_time)} with progress "
            f"{_fmt_num(first_row['progress_r'])}R, outside the +/-{_fmt_num(min_progress_r)}R tighten band."
        )
    else:
        explanation = "Had eligible protection bars but no protect-update event; inspect runtime linkage."

    summary.update(
        {
            "max_age_bars": max_age,
            "left_grace": left_grace,
            "first_protection_time": first_protection_time,
            "eligible_protection_bars": int(len(eligible_rows)),
            "first_eligible_time": first_eligible_time,
            "explanation": explanation,
        }
    )
    return summary


def _select_tickets(values: Optional[Iterable[str]]) -> List[str]:
    return [_canon_ticket(v) for v in (values or []) if _canon_ticket(v)]


def render_md(
    trades: pd.DataFrame,
    mgmt: pd.DataFrame,
    raw: pd.DataFrame,
    *,
    symbol: str,
    timeframe: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
    grace_bars: int,
    protection_bars: int,
    hard_bars: int,
    min_progress_r: float,
    compare_tickets: Optional[Iterable[str]] = None,
) -> str:
    compare_ticket_keys = _select_tickets(compare_tickets)
    burst_trades = trades[
        (trades["symbol"] == str(symbol))
        & (trades["entry_time_ts"] >= start)
        & (trades["entry_time_ts"] <= end)
    ].copy()
    burst_trades = burst_trades.sort_values(["entry_time_ts", "ticket_key"]).reset_index(drop=True)

    if burst_trades.empty:
        return "# Time-Management Burst Audit\n\n- No trades matched the requested burst window.\n"

    trace_by_ticket: Dict[str, pd.DataFrame] = {}
    for _, trade in burst_trades.iterrows():
        trace_by_ticket[str(trade["ticket_key"])] = _trace_trade(
            trade,
            raw,
            mgmt,
            grace_bars=grace_bars,
            protection_bars=protection_bars,
            hard_bars=hard_bars,
            min_progress_r=min_progress_r,
        )

    burst_summary_rows = [
        _build_trade_summary(
            trade,
            trace_by_ticket.get(str(trade["ticket_key"]), pd.DataFrame()),
            mgmt,
            grace_bars=grace_bars,
            min_progress_r=min_progress_r,
        )
        for _, trade in burst_trades.iterrows()
    ]
    burst_summary = pd.DataFrame(burst_summary_rows)

    comparator_rows: List[Dict[str, object]] = []
    for ticket_key in compare_ticket_keys:
        cmp_trade = trades[trades["ticket_key"] == ticket_key]
        if cmp_trade.empty:
            continue
        trade = cmp_trade.iloc[0]
        trace_df = _trace_trade(
            trade,
            raw,
            mgmt,
            grace_bars=grace_bars,
            protection_bars=protection_bars,
            hard_bars=hard_bars,
            min_progress_r=min_progress_r,
        )
        trace_by_ticket[ticket_key] = trace_df
        comparator_rows.append(
            _build_trade_summary(
                trade,
                trace_df,
                mgmt,
                grace_bars=grace_bars,
                min_progress_r=min_progress_r,
            )
        )
    comparator_summary = pd.DataFrame(comparator_rows)

    burst_left_grace = int(burst_summary["left_grace"].astype(bool).sum()) if not burst_summary.empty else 0
    burst_updates = int(burst_summary["protect_updates"].sum()) if not burst_summary.empty else 0
    burst_eligible = int(burst_summary["eligible_protection_bars"].sum()) if not burst_summary.empty else 0

    headline = "The burst trades did not miss a protect-update bug."
    no_update = burst_summary[(burst_summary["left_grace"]) & (burst_summary["protect_updates"] == 0)]
    if not no_update.empty:
        top = no_update.sort_values(["eligible_protection_bars", "max_age_bars"], ascending=[True, False]).iloc[0]
        headline = (
            f"Ticket {top['ticket_key']} was the only burst trade to leave grace without a protect update, "
            f"and it entered protection already outside the +/-{_fmt_num(min_progress_r)}R tighten band."
        )

    lines = ["# Time-Management Burst Audit", "", "## Headline", ""]
    lines.append(f"- Symbol/timeframe: `{symbol}` `{timeframe}`")
    lines.append(f"- Burst window: `{_fmt_ts(start)}` .. `{_fmt_ts(end)}`")
    lines.append(f"- Burst trades: `{int(len(burst_summary))}`")
    lines.append(f"- Burst trades leaving grace: `{burst_left_grace}`")
    lines.append(f"- Burst protect-update events: `{burst_updates}`")
    lines.append(f"- Burst eligible protection bars: `{burst_eligible}`")
    lines.append(f"- Key finding: {headline}")
    lines.append("")

    lines.append("## Burst Trade Summary")
    lines.append("")
    lines.append("| Ticket | Entry | Exit | Duration | Initial risk | Max age | Left grace | First protection bar | Eligible bars | Protect updates | Close events | Explanation |")
    lines.append("|---|---|---|---:|---:|---:|---|---|---:|---:|---:|---|")
    for _, row in burst_summary.iterrows():
        lines.append(
            "| {ticket} | {entry} | {exit} | {duration} | {risk} | {max_age} | {left_grace} | {first_protect} | {eligible} | {updates} | {closes} | {explanation} |".format(
                ticket=row["ticket_key"],
                entry=_fmt_ts(row["entry_time"]),
                exit=_fmt_ts(row["exit_time"]),
                duration=int(row["duration_bars"]),
                risk=_fmt_num(row["initial_risk"]),
                max_age="-" if pd.isna(row["max_age_bars"]) else int(row["max_age_bars"]),
                left_grace="yes" if bool(row["left_grace"]) else "no",
                first_protect=_fmt_ts(row["first_protection_time"]),
                eligible=int(row["eligible_protection_bars"]),
                updates=int(row["protect_updates"]),
                closes=int(row["close_events"]),
                explanation=str(row["explanation"]).replace("|", "/"),
            )
        )
    lines.append("")

    if not comparator_summary.empty:
        lines.append("## Comparator Tickets")
        lines.append("")
        lines.append("| Ticket | Entry | Exit | Duration | Initial risk | First protection bar | Eligible bars | Protect updates | Explanation |")
        lines.append("|---|---|---|---:|---:|---|---:|---:|---|")
        for _, row in comparator_summary.iterrows():
            lines.append(
                "| {ticket} | {entry} | {exit} | {duration} | {risk} | {first_protect} | {eligible} | {updates} | {explanation} |".format(
                    ticket=row["ticket_key"],
                    entry=_fmt_ts(row["entry_time"]),
                    exit=_fmt_ts(row["exit_time"]),
                    duration=int(row["duration_bars"]),
                    risk=_fmt_num(row["initial_risk"]),
                    first_protect=_fmt_ts(row["first_protection_time"]),
                    eligible=int(row["eligible_protection_bars"]),
                    updates=int(row["protect_updates"]),
                    explanation=str(row["explanation"]).replace("|", "/"),
                )
            )
        lines.append("")

    detail_tickets: List[str] = []
    detail_tickets.extend(compare_ticket_keys)
    detail_tickets.extend(
        [
            str(row["ticket_key"])
            for _, row in burst_summary.iterrows()
            if bool(row["left_grace"]) or int(row["protect_updates"]) > 0
        ]
    )
    seen = set()
    ordered_detail_tickets = [x for x in detail_tickets if x and not (x in seen or seen.add(x))]

    if ordered_detail_tickets:
        lines.append("## Detailed Traces")
        lines.append("")
    for ticket_key in ordered_detail_tickets:
        trace_df = trace_by_ticket.get(ticket_key)
        if trace_df is None or trace_df.empty:
            continue
        lines.append(f"### Ticket {ticket_key}")
        lines.append("")
        lines.append("| Time | Age | Phase | Progress R | In protect band | Would tighten | Events |")
        lines.append("|---|---:|---|---:|---|---|---|")
        for _, row in trace_df.iterrows():
            lines.append(
                "| {time} | {age} | {phase} | {progress} | {band} | {tighten} | {events} |".format(
                    time=_fmt_ts(row["time_ts"]),
                    age=int(row["age_bars"]),
                    phase=row["phase"],
                    progress=_fmt_num(row["progress_r"]),
                    band="yes" if bool(row["within_protect_band"]) else "no",
                    tighten="yes" if bool(row["would_tighten"]) else "no",
                    events=str(row["events"] or "-").replace("|", "/") if str(row["events"] or "").strip() else "-",
                )
            )
        lines.append("")

    lines.append("## Notes")
    lines.append("")
    lines.append(
        "- Age reconstruction prefers `entry_bar_index` from the trade row when available; otherwise it derives it as `exit_bar_index - duration_bars`, matching the backtest broker contract."
    )
    lines.append(
        "- The protect-update contract only tightens inside the protection phase when `abs(progress_r) < min_progress_r`."
    )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit time-management behavior inside a burst window.")
    parser.add_argument("--run-dir", required=True, help="Backtest output directory")
    parser.add_argument("--symbol", required=True, help="Symbol, for example USDJPY")
    parser.add_argument("--timeframe", default="M15", help="Entry timeframe raw-data file to use")
    parser.add_argument("--start", required=True, help="Burst window start timestamp")
    parser.add_argument("--end", required=True, help="Burst window end timestamp")
    parser.add_argument("--grace-bars", type=int, default=12)
    parser.add_argument("--protection-bars", type=int, default=24)
    parser.add_argument("--hard-bars", type=int, default=48)
    parser.add_argument("--min-progress-r", type=float, default=0.2)
    parser.add_argument("--compare-ticket", nargs="*", default=[], help="Optional comparator tickets")
    parser.add_argument("--output", help="Optional markdown output path")
    args = parser.parse_args()

    run_dir = Path(args.run_dir)
    trades = _load_trades(run_dir)
    mgmt = _load_management(run_dir)
    raw = _load_raw_timeframe(run_dir, args.symbol, args.timeframe)
    if trades.empty:
        raise SystemExit("No backtest trades were found.")
    if raw.empty:
        raise SystemExit(f"No raw data file was found for {args.symbol}_{args.timeframe}.")

    start = pd.to_datetime(args.start, utc=True, errors="coerce")
    end = pd.to_datetime(args.end, utc=True, errors="coerce")
    if pd.isna(start) or pd.isna(end):
        raise SystemExit("Start/end timestamps could not be parsed.")

    report = render_md(
        trades,
        mgmt,
        raw,
        symbol=args.symbol,
        timeframe=args.timeframe,
        start=start,
        end=end,
        grace_bars=args.grace_bars,
        protection_bars=args.protection_bars,
        hard_bars=args.hard_bars,
        min_progress_r=args.min_progress_r,
        compare_tickets=args.compare_ticket,
    )

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report, encoding="utf-8")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
