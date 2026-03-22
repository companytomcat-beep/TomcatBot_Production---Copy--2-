"""Audit repeated blueprint signal re-arming on a focused burst window."""

from __future__ import annotations

import argparse
from collections import Counter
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


def _safe_read_json(path: Path) -> Dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return raw if isinstance(raw, dict) else {}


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


def _canon_side(raw: object) -> str:
    text = str(raw or "").strip().upper()
    if text.startswith("B"):
        return "BUY"
    if text.startswith("S"):
        return "SELL"
    return text or "NONE"


def _load_runtime_stats(run_dir: Path) -> Dict[str, Any]:
    report = _safe_read_json(run_dir / "backtest_report.json")
    node = report.get("runtime_flow_stats", {})
    if isinstance(node, str):
        try:
            node = json.loads(node)
        except Exception:
            node = {}
    return node if isinstance(node, dict) else {}


def _load_trades(run_dir: Path) -> pd.DataFrame:
    trades = _safe_read_csv(run_dir / "backtest_trades.csv")
    if trades.empty:
        return trades
    trades = trades.copy()
    trades["symbol"] = trades.get("symbol", pd.Series(dtype=object)).fillna("").astype(str).str.upper()
    trades["side"] = trades.get("side", pd.Series(dtype=object)).map(_canon_side)
    trades["signal_time_ts"] = pd.to_datetime(trades.get("signal_time"), utc=True, errors="coerce")
    trades["entry_time_ts"] = pd.to_datetime(trades.get("entry_time"), utc=True, errors="coerce")
    trades["exit_time_ts"] = pd.to_datetime(trades.get("exit_time"), utc=True, errors="coerce")
    trades["ticket_key"] = trades.get("ticket", pd.Series(dtype=object)).fillna("").astype(str)
    for col in (
        "entry_price",
        "exit_price",
        "initial_sl",
        "initial_tp",
        "final_sl",
        "final_tp",
        "gross_pnl",
        "net_pnl",
        "risk_amount_at_entry",
        "duration_hours",
        "duration_bars",
        "mfe_price",
        "mae_price",
        "rr_realized",
        "trail_updates_count",
        "be_updates_count",
        "partial_events_count",
        "sltp_modifications",
    ):
        trades[f"{col}_num"] = _to_num(trades.get(col, pd.Series(dtype=object)))
    trades["exit_reason"] = trades.get("exit_reason", pd.Series(dtype=object)).fillna("").astype(str)
    trades["last_sl_update_reason"] = trades.get("last_sl_update_reason", pd.Series(dtype=object)).fillna("").astype(str)
    return trades


def _load_management_events(run_dir: Path) -> pd.DataFrame:
    events = _safe_read_csv(run_dir / "management_events.csv")
    if events.empty:
        return events
    events = events.copy()
    symbol_series = events.get("symbol")
    if symbol_series is None:
        symbol_series = pd.Series("", index=events.index, dtype=object)
    events["symbol"] = symbol_series.fillna("").astype(str).str.upper()
    time_series = events.get("time")
    if time_series is None:
        time_series = pd.Series("", index=events.index, dtype=object)
    events["time_ts"] = pd.to_datetime(time_series, utc=True, errors="coerce")
    direction_series = events.get("direction")
    if direction_series is None:
        direction_series = pd.Series("", index=events.index, dtype=object)
    events["direction"] = direction_series.map(_canon_side)
    ticket_series = events.get("ticket")
    if ticket_series is None:
        ticket_series = pd.Series("", index=events.index, dtype=object)
    events["ticket_key"] = ticket_series.fillna("").astype(str)
    for col in ("event_type", "reason", "key"):
        series = events.get(col)
        if series is None:
            series = pd.Series("", index=events.index, dtype=object)
        events[col] = series.fillna("").astype(str)
    cooldown_series = events.get("cooldown_remaining")
    if cooldown_series is None:
        cooldown_series = pd.Series("", index=events.index, dtype=object)
    events["cooldown_remaining_num"] = _to_num(cooldown_series)
    detail_series = events.get("detail")
    if detail_series is None:
        detail_series = pd.Series("", index=events.index, dtype=object)
    events["detail_json"] = detail_series.apply(_safe_json_object)
    events["detail_signal_key"] = events["detail_json"].map(lambda raw: str(raw.get("signal_key") or "").strip())
    events["is_block_event"] = events["event_type"].str.endswith("BLOCK")
    return events


def _load_candle_audit(run_dir: Path) -> pd.DataFrame:
    audit = _safe_read_csv(run_dir / "blueprint_candle_audit.csv")
    if audit.empty:
        return audit
    audit = audit.copy()
    audit["symbol"] = audit.get("symbol", pd.Series(dtype=object)).fillna("").astype(str).str.upper()
    audit["time_ts"] = pd.to_datetime(audit.get("time"), utc=True, errors="coerce")
    audit["final_direction"] = audit.get("final_direction", pd.Series(dtype=object)).map(_canon_side)
    audit["emitted_signal_setup_type"] = (
        audit.get("emitted_signal_setup_type", pd.Series(dtype=object)).fillna("GENERIC").astype(str).str.upper()
    )
    for col in (
        "emitted_signal_id",
        "emitted_signal_rearm_key",
        "emitted_signal_setup_family_key",
        "emitted_signal_blueprint_killzone",
        "emitted_signal_blueprint_bias",
    ):
        series = audit.get(col)
        if series is None:
            series = pd.Series("", index=audit.index, dtype=object)
        audit[col] = (
            series.fillna("")
            .astype(str)
            .replace({"nan": "", "NaN": "", "None": ""})
        )
    for col in ("emitted_signal_entry", "emitted_signal_sl", "emitted_signal_rr"):
        audit[f"{col}_num"] = _to_num(audit.get(col, pd.Series(dtype=object)))
    return audit


def _load_raw_timeframe(run_dir: Path, symbol: str, timeframe: str) -> pd.DataFrame:
    raw = _safe_read_csv(run_dir / "raw_data" / f"{symbol}_{timeframe}.csv")
    if raw.empty:
        return raw
    raw = raw.copy()
    raw["time_ts"] = pd.to_datetime(raw.get("time"), utc=True, errors="coerce")
    for col in ("open", "high", "low", "close"):
        raw[f"{col}_num"] = _to_num(raw.get(col, pd.Series(dtype=object)))
    prev_close = raw["close_num"].shift(1).fillna(raw["close_num"])
    raw["tr_num"] = pd.concat(
        [
            (raw["high_num"] - raw["low_num"]).abs(),
            (raw["high_num"] - prev_close).abs(),
            (raw["low_num"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    raw["atr14_num"] = raw["tr_num"].rolling(window=14, min_periods=1).mean()
    return raw


def _fmt_ts(value: object) -> str:
    ts = pd.to_datetime(value, utc=True, errors="coerce")
    if pd.isna(ts):
        return "-"
    return ts.isoformat()


def _fmt_num(value: object, digits: int = 3) -> str:
    try:
        num = float(value)
    except Exception:
        return "-"
    if pd.isna(num):
        return "-"
    return f"{num:.{digits}f}"


def _family_bucket(entry: object, atr_value: object, bucket_mult: float = 0.25) -> tuple[Optional[int], Optional[float]]:
    try:
        entry_num = float(entry)
    except Exception:
        return None, None
    try:
        atr_num = abs(float(atr_value))
    except Exception:
        atr_num = 0.0
    mult = abs(float(bucket_mult))
    if mult <= 0:
        mult = 0.25
    bucket_size = atr_num * mult
    if not math.isfinite(bucket_size) or bucket_size <= 0:
        bucket_size = max(abs(entry_num) * 1e-4, 1e-6)
    bucket = int(math.floor(entry_num / bucket_size))
    return bucket, float(bucket_size)


def _count_open_positions(trades: pd.DataFrame, when: pd.Timestamp) -> int:
    if trades.empty or pd.isna(when):
        return 0
    subset = trades[
        (trades["entry_time_ts"] <= when)
        & (trades["exit_time_ts"] > when)
    ]
    return int(len(subset))


def _match_block_event(
    management_events: pd.DataFrame,
    *,
    symbol: str,
    signal_time: pd.Timestamp,
    direction: str,
    effective_dedup_key: str,
    fallback_dedup_key: str,
) -> Dict[str, Any]:
    if management_events.empty or pd.isna(signal_time):
        return {}
    candidates = management_events[
        (management_events["is_block_event"])
        & (management_events["symbol"] == str(symbol).upper())
        & (management_events["direction"] == str(direction).upper())
        & (management_events["time_ts"] == signal_time)
    ].copy()
    if candidates.empty:
        return {}

    exact_key = candidates[candidates["key"] == str(effective_dedup_key or "")]
    if not exact_key.empty:
        match = exact_key.iloc[0]
        return {
            "event_time": _fmt_ts(match.get("time_ts")),
            "event_type": str(match.get("event_type") or ""),
            "reason": str(match.get("reason") or ""),
            "link_basis": "EVENT_KEY_EXACT",
            "cooldown_remaining": match.get("cooldown_remaining_num"),
        }

    detail_signal_key = candidates[candidates["detail_signal_key"] == str(fallback_dedup_key or "")]
    if not detail_signal_key.empty:
        match = detail_signal_key.iloc[0]
        return {
            "event_time": _fmt_ts(match.get("time_ts")),
            "event_type": str(match.get("event_type") or ""),
            "reason": str(match.get("reason") or ""),
            "link_basis": "DETAIL_SIGNAL_KEY_EXACT",
            "cooldown_remaining": match.get("cooldown_remaining_num"),
        }
    return {}


def _fmt_cooldown(value: object) -> str:
    try:
        num = float(value)
    except Exception:
        return ""
    if pd.isna(num):
        return ""
    if float(num).is_integer():
        return str(int(num))
    return _fmt_num(num, 3)


def _format_block_link(block_event: Dict[str, Any]) -> str:
    if not block_event:
        return "-"
    parts = [str(block_event.get("event_type") or "-"), str(block_event.get("reason") or "-")]
    cooldown = _fmt_cooldown(block_event.get("cooldown_remaining"))
    if cooldown:
        parts.append(f"cooldown={cooldown}")
    return " / ".join(parts)


def _safe_abs_ratio(value: object, denom: object) -> float:
    try:
        numerator = abs(float(value))
        denominator = abs(float(denom))
    except Exception:
        return float("nan")
    if not math.isfinite(numerator) or not math.isfinite(denominator) or denominator <= 0:
        return float("nan")
    return numerator / denominator


def _bool_from_count(value: object) -> bool:
    try:
        num = float(value)
    except Exception:
        return False
    return math.isfinite(num) and num > 0


def build_report(
    run_dir: Path,
    *,
    symbol: str,
    timeframe: str,
    start: str,
    end: str,
    direction: str = "BUY",
) -> str:
    candle_audit = _load_candle_audit(run_dir)
    trades = _load_trades(run_dir)
    management_events = _load_management_events(run_dir)
    raw = _load_raw_timeframe(run_dir, symbol=str(symbol).upper(), timeframe=str(timeframe).upper())
    runtime_stats = _load_runtime_stats(run_dir)

    start_ts = pd.to_datetime(start, utc=True, errors="coerce")
    end_ts = pd.to_datetime(end, utc=True, errors="coerce")
    if pd.isna(start_ts) or pd.isna(end_ts):
        raise ValueError("Start/end window could not be parsed.")
    if candle_audit.empty:
        return "# Blueprint Rearm Audit\n\n- Blueprint candle audit was not found.\n"

    direction_key = _canon_side(direction)
    subset = candle_audit[
        (candle_audit["symbol"] == str(symbol).upper())
        & (candle_audit["time_ts"] >= start_ts)
        & (candle_audit["time_ts"] <= end_ts)
        & (candle_audit.get("final_reason", pd.Series(dtype=object)).fillna("").astype(str) == "SIGNAL_ACCEPTED")
    ].copy()
    if direction_key not in {"", "NONE"}:
        subset = subset[subset["final_direction"] == direction_key]
    subset = subset.sort_values("time_ts").reset_index(drop=True)
    if subset.empty:
        return "# Blueprint Rearm Audit\n\n- No matching accepted blueprint signals were found in the requested window.\n"

    raw_indexed = raw.set_index("time_ts", drop=False) if not raw.empty else pd.DataFrame()
    trades_symbol = trades[trades["symbol"] == str(symbol).upper()].copy() if not trades.empty else pd.DataFrame()
    max_open_trades = int(runtime_stats.get("max_open_trades", 0) or 0)

    rows: list[Dict[str, Any]] = []
    executed_total = 0
    inferred_max_open_total = 0
    effective_dedup_keys: list[str] = []
    fallback_dedup_keys: list[str] = []
    family_keys: list[str] = []
    explicit_rearm_total = 0
    explicit_family_total = 0
    linked_block_total = 0
    linked_block_reasons: Counter[str] = Counter()
    executed_rows: list[Dict[str, Any]] = []

    for _, row in subset.iterrows():
        signal_time = row.get("time_ts")
        side = _canon_side(row.get("final_direction"))
        setup_type = str(row.get("emitted_signal_setup_type") or "GENERIC").upper()
        signal_id = str(row.get("emitted_signal_id") or "").strip()
        explicit_rearm_key = str(row.get("emitted_signal_rearm_key") or "").strip()
        explicit_setup_family_key = str(row.get("emitted_signal_setup_family_key") or "").strip()
        entry = row.get("emitted_signal_entry_num")
        raw_bar = raw_indexed.loc[signal_time] if not raw.empty and signal_time in raw_indexed.index else None
        atr14 = raw_bar.get("atr14_num") if isinstance(raw_bar, pd.Series) else None
        family_bucket, family_bucket_size = _family_bucket(entry, atr14, bucket_mult=0.25)
        fallback_family_key = (
            f"{str(symbol).upper()}|{side}|{setup_type}|{family_bucket}"
            if family_bucket is not None
            else ""
        )
        family_key = explicit_setup_family_key or fallback_family_key
        # Current blueprint runtime sets setup_level == entry_price, so the fallback setup-level bucket is always zero.
        fallback_dedup_key = f"{str(symbol).upper()}|{side}|{str(timeframe).upper()}|{setup_type}|0"
        if explicit_rearm_key:
            effective_dedup_key = f"REARM|{explicit_rearm_key}"
            explicit_rearm_total += 1
        elif signal_id:
            effective_dedup_key = f"SIGID|{str(symbol).upper()}|{side}|{str(timeframe).upper()}|{setup_type}|{signal_id}"
        else:
            effective_dedup_key = fallback_dedup_key
        if explicit_setup_family_key:
            explicit_family_total += 1

        matched = pd.DataFrame()
        if not trades_symbol.empty:
            matched = trades_symbol[
                (trades_symbol["side"] == side)
                & (trades_symbol["signal_time_ts"] == signal_time)
            ].copy()
            matched = matched.sort_values(["entry_time_ts", "ticket_key"])
        executed = bool(not matched.empty)
        executed_total += int(executed)
        trade_ticket = str(matched.iloc[0]["ticket_key"]) if executed else ""
        open_positions_at_signal = _count_open_positions(trades, signal_time)
        downstream_block = {}
        inferred_skip_reason = ""
        if not executed:
            downstream_block = _match_block_event(
                management_events,
                symbol=str(symbol).upper(),
                signal_time=signal_time,
                direction=side,
                effective_dedup_key=effective_dedup_key,
                fallback_dedup_key=fallback_dedup_key,
            )
            if downstream_block:
                linked_block_total += 1
                linked_block_reasons[f"{downstream_block.get('event_type') or '-'} / {downstream_block.get('reason') or '-'}"] += 1
                inferred_skip_reason = "DIRECT_EVENT_LINKED"
            elif max_open_trades > 0 and open_positions_at_signal >= max_open_trades:
                inferred_skip_reason = "LIKELY_MAX_OPEN_CAP"
                inferred_max_open_total += 1
            else:
                inferred_skip_reason = "UNRESOLVED_NO_TRADE_LINK"
        else:
            trade = matched.iloc[0]
            ticket_events = (
                management_events[management_events["ticket_key"] == trade_ticket].copy()
                if not management_events.empty and trade_ticket
                else pd.DataFrame()
            )
            initial_risk_price = abs(float(trade.get("entry_price_num")) - float(trade.get("initial_sl_num")))
            protect_updates = (
                int((ticket_events["event_type"] == "TIME_MGMT_PROTECT_UPDATE").sum()) if not ticket_events.empty else 0
            )
            tm_close_events = (
                int(ticket_events["event_type"].str.startswith("TIME_MGMT_CLOSE").sum()) if not ticket_events.empty else 0
            )
            executed_rows.append(
                {
                    "signal_time": _fmt_ts(signal_time),
                    "ticket": trade_ticket,
                    "effective_dedup_key": effective_dedup_key,
                    "entry_time": _fmt_ts(trade.get("entry_time_ts")),
                    "exit_time": _fmt_ts(trade.get("exit_time_ts")),
                    "setup_rr": row.get("emitted_signal_rr_num"),
                    "realized_rr": trade.get("rr_realized_num"),
                    "initial_risk_price": initial_risk_price,
                    "mfe_r": _safe_abs_ratio(trade.get("mfe_price_num"), initial_risk_price),
                    "mae_r": _safe_abs_ratio(trade.get("mae_price_num"), initial_risk_price),
                    "net_pnl": trade.get("net_pnl_num"),
                    "duration_bars": trade.get("duration_bars_num"),
                    "exit_reason": str(trade.get("exit_reason") or ""),
                    "protect_updates": protect_updates,
                    "tm_close_events": tm_close_events,
                    "sl_moved": _bool_from_count(trade.get("trail_updates_count_num"))
                    or _bool_from_count(trade.get("be_updates_count_num"))
                    or _bool_from_count(trade.get("sltp_modifications_num"))
                    or bool(str(trade.get("last_sl_update_reason") or "").strip()),
                }
            )

        effective_dedup_keys.append(effective_dedup_key)
        fallback_dedup_keys.append(fallback_dedup_key)
        family_keys.append(family_key)
        rows.append(
            {
                "time": _fmt_ts(signal_time),
                "entry": entry,
                "sl": row.get("emitted_signal_sl_num"),
                "atr14": atr14,
                "signal_id": signal_id,
                "explicit_rearm_key": explicit_rearm_key,
                "fallback_dedup_key": fallback_dedup_key,
                "effective_dedup_key": effective_dedup_key,
                "explicit_setup_family_key": explicit_setup_family_key,
                "family_key": family_key,
                "family_bucket_size": family_bucket_size,
                "executed": executed,
                "trade_ticket": trade_ticket,
                "open_positions_at_signal": open_positions_at_signal,
                "downstream_block": downstream_block,
                "inferred_skip_reason": inferred_skip_reason,
            }
        )

    accepted_total = len(rows)
    unexecuted_total = accepted_total - executed_total
    unique_effective_dedup = len(set(x for x in effective_dedup_keys if x))
    unique_fallback_dedup = len(set(x for x in fallback_dedup_keys if x))
    unique_family_keys = len(set(x for x in family_keys if x))
    fallback_repeat_while_effective_unique = max(0, accepted_total - unique_fallback_dedup)
    unresolved_after_link = sum(1 for row in rows if not row["executed"] and not row["downstream_block"] and row["inferred_skip_reason"] == "UNRESOLVED_NO_TRADE_LINK")
    executed_stop_loss_total = sum(1 for row in executed_rows if row["exit_reason"] == "stop_loss")
    executed_with_protect_update = sum(1 for row in executed_rows if int(row["protect_updates"]) > 0)
    executed_with_sl_move = sum(1 for row in executed_rows if bool(row["sl_moved"]))
    unique_executed_keys = len(set(row["effective_dedup_key"] for row in executed_rows if row["effective_dedup_key"]))
    unique_exit_times = len(set(row["exit_time"] for row in executed_rows if row["exit_time"] != "-"))
    exit_time_counts = Counter(row["exit_time"] for row in executed_rows if row["exit_time"] != "-")
    dominant_exit_time = "-"
    dominant_exit_count = 0
    if exit_time_counts:
        dominant_exit_time, dominant_exit_count = exit_time_counts.most_common(1)[0]
    median_setup_rr = pd.Series([row["setup_rr"] for row in executed_rows], dtype=float).dropna().median()
    median_realized_rr = pd.Series([row["realized_rr"] for row in executed_rows], dtype=float).dropna().median()
    median_mfe_r = pd.Series([row["mfe_r"] for row in executed_rows], dtype=float).dropna().median()
    median_mae_r = pd.Series([row["mae_r"] for row in executed_rows], dtype=float).dropna().median()

    lines = ["# Blueprint Rearm Audit", "", "## Coverage", ""]
    lines.append(f"- Run directory: `{run_dir}`")
    lines.append(f"- Symbol/timeframe: `{str(symbol).upper()}` `{str(timeframe).upper()}`")
    lines.append(f"- Direction: `{direction_key}`")
    lines.append(f"- Window: `{_fmt_ts(start_ts)}` .. `{_fmt_ts(end_ts)}`")
    lines.append(f"- Accepted blueprint signals: `{accepted_total}`")
    lines.append(f"- Executed trades linked by signal time: `{executed_total}`")
    lines.append(f"- Accepted signals without a trade link: `{unexecuted_total}`")
    lines.append(f"- Configured max open trades: `{max_open_trades}`")
    lines.append("")

    lines.append("## Duplicate-Control Reconstruction")
    lines.append("")
    lines.append(f"- Unique effective dedup keys: `{unique_effective_dedup} / {accepted_total}`")
    lines.append(f"- Unique fallback dedup keys without `signal_id`: `{unique_fallback_dedup} / {accepted_total}`")
    lines.append(f"- Unique setup-family keys: `{unique_family_keys} / {accepted_total}`")
    lines.append(f"- Accepted rows carrying explicit rearm keys: `{explicit_rearm_total}`")
    lines.append(f"- Accepted rows carrying explicit setup-family keys: `{explicit_family_total}`")
    lines.append(
        f"- Accepted rows where the fallback key repeats but the effective key stays unique: `{fallback_repeat_while_effective_unique}`"
    )
    lines.append(
        f"- Accepted rows inferred to have hit the global max-open cap: `{inferred_max_open_total}`"
    )
    lines.append("")

    lines.append("## Downstream Block Linkage")
    lines.append("")
    lines.append(f"- Accepted-yet-unexecuted rows with direct block links: `{linked_block_total} / {unexecuted_total}`")
    lines.append(f"- Accepted-yet-unexecuted rows still unresolved after direct matching: `{unresolved_after_link}`")
    if linked_block_reasons:
        for reason_key, count in linked_block_reasons.most_common():
            lines.append(f"- {reason_key}: `{count}`")
    else:
        lines.append("- No direct downstream block links were proven from `management_events.csv` in this window.")
    lines.append("")

    lines.append("## Executed Trade Outcomes")
    lines.append("")
    lines.append(f"- Distinct executed effective dedup keys: `{unique_executed_keys} / {executed_total}`")
    lines.append(f"- Executed trades exiting via stop-loss: `{executed_stop_loss_total} / {executed_total}`")
    lines.append(f"- Executed trades with any protect update event: `{executed_with_protect_update} / {executed_total}`")
    lines.append(f"- Executed trades with any stop-loss movement: `{executed_with_sl_move} / {executed_total}`")
    lines.append(f"- Distinct executed exit timestamps: `{unique_exit_times} / {executed_total}`")
    if dominant_exit_count > 0:
        lines.append(f"- Dominant executed exit timestamp: `{dominant_exit_time}` (`{dominant_exit_count}` trades)")
    lines.append(f"- Median setup RR on executed rows: `{_fmt_num(median_setup_rr, 3)}`")
    lines.append(f"- Median realized RR on executed rows: `{_fmt_num(median_realized_rr, 3)}`")
    lines.append(f"- Median favorable excursion before exit: `{_fmt_num(median_mfe_r, 3)}`R")
    lines.append(f"- Median adverse excursion before exit: `{_fmt_num(median_mae_r, 3)}`R")
    lines.append("")
    if executed_rows:
        lines.append("| Signal time | Ticket | Effective key | Entry | Exit | Setup RR | Realized RR | MFE (R) | MAE (R) | Net PnL | Exit reason | Protect updates | TM closes | SL moved |")
        lines.append("|---|---|---|---|---|---:|---:|---:|---:|---:|---|---:|---:|---|")
        for row in executed_rows:
            lines.append(
                "| {signal_time} | {ticket} | {effective_key} | {entry_time} | {exit_time} | {setup_rr} | {realized_rr} | {mfe_r} | {mae_r} | {net_pnl} | {exit_reason} | {protect_updates} | {tm_close_events} | {sl_moved} |".format(
                    signal_time=row["signal_time"],
                    ticket=row["ticket"] or "-",
                    effective_key=row["effective_dedup_key"] or "-",
                    entry_time=row["entry_time"],
                    exit_time=row["exit_time"],
                    setup_rr=_fmt_num(row["setup_rr"], 3),
                    realized_rr=_fmt_num(row["realized_rr"], 3),
                    mfe_r=_fmt_num(row["mfe_r"], 3),
                    mae_r=_fmt_num(row["mae_r"], 3),
                    net_pnl=_fmt_num(row["net_pnl"], 2),
                    exit_reason=row["exit_reason"] or "-",
                    protect_updates=int(row["protect_updates"]),
                    tm_close_events=int(row["tm_close_events"]),
                    sl_moved="yes" if row["sl_moved"] else "no",
                )
            )
    else:
        lines.append("- No executed trades were linked to accepted rows in this window.")
    lines.append("")

    lines.append("## Interpretation")
    lines.append("")
    lines.append(
        "- The cooldown key prefers explicit `rearm_key` when the candle audit carries it; otherwise it falls back to `signal_id`, and only then to the coarse bucket key."
    )
    lines.append(
        "- The setup-family gate prefers explicit `setup_family_key` when present; otherwise the report reconstructs the old ATR bucket family from emitted entry and local ATR."
    )
    lines.append(
        "- Downstream linkage stays conservative: the report only upgrades an unexecuted row when a same-time management event matches the explicit dedup key or the serialized fallback signal key exactly."
    )
    if inferred_max_open_total > 0:
        lines.append(
            "- Once the book reached the configured open-position ceiling, the remaining accepted signals no longer became trades; the global max-open cap became the only visible brake."
        )
    else:
        lines.append(
            "- This window did not show a clear max-open saturation pattern on the accepted-but-unexecuted rows."
        )
    lines.append(
        "- The executed-trade section stays read-only: it exposes exit clustering, excursion, and management engagement per accepted key before any threshold or trade-management change."
    )
    lines.append("")

    lines.append("## Window Rows")
    lines.append("")
    lines.append("| Time | Entry | SL | ATR14 | Signal ID | Effective key | Fallback key | Family key | Open positions at signal | Executed | Trade ticket | Downstream block | Link basis | Inference |")
    lines.append("|---|---:|---:|---:|---|---|---|---|---:|---|---|---|---|---|")
    for row in rows:
        lines.append(
            "| {time} | {entry} | {sl} | {atr14} | {signal_id} | {effective} | {fallback} | {family} | {open_count} | {executed} | {ticket} | {block} | {basis} | {inference} |".format(
                time=row["time"],
                entry=_fmt_num(row["entry"]),
                sl=_fmt_num(row["sl"]),
                atr14=_fmt_num(row["atr14"], 6),
                signal_id=row["signal_id"] or "-",
                effective=row["effective_dedup_key"] or "-",
                fallback=row["fallback_dedup_key"] or "-",
                family=row["family_key"] or "-",
                open_count=int(row["open_positions_at_signal"]),
                executed="yes" if row["executed"] else "no",
                ticket=row["trade_ticket"] or "-",
                block=_format_block_link(row["downstream_block"]),
                basis=str(row["downstream_block"].get("link_basis") or "-"),
                inference=row["inferred_skip_reason"] or "-",
            )
        )
    lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit repeated blueprint signal re-arming on a focused burst window.")
    parser.add_argument("--run-dir", required=True, help="Backtest output directory")
    parser.add_argument("--symbol", required=True, help="Symbol, for example USDJPY")
    parser.add_argument("--timeframe", default="M15", help="Raw timeframe used for ATR reconstruction")
    parser.add_argument("--start", required=True, help="Window start in ISO-8601 UTC")
    parser.add_argument("--end", required=True, help="Window end in ISO-8601 UTC")
    parser.add_argument("--direction", default="BUY", help="Optional side filter, default BUY")
    parser.add_argument("--output", default="", help="Optional markdown output path")
    args = parser.parse_args()

    report = build_report(
        Path(args.run_dir),
        symbol=args.symbol,
        timeframe=args.timeframe,
        start=args.start,
        end=args.end,
        direction=args.direction,
    )
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report, encoding="utf-8")
        print(f"Audit MD: {out_path}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
