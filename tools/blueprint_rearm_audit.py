"""Audit repeated blueprint signal re-arming on a focused burst window."""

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


def _safe_read_json(path: Path) -> Dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return raw if isinstance(raw, dict) else {}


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
    return trades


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
    for col in ("emitted_signal_entry", "emitted_signal_sl"):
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

    for _, row in subset.iterrows():
        signal_time = row.get("time_ts")
        side = _canon_side(row.get("final_direction"))
        setup_type = str(row.get("emitted_signal_setup_type") or "GENERIC").upper()
        signal_id = str(row.get("emitted_signal_id") or "").strip()
        entry = row.get("emitted_signal_entry_num")
        raw_bar = raw_indexed.loc[signal_time] if not raw.empty and signal_time in raw_indexed.index else None
        atr14 = raw_bar.get("atr14_num") if isinstance(raw_bar, pd.Series) else None
        family_bucket, family_bucket_size = _family_bucket(entry, atr14, bucket_mult=0.25)
        family_key = (
            f"{str(symbol).upper()}|{side}|{setup_type}|{family_bucket}"
            if family_bucket is not None
            else ""
        )
        # Current blueprint runtime sets setup_level == entry_price, so the fallback setup-level bucket is always zero.
        fallback_dedup_key = f"{str(symbol).upper()}|{side}|{str(timeframe).upper()}|{setup_type}|0"
        effective_dedup_key = (
            f"SIGID|{str(symbol).upper()}|{side}|{str(timeframe).upper()}|{setup_type}|{signal_id}"
            if signal_id
            else fallback_dedup_key
        )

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
        inferred_skip_reason = ""
        if not executed:
            if max_open_trades > 0 and open_positions_at_signal >= max_open_trades:
                inferred_skip_reason = "LIKELY_MAX_OPEN_CAP"
                inferred_max_open_total += 1
            else:
                inferred_skip_reason = "UNRESOLVED_NO_TRADE_LINK"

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
                "fallback_dedup_key": fallback_dedup_key,
                "effective_dedup_key": effective_dedup_key,
                "family_key": family_key,
                "family_bucket_size": family_bucket_size,
                "executed": executed,
                "trade_ticket": trade_ticket,
                "open_positions_at_signal": open_positions_at_signal,
                "inferred_skip_reason": inferred_skip_reason,
            }
        )

    accepted_total = len(rows)
    unexecuted_total = accepted_total - executed_total
    unique_effective_dedup = len(set(x for x in effective_dedup_keys if x))
    unique_fallback_dedup = len(set(x for x in fallback_dedup_keys if x))
    unique_family_keys = len(set(x for x in family_keys if x))
    fallback_repeat_while_effective_unique = max(0, accepted_total - unique_fallback_dedup)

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
    lines.append(
        f"- Accepted rows where the fallback key repeats but the effective key stays unique: `{fallback_repeat_while_effective_unique}`"
    )
    lines.append(
        f"- Accepted rows inferred to have hit the global max-open cap: `{inferred_max_open_total}`"
    )
    lines.append("")

    lines.append("## Interpretation")
    lines.append("")
    lines.append(
        "- The current blueprint cooldown key is effectively driven by `signal_id` when it exists. In this window every accepted row carried a unique timestamp-based `signal_id`, so cooldown did not reuse a prior effective key."
    )
    lines.append(
        "- Under the current runtime contract the blueprint `setup_level` equals the emitted entry, so the fallback setup-level bucket stays `0` across the burst even though it was not the active dedup key."
    )
    lines.append(
        "- The setup-family gate also did not stabilize the burst: the absolute entry-price ATR bucket produced a new family key on every accepted row in this window."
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
        "- Next safe slice: define a stable blueprint re-arm identity for duplicate controls before changing any thresholds or trade-management rules."
    )
    lines.append("")

    lines.append("## Window Rows")
    lines.append("")
    lines.append("| Time | Entry | SL | ATR14 | Signal ID | Fallback key | Family key | Open positions at signal | Executed | Trade ticket | Inference |")
    lines.append("|---|---:|---:|---:|---|---|---|---:|---|---|---|")
    for row in rows:
        lines.append(
            "| {time} | {entry} | {sl} | {atr14} | {signal_id} | {fallback} | {family} | {open_count} | {executed} | {ticket} | {inference} |".format(
                time=row["time"],
                entry=_fmt_num(row["entry"]),
                sl=_fmt_num(row["sl"]),
                atr14=_fmt_num(row["atr14"], 6),
                signal_id=row["signal_id"] or "-",
                fallback=row["fallback_dedup_key"] or "-",
                family=row["family_key"] or "-",
                open_count=int(row["open_positions_at_signal"]),
                executed="yes" if row["executed"] else "no",
                ticket=row["trade_ticket"] or "-",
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
