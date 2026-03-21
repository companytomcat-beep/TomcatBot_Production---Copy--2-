"""Render a focused markdown audit for signal-to-fill geometry drift."""

from __future__ import annotations

import argparse
import json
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


def _canon_side(raw: object) -> str:
    text = str(raw or "").strip().upper()
    if text.startswith("B"):
        return "BUY"
    if text.startswith("S"):
        return "SELL"
    return "NONE"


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


def _to_num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def _parse_json_cell(raw: object) -> Dict[str, Any]:
    text = str(raw or "").strip()
    if not text:
        return {}
    try:
        value = json.loads(text)
    except Exception:
        return {}
    return value if isinstance(value, dict) else {}


def _dict_cell(value: object) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _load_trades(run_dir: Path) -> pd.DataFrame:
    trades = _safe_read_csv(run_dir / "backtest_trades.csv")
    if trades.empty:
        return trades
    trades = trades.copy()
    trades["ticket_key"] = trades.get("ticket", pd.Series(dtype=object)).map(_canon_ticket)
    trades["symbol"] = trades.get("symbol", pd.Series(dtype=object)).fillna("").astype(str).str.upper()
    trades["side"] = trades.get("side", pd.Series(dtype=object)).map(_canon_side)
    trades["signal_time_ts"] = pd.to_datetime(trades.get("signal_time"), utc=True, errors="coerce")
    trades["entry_time_ts"] = pd.to_datetime(trades.get("entry_time"), utc=True, errors="coerce")
    trades["entry_price_num"] = _to_num(trades.get("entry_price", pd.Series(dtype=object)))
    trades["initial_sl_num"] = _to_num(trades.get("initial_sl", pd.Series(dtype=object)))
    trades["initial_tp_num"] = _to_num(trades.get("initial_tp", pd.Series(dtype=object)))
    trades["rr_realized_num"] = _to_num(trades.get("rr_realized", pd.Series(dtype=object)))
    return trades


def _load_execution_audit(run_dir: Path) -> pd.DataFrame:
    audit = _safe_read_csv(run_dir / "trade_execution_audit.csv")
    if audit.empty:
        return audit
    audit = audit.copy()
    audit["symbol"] = audit.get("symbol", pd.Series(dtype=object)).fillna("").astype(str).str.upper()
    audit["direction"] = audit.get("direction", pd.Series(dtype=object)).map(_canon_side)
    audit["entry_time_ts"] = pd.to_datetime(audit.get("timestamp"), utc=True, errors="coerce")
    for col in (
        "signal_entry",
        "fill_price_open",
        "sl",
        "tp",
        "sl_distance_price",
        "tp_distance_price",
        "rr_ratio",
        "point_value",
    ):
        audit[f"{col}_num"] = _to_num(audit.get(col, pd.Series(dtype=object)))
    audit["post_fill_reanchor_applied_bool"] = (
        audit.get("post_fill_reanchor_applied", pd.Series(dtype=object))
        .fillna(False)
        .astype(str)
        .str.strip()
        .str.lower()
        .eq("true")
    )
    return audit


def _load_candle_audit(run_dir: Path) -> pd.DataFrame:
    audit = _safe_read_csv(run_dir / "blueprint_candle_audit.csv")
    if audit.empty:
        return audit
    audit = audit.copy()
    audit["symbol"] = audit.get("symbol", pd.Series(dtype=object)).fillna("").astype(str).str.upper()
    audit["time_ts"] = pd.to_datetime(audit.get("time"), utc=True, errors="coerce")
    for col in (
        "emitted_signal_entry",
        "emitted_signal_sl",
        "emitted_signal_tp1",
        "emitted_signal_rr",
        "orchestrator_entry",
        "orchestrator_sl",
        "orchestrator_tp1",
        "avandra_score",
        "ghost_sl",
    ):
        audit[f"{col}_num"] = _to_num(audit.get(col, pd.Series(dtype=object)))
    audit["emitted_signal_json_dict"] = audit.get("emitted_signal_json", pd.Series(dtype=object)).map(_parse_json_cell)
    audit["avandra_json_dict"] = audit.get("avandra_json", pd.Series(dtype=object)).map(_parse_json_cell)
    audit["ghost_sl_json_dict"] = audit.get("ghost_sl_json", pd.Series(dtype=object)).map(_parse_json_cell)
    audit["itee_json_dict"] = audit.get("itee_json", pd.Series(dtype=object)).map(_parse_json_cell)
    return audit


def _load_raw_timeframe(run_dir: Path, symbol: str, timeframe: str) -> pd.DataFrame:
    raw = _safe_read_csv(run_dir / "raw_data" / f"{symbol}_{timeframe}.csv")
    if raw.empty:
        return raw
    raw = raw.copy()
    raw["time_ts"] = pd.to_datetime(raw.get("time"), utc=True, errors="coerce")
    for col in ("open", "high", "low", "close"):
        raw[f"{col}_num"] = _to_num(raw.get(col, pd.Series(dtype=object)))
    return raw


def _pick_trade(
    trades: pd.DataFrame,
    *,
    symbol: str,
    ticket: str = "",
    signal_time: Optional[pd.Timestamp] = None,
    entry_time: Optional[pd.Timestamp] = None,
) -> Optional[pd.Series]:
    if trades.empty:
        return None
    subset = trades[trades["symbol"] == str(symbol).upper()].copy()
    if ticket:
        subset = subset[subset["ticket_key"] == str(ticket)]
    if signal_time is not None and pd.notna(signal_time):
        subset = subset[subset["signal_time_ts"] == signal_time]
    if entry_time is not None and pd.notna(entry_time):
        subset = subset[subset["entry_time_ts"] == entry_time]
    if subset.empty:
        return None
    subset = subset.sort_values(["signal_time_ts", "entry_time_ts", "ticket_key"])
    return subset.iloc[0]


def _pick_execution_row(executions: pd.DataFrame, trade: pd.Series) -> Optional[pd.Series]:
    if executions.empty:
        return None
    subset = executions[
        (executions["symbol"] == str(trade.get("symbol", "")).upper())
        & (executions["direction"] == str(trade.get("side", "")).upper())
        & (executions["entry_time_ts"] == trade.get("entry_time_ts"))
    ].copy()
    if subset.empty:
        return None
    entry_price = trade.get("entry_price_num")
    if pd.notna(entry_price):
        subset["_fill_diff"] = (subset["fill_price_open_num"] - float(entry_price)).abs()
        subset = subset.sort_values(["_fill_diff", "signal_entry_num"])
    return subset.iloc[0]


def _pick_signal_row(candle_audit: pd.DataFrame, trade: pd.Series) -> Optional[pd.Series]:
    if candle_audit.empty:
        return None
    subset = candle_audit[
        (candle_audit["symbol"] == str(trade.get("symbol", "")).upper())
        & (candle_audit["time_ts"] == trade.get("signal_time_ts"))
    ].copy()
    if subset.empty:
        return None
    return subset.iloc[0]


def _pick_raw_bar(raw: pd.DataFrame, when: object) -> Optional[pd.Series]:
    if raw.empty:
        return None
    ts = pd.to_datetime(when, utc=True, errors="coerce")
    if pd.isna(ts):
        return None
    subset = raw[raw["time_ts"] == ts]
    if subset.empty:
        return None
    return subset.iloc[0]


def _coalesce_float(*values: object) -> Optional[float]:
    for value in values:
        try:
            num = float(value)
        except Exception:
            continue
        if pd.notna(num):
            return float(num)
    return None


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


def _distance_to_bar_range(price: Optional[float], bar: Optional[pd.Series]) -> Optional[float]:
    if price is None or bar is None:
        return None
    low = _coalesce_float(bar.get("low_num"))
    high = _coalesce_float(bar.get("high_num"))
    if low is None or high is None:
        return None
    if low <= price <= high:
        return 0.0
    if price < low:
        return float(low - price)
    return float(price - high)


def _risk_distance(side: str, entry: Optional[float], sl: Optional[float]) -> Optional[float]:
    if entry is None or sl is None:
        return None
    direction = _canon_side(side)
    if direction == "BUY" and entry > sl:
        return float(entry - sl)
    if direction == "SELL" and sl > entry:
        return float(sl - entry)
    return abs(float(entry) - float(sl))


def _reward_distance(side: str, entry: Optional[float], tp: Optional[float]) -> Optional[float]:
    if entry is None or tp is None:
        return None
    direction = _canon_side(side)
    if direction == "BUY" and tp > entry:
        return float(tp - entry)
    if direction == "SELL" and entry > tp:
        return float(entry - tp)
    return abs(float(tp) - float(entry))


def _bool_word(value: object) -> str:
    return "yes" if bool(value) else "no"


def _distance_preserved(left: Optional[float], right: Optional[float], *, point: Optional[float]) -> bool:
    if left is None or right is None:
        return False
    tol = 1e-6
    if point is not None and point > 0:
        tol = max(tol, float(point))
    return abs(float(left) - float(right)) <= tol


def _fill_mismatch(signal_entry: Optional[float], fill_price: Optional[float]) -> bool:
    if signal_entry is None or fill_price is None:
        return False
    tol = max(1e-8, abs(float(signal_entry)) * 1e-7)
    return abs(float(fill_price) - float(signal_entry)) > tol


def _summary_frac(count: int, total: int) -> str:
    if total <= 0:
        return "0 / 0 (0.00%)"
    return f"{int(count)} / {int(total)} ({(float(count) / float(total)) * 100.0:.2f}%)"


def _max_abs(*values: object) -> float:
    nums = []
    for value in values:
        try:
            num = float(value)
        except Exception:
            continue
        if pd.notna(num):
            nums.append(abs(num))
    return max(nums) if nums else 0.0


def _signal_date_key(value: object) -> str:
    ts = pd.to_datetime(value, utc=True, errors="coerce")
    if pd.isna(ts):
        return "-"
    return ts.strftime("%Y-%m-%d")


def _headline(
    *,
    side: str,
    signal_entry: Optional[float],
    signal_bar_gap: Optional[float],
    exec_bar_gap: Optional[float],
    fill_price: Optional[float],
    reanchored: bool,
) -> str:
    direction = _canon_side(side)
    if direction in {"BUY", "SELL"} and signal_bar_gap is not None and exec_bar_gap is not None:
        if signal_bar_gap > 0 and exec_bar_gap > 0 and reanchored:
            return (
                f"The emitted {direction} entry sat outside both the signal bar and the next execution bar, "
                "yet the backtest executed at next-bar open and preserved the original risk distance by re-anchoring."
            )
    if signal_entry is not None and fill_price is not None and reanchored:
        return (
            "The execution layer did not keep the emitted entry price; it filled at next-bar open and "
            "re-anchored the original SL/TP distances around that fill."
        )
    return "The selected case did not show a clear signal-to-fill drift pattern."


def _analyze_trade_case(
    *,
    trade: pd.Series,
    executions: pd.DataFrame,
    candle_audit: pd.DataFrame,
    raw: pd.DataFrame,
) -> Dict[str, Any]:
    execution = _pick_execution_row(executions, trade)
    signal_row = _pick_signal_row(candle_audit, trade)
    signal_bar = _pick_raw_bar(raw, trade.get("signal_time_ts"))
    execution_bar = _pick_raw_bar(raw, trade.get("entry_time_ts"))

    emitted_json = _dict_cell(signal_row.get("emitted_signal_json_dict")) if signal_row is not None else {}
    avandra_json = _dict_cell(signal_row.get("avandra_json_dict")) if signal_row is not None else {}
    ghost_json = _dict_cell(signal_row.get("ghost_sl_json_dict")) if signal_row is not None else {}
    itee_json = _dict_cell(signal_row.get("itee_json_dict")) if signal_row is not None else {}

    signal_side = str(trade.get("side", "")).upper()
    signal_entry_val = _coalesce_float(
        signal_row.get("emitted_signal_entry_num") if signal_row is not None else None,
        emitted_json.get("entry"),
        signal_row.get("orchestrator_entry_num") if signal_row is not None else None,
        execution.get("signal_entry_num") if execution is not None else None,
    )
    signal_sl_val = _coalesce_float(
        signal_row.get("emitted_signal_sl_num") if signal_row is not None else None,
        emitted_json.get("sl"),
        signal_row.get("orchestrator_sl_num") if signal_row is not None else None,
    )
    signal_tp1_val = _coalesce_float(
        signal_row.get("emitted_signal_tp1_num") if signal_row is not None else None,
        emitted_json.get("tp1"),
        signal_row.get("orchestrator_tp1_num") if signal_row is not None else None,
    )
    signal_rr_val = _coalesce_float(
        signal_row.get("emitted_signal_rr_num") if signal_row is not None else None,
        emitted_json.get("rr"),
    )
    fill_price_val = _coalesce_float(
        execution.get("fill_price_open_num") if execution is not None else None,
        trade.get("entry_price_num"),
    )
    exec_sl_val = _coalesce_float(
        execution.get("sl_num") if execution is not None else None,
        trade.get("initial_sl_num"),
    )
    exec_tp_val = _coalesce_float(
        execution.get("tp_num") if execution is not None else None,
        trade.get("initial_tp_num"),
    )
    exec_rr_val = _coalesce_float(
        execution.get("rr_ratio_num") if execution is not None else None,
    )
    signal_risk = _risk_distance(signal_side, signal_entry_val, signal_sl_val)
    fill_risk = _risk_distance(signal_side, fill_price_val, exec_sl_val)
    signal_reward = _reward_distance(signal_side, signal_entry_val, signal_tp1_val)
    fill_reward = _reward_distance(signal_side, fill_price_val, exec_tp_val)
    point_value = _coalesce_float(execution.get("point_value_num") if execution is not None else None)
    signal_bar_gap = _distance_to_bar_range(signal_entry_val, signal_bar)
    execution_bar_gap = _distance_to_bar_range(signal_entry_val, execution_bar)
    fill_minus_signal = None
    if signal_entry_val is not None and fill_price_val is not None:
        fill_minus_signal = float(fill_price_val - signal_entry_val)
    reanchored = bool(execution.get("post_fill_reanchor_applied_bool")) if execution is not None else False
    outside_signal_bar = signal_bar_gap is not None and signal_bar_gap > 0
    outside_execution_bar = execution_bar_gap is not None and execution_bar_gap > 0
    risk_preserved = _distance_preserved(signal_risk, fill_risk, point=point_value)
    reward_preserved = _distance_preserved(signal_reward, fill_reward, point=point_value)

    return {
        "trade": trade,
        "execution": execution,
        "signal_row": signal_row,
        "signal_bar": signal_bar,
        "execution_bar": execution_bar,
        "emitted_json": emitted_json,
        "avandra_json": avandra_json,
        "ghost_json": ghost_json,
        "itee_json": itee_json,
        "signal_side": signal_side,
        "signal_entry_val": signal_entry_val,
        "signal_sl_val": signal_sl_val,
        "signal_tp1_val": signal_tp1_val,
        "signal_rr_val": signal_rr_val,
        "fill_price_val": fill_price_val,
        "exec_sl_val": exec_sl_val,
        "exec_tp_val": exec_tp_val,
        "exec_rr_val": exec_rr_val,
        "signal_risk": signal_risk,
        "fill_risk": fill_risk,
        "signal_reward": signal_reward,
        "fill_reward": fill_reward,
        "point_value": point_value,
        "signal_bar_gap": signal_bar_gap,
        "execution_bar_gap": execution_bar_gap,
        "fill_minus_signal": fill_minus_signal,
        "reanchored": reanchored,
        "outside_signal_bar": outside_signal_bar,
        "outside_execution_bar": outside_execution_bar,
        "outside_both_bars": outside_signal_bar and outside_execution_bar,
        "fill_mismatch": _fill_mismatch(signal_entry_val, fill_price_val),
        "risk_preserved": risk_preserved,
        "reward_preserved": reward_preserved,
    }


def build_report(
    run_dir: Path,
    *,
    symbol: str,
    timeframe: str = "M15",
    ticket: str = "",
    signal_time: str = "",
    entry_time: str = "",
) -> str:
    trades = _load_trades(run_dir)
    executions = _load_execution_audit(run_dir)
    candle_audit = _load_candle_audit(run_dir)
    raw = _load_raw_timeframe(run_dir, str(symbol).upper(), str(timeframe).upper())

    signal_time_ts = pd.to_datetime(signal_time, utc=True, errors="coerce") if signal_time else None
    entry_time_ts = pd.to_datetime(entry_time, utc=True, errors="coerce") if entry_time else None
    if signal_time and pd.isna(signal_time_ts):
        raise ValueError("Signal time could not be parsed.")
    if entry_time and pd.isna(entry_time_ts):
        raise ValueError("Entry time could not be parsed.")

    trade = _pick_trade(
        trades,
        symbol=str(symbol).upper(),
        ticket=_canon_ticket(ticket),
        signal_time=signal_time_ts if signal_time else None,
        entry_time=entry_time_ts if entry_time else None,
    )
    if trade is None:
        return "# Signal-Fill Bridge Audit\n\n- No matching trade was found.\n"

    case = _analyze_trade_case(
        trade=trade,
        executions=executions,
        candle_audit=candle_audit,
        raw=raw,
    )
    execution = case["execution"]
    signal_row = case["signal_row"]
    signal_bar = case["signal_bar"]
    execution_bar = case["execution_bar"]
    avandra_json = case["avandra_json"]
    ghost_json = case["ghost_json"]
    itee_json = case["itee_json"]
    signal_side = case["signal_side"]
    signal_entry_val = case["signal_entry_val"]
    signal_sl_val = case["signal_sl_val"]
    signal_tp1_val = case["signal_tp1_val"]
    signal_rr_val = case["signal_rr_val"]
    fill_price_val = case["fill_price_val"]
    exec_sl_val = case["exec_sl_val"]
    exec_tp_val = case["exec_tp_val"]
    exec_rr_val = case["exec_rr_val"]
    signal_risk = case["signal_risk"]
    fill_risk = case["fill_risk"]
    signal_reward = case["signal_reward"]
    fill_reward = case["fill_reward"]
    point_value = case["point_value"]
    signal_bar_gap = case["signal_bar_gap"]
    execution_bar_gap = case["execution_bar_gap"]
    fill_minus_signal = case["fill_minus_signal"]
    reanchored = case["reanchored"]

    lines = ["# Signal-Fill Bridge Audit", "", "## Headline", ""]
    lines.append(f"- Symbol/timeframe: `{str(symbol).upper()}` `{str(timeframe).upper()}`")
    lines.append(f"- Ticket: `{trade.get('ticket_key', '-')}`")
    lines.append(f"- Signal time: `{_fmt_ts(trade.get('signal_time_ts'))}`")
    lines.append(f"- Entry time: `{_fmt_ts(trade.get('entry_time_ts'))}`")
    lines.append(
        f"- Key finding: {_headline(side=signal_side, signal_entry=signal_entry_val, signal_bar_gap=signal_bar_gap, exec_bar_gap=execution_bar_gap, fill_price=fill_price_val, reanchored=reanchored)}"
    )
    lines.append("")

    lines.append("## Signal Source")
    lines.append("")
    lines.append(f"- Final decision: `{signal_row.get('final_reason', '-') if signal_row is not None else '-'}`")
    lines.append(f"- Side: `{signal_side}`")
    lines.append(f"- Emitted entry / SL / TP1: `{_fmt_num(signal_entry_val)}` / `{_fmt_num(signal_sl_val)}` / `{_fmt_num(signal_tp1_val)}`")
    lines.append(f"- Emitted RR: `{_fmt_num(signal_rr_val, 4)}`")
    lines.append(
        f"- Avandra: status `{signal_row.get('avandra_status', '-') if signal_row is not None else '-'}`, score `{_fmt_num(signal_row.get('avandra_score_num') if signal_row is not None else None, 0)}`, zone `{signal_row.get('avandra_h4_zone', '-') if signal_row is not None else '-'}`, killzone `{signal_row.get('avandra_killzone', '-') if signal_row is not None else '-'}`"
    )
    entry_zone = avandra_json.get("entry_zone", {})
    if isinstance(entry_zone, dict) and entry_zone:
        lines.append(
            f"- Avandra entry zone: `{_fmt_num(entry_zone.get('bottom'))}` .. `{_fmt_num(entry_zone.get('top'))}` on `{entry_zone.get('tf', '-')}` `{entry_zone.get('kind', '-')}`"
        )
    lines.append(
        f"- Ghost SL: `{_fmt_num(signal_row.get('ghost_sl_num') if signal_row is not None else None)}` with risk status `{signal_row.get('ghost_risk_status', '-') if signal_row is not None else '-'}`"
    )
    lines.append(
        f"- ITEE: bias `{signal_row.get('itee_combined_bias', '-') if signal_row is not None else '-'}`, entry_ready `{signal_row.get('itee_entry_ready', '-') if signal_row is not None else '-'}`, reason `{signal_row.get('itee_entry_reason', '-') if signal_row is not None else '-'}`"
    )
    lines.append("")

    lines.append("## Execution Bridge")
    lines.append("")
    lines.append(f"- Fill price open: `{_fmt_num(fill_price_val)}`")
    lines.append(f"- Executed SL / TP: `{_fmt_num(exec_sl_val)}` / `{_fmt_num(exec_tp_val)}`")
    lines.append(f"- Execution RR at fill: `{_fmt_num(exec_rr_val, 4)}`")
    lines.append(f"- Post-fill re-anchor applied: `{_bool_word(reanchored)}`")
    lines.append(f"- Fill minus emitted entry: `{_fmt_num(fill_minus_signal)}`")
    lines.append(f"- Signal risk distance: `{_fmt_num(signal_risk)}`")
    lines.append(f"- Fill risk distance: `{_fmt_num(fill_risk)}`")
    lines.append(f"- Signal reward distance: `{_fmt_num(signal_reward)}`")
    lines.append(f"- Fill reward distance: `{_fmt_num(fill_reward)}`")
    lines.append(
        f"- Risk distance preserved: `{_bool_word(_distance_preserved(signal_risk, fill_risk, point=point_value))}`"
    )
    lines.append(
        f"- Reward distance preserved: `{_bool_word(_distance_preserved(signal_reward, fill_reward, point=point_value))}`"
    )
    lines.append("")

    lines.append("## Raw Candle Check")
    lines.append("")
    lines.append(
        "| Bar | Open | High | Low | Close | Signal entry gap to bar range |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|")
    for label, bar, gap in (
        ("Signal bar", signal_bar, signal_bar_gap),
        ("Execution bar", execution_bar, execution_bar_gap),
    ):
        if bar is None:
            lines.append(f"| {label} | - | - | - | - | - |")
            continue
        lines.append(
            "| {label} | {open_} | {high} | {low} | {close} | {gap} |".format(
                label=label,
                open_=_fmt_num(bar.get("open_num")),
                high=_fmt_num(bar.get("high_num")),
                low=_fmt_num(bar.get("low_num")),
                close=_fmt_num(bar.get("close_num")),
                gap=_fmt_num(gap),
            )
        )
    lines.append("")

    lines.append("## Trade Outcome")
    lines.append("")
    lines.append(f"- Exit reason: `{trade.get('exit_reason', '-')}`")
    lines.append(f"- Realized RR: `{_fmt_num(trade.get('rr_realized_num'), 4)}`")
    lines.append(f"- Net PnL: `{_fmt_num(trade.get('net_pnl'), 2)}`")
    lines.append(f"- Duration bars: `{trade.get('duration_bars', '-')}`")
    lines.append("")

    lines.append("## Interpretation")
    lines.append("")
    if signal_bar_gap is not None:
        lines.append(
            f"- Emitted entry sat `{_fmt_num(signal_bar_gap)}` away from the signal bar range."
        )
    if execution_bar_gap is not None:
        lines.append(
            f"- Emitted entry sat `{_fmt_num(execution_bar_gap)}` away from the execution bar range."
        )
    if fill_minus_signal is not None:
        lines.append(
            f"- Next-bar fill shifted the trade entry by `{_fmt_num(fill_minus_signal)}` versus the emitted setup entry."
        )
    if reanchored:
        lines.append(
            "- The execution layer preserved the original signal distances instead of preserving the original absolute SL/TP prices."
        )
    if itee_json or ghost_json:
        lines.append(
            "- Module context confirms this report is describing the accepted blueprint setup, not a later time-management modification."
        )
    lines.append("")
    return "\n".join(lines) + "\n"


def build_summary_report(
    run_dir: Path,
    *,
    symbol: str,
    timeframe: str = "M15",
    top: int = 10,
) -> str:
    trades = _load_trades(run_dir)
    executions = _load_execution_audit(run_dir)
    candle_audit = _load_candle_audit(run_dir)
    raw = _load_raw_timeframe(run_dir, str(symbol).upper(), str(timeframe).upper())

    if trades.empty:
        return "# Signal-Fill Contract Summary\n\n- No trades were found.\n"

    subset = trades[trades["symbol"] == str(symbol).upper()].copy()
    if subset.empty:
        return "# Signal-Fill Contract Summary\n\n- No matching symbol trades were found.\n"

    subset = subset.sort_values(["signal_time_ts", "entry_time_ts", "ticket_key"])
    cases = [
        _analyze_trade_case(
            trade=trade,
            executions=executions,
            candle_audit=candle_audit,
            raw=raw,
        )
        for _, trade in subset.iterrows()
    ]
    total = len(cases)
    joined = [case for case in cases if case["execution"] is not None and case["signal_entry_val"] is not None]
    range_joined = [case for case in joined if case["signal_bar"] is not None and case["execution_bar"] is not None]

    fill_mismatch_count = sum(1 for case in joined if case["fill_mismatch"])
    reanchored_count = sum(1 for case in joined if case["reanchored"])
    outside_signal_count = sum(1 for case in range_joined if case["outside_signal_bar"])
    outside_execution_count = sum(1 for case in range_joined if case["outside_execution_bar"])
    outside_both_cases = [case for case in range_joined if case["outside_both_bars"]]
    outside_both_count = len(outside_both_cases)
    outside_both_reanchored = sum(1 for case in outside_both_cases if case["reanchored"])
    risk_preserved_count = sum(1 for case in joined if case["risk_preserved"])
    reward_preserved_count = sum(1 for case in joined if case["reward_preserved"])

    fill_shifts = [_max_abs(case["fill_minus_signal"]) for case in joined if case["fill_minus_signal"] is not None]
    mean_abs_fill_shift = (sum(fill_shifts) / len(fill_shifts)) if fill_shifts else None
    max_abs_fill_shift = max(fill_shifts) if fill_shifts else None

    daily_counts: Dict[str, int] = {}
    for case in outside_both_cases:
        key = _signal_date_key(case["trade"].get("signal_time_ts"))
        daily_counts[key] = int(daily_counts.get(key, 0)) + 1
    top_days = sorted(daily_counts.items(), key=lambda item: (-item[1], item[0]))[:5]

    top = max(1, int(top))
    largest_cases = sorted(
        outside_both_cases if outside_both_cases else joined,
        key=lambda case: (
            _max_abs(case["signal_bar_gap"], case["execution_bar_gap"]),
            _max_abs(case["fill_minus_signal"]),
        ),
        reverse=True,
    )[:top]

    systemic = outside_both_count > 0 and outside_both_count >= max(1, int(round(len(range_joined) * 0.5)))
    lines = ["# Signal-Fill Contract Summary", "", "## Coverage", ""]
    lines.append(f"- Run directory: `{run_dir}`")
    lines.append(f"- Symbol/timeframe: `{str(symbol).upper()}` `{str(timeframe).upper()}`")
    lines.append(f"- Trades found: `{total}`")
    lines.append(f"- Joined signal/execution cases: `{len(joined)} / {total}`")
    lines.append(f"- Cases with both raw bars: `{len(range_joined)} / {total}`")
    lines.append("")

    lines.append("## Core Metrics")
    lines.append("")
    lines.append(f"- Fill differed from emitted entry: `{_summary_frac(fill_mismatch_count, len(joined))}`")
    lines.append(f"- Post-fill re-anchor applied: `{_summary_frac(reanchored_count, len(joined))}`")
    lines.append(f"- Emitted entry outside signal bar: `{_summary_frac(outside_signal_count, len(range_joined))}`")
    lines.append(f"- Emitted entry outside execution bar: `{_summary_frac(outside_execution_count, len(range_joined))}`")
    lines.append(f"- Emitted entry outside both bars: `{_summary_frac(outside_both_count, len(range_joined))}`")
    lines.append(f"- Outside-both cases with re-anchor: `{_summary_frac(outside_both_reanchored, outside_both_count)}`")
    lines.append(f"- Risk distance preserved after fill: `{_summary_frac(risk_preserved_count, len(joined))}`")
    lines.append(f"- Reward distance preserved after fill: `{_summary_frac(reward_preserved_count, len(joined))}`")
    lines.append(f"- Mean absolute fill shift: `{_fmt_num(mean_abs_fill_shift)}`")
    lines.append(f"- Max absolute fill shift: `{_fmt_num(max_abs_fill_shift)}`")
    lines.append("")

    lines.append("## Concentration")
    lines.append("")
    if top_days:
        for day, count in top_days:
            lines.append(f"- `{day}`: `{count}` outside-both cases")
    else:
        lines.append("- No outside-both cases were found.")
    lines.append("")

    lines.append("## Largest Drift Cases")
    lines.append("")
    lines.append("| Ticket | Signal time | Side | Emitted entry | Fill | Signal gap | Exec gap | H4 zone | Re-anchor |")
    lines.append("|---|---|---|---:|---:|---:|---:|---|---|")
    for case in largest_cases:
        trade = case["trade"]
        signal_row = case["signal_row"]
        lines.append(
            "| {ticket} | {signal_time} | {side} | {entry} | {fill} | {sig_gap} | {exec_gap} | {zone} | {reanchor} |".format(
                ticket=trade.get("ticket_key", "-"),
                signal_time=_fmt_ts(trade.get("signal_time_ts")),
                side=case["signal_side"],
                entry=_fmt_num(case["signal_entry_val"]),
                fill=_fmt_num(case["fill_price_val"]),
                sig_gap=_fmt_num(case["signal_bar_gap"]),
                exec_gap=_fmt_num(case["execution_bar_gap"]),
                zone=signal_row.get("avandra_h4_zone", "-") if signal_row is not None else "-",
                reanchor=_bool_word(case["reanchored"]),
            )
        )
    lines.append("")

    lines.append("## Interpretation")
    lines.append("")
    if systemic:
        lines.append(
            "- This run shows a systemic contract mismatch: emitted blueprint entries frequently sit outside both bars while execution still happens at next-bar open."
        )
    elif outside_both_count > 0:
        lines.append(
            "- This run contains repeatable contract-mismatch cases, but they are not the majority of analyzed trades."
        )
    else:
        lines.append("- This run did not show outside-both-bar mismatches in the analyzed trades.")
    lines.append(
        "- Avandra still emits zone-style entry geometry, but the backtest schedules market execution on the next bar and then re-anchors SL/TP around the fill."
    )
    lines.append(
        "- This report is diagnostic only; it does not change execution behavior. The next safe step is to decide whether blueprint entries are meant to be market-ready levels or zone-touch levels."
    )
    lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit emitted signal geometry against executed backtest fill.")
    parser.add_argument("--run-dir", required=True, help="Backtest output directory")
    parser.add_argument("--symbol", required=True, help="Symbol, for example USDJPY")
    parser.add_argument("--timeframe", default="M15", help="Raw timeframe file to inspect")
    parser.add_argument("--summary", action="store_true", help="Render a multi-trade contract summary")
    parser.add_argument("--top", type=int, default=10, help="Max rows in the summary drift table")
    parser.add_argument("--ticket", default="", help="Optional trade ticket selector")
    parser.add_argument("--signal-time", default="", help="Optional exact signal time selector")
    parser.add_argument("--entry-time", default="", help="Optional exact entry time selector")
    parser.add_argument("--output", default="", help="Optional markdown output path")
    args = parser.parse_args()

    run_dir = Path(args.run_dir)
    if args.summary:
        report = build_summary_report(
            run_dir,
            symbol=args.symbol,
            timeframe=args.timeframe,
            top=args.top,
        )
    else:
        report = build_report(
            run_dir,
            symbol=args.symbol,
            timeframe=args.timeframe,
            ticket=args.ticket,
            signal_time=args.signal_time,
            entry_time=args.entry_time,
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
