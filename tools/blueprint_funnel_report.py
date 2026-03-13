from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple


REASON_RUNBOOK: Dict[str, List[str]] = {
    "STATE_NOT_EXECUTE_READY": [
        "strategy_blueprint.state_soft_entry_enabled",
        "strategy_blueprint.state_soft_entry_allowed_states",
        "strategy_blueprint.state_soft_entry_min_avandra_score",
        "strategy_blueprint.state_soft_entry_require_side_match",
    ],
    "WAIT_H4_RANGE": [
        "strategy_blueprint.itee_soft_entry_enabled",
        "strategy_blueprint.itee_soft_entry_reasons",
        "strategy_blueprint.itee_soft_entry_min_avandra_score",
        "strategy_blueprint.itee_soft_entry_require_execute_ready",
    ],
    "D1_RANGE": [
        "strategy_blueprint.itee_soft_entry_enabled",
        "strategy_blueprint.itee_soft_entry_reasons",
        "strategy_blueprint.itee_soft_entry_min_avandra_score",
    ],
    "WAIT_H1_BULLISH_FLIP": [
        "strategy_blueprint.itee_soft_entry_enabled",
        "strategy_blueprint.itee_soft_entry_reasons",
        "strategy_blueprint.itee_soft_entry_min_avandra_score",
    ],
    "WAIT_H1_BEARISH_FLIP": [
        "strategy_blueprint.itee_soft_entry_enabled",
        "strategy_blueprint.itee_soft_entry_reasons",
        "strategy_blueprint.itee_soft_entry_min_avandra_score",
    ],
    "GHOST_COHERENCE_FAILED": [
        "strategy_blueprint.ghost_coherence_hard_block",
    ],
    "INCOMPLETE_LEVELS": [
        "avandra.set_ready_threshold",
        "strategy.min_rr_quality_floor",
    ],
    "INVALID_LEVELS": [
        "ghost_sl.tick_size",
        "execution.max_spread_points",
        "risk.max_lot",
    ],
}


def _load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _safe_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _safe_float(value: Any) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _load_trades_summary_by_symbol(trades_csv: Path) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    if not trades_csv.exists():
        return out
    with trades_csv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            symbol = str(row.get("symbol") or "").strip().upper()
            if not symbol:
                continue
            node = out.setdefault(
                symbol,
                {
                    "trades_total": 0,
                    "wins": 0,
                    "losses": 0,
                    "breakeven": 0,
                    "gross_profit": 0.0,
                    "gross_loss": 0.0,
                    "net_pnl": 0.0,
                },
            )
            pnl = _safe_float(row.get("net_pnl"))
            node["trades_total"] = int(node["trades_total"]) + 1
            node["net_pnl"] = float(node["net_pnl"]) + pnl
            if pnl > 0:
                node["wins"] = int(node["wins"]) + 1
                node["gross_profit"] = float(node["gross_profit"]) + pnl
            elif pnl < 0:
                node["losses"] = int(node["losses"]) + 1
                node["gross_loss"] = float(node["gross_loss"]) + pnl
            else:
                node["breakeven"] = int(node["breakeven"]) + 1
    return out


def _extract_symbols(report: Dict[str, Any], trades_by_symbol: Dict[str, Dict[str, Any]]) -> List[str]:
    symbols: set[str] = set()
    run_meta = report.get("run_metadata", {}) if isinstance(report, dict) else {}
    raw_symbols = run_meta.get("symbols", [])
    if isinstance(raw_symbols, list):
        for s in raw_symbols:
            txt = str(s or "").strip().upper()
            if txt:
                symbols.add(txt)
    rt = report.get("runtime_flow_stats", {}) if isinstance(report, dict) else {}
    for key in (
        "blueprint_funnel_by_symbol",
        "signals_generated_by_symbol",
        "signals_scheduled_by_symbol",
        "orders_executed_by_symbol",
    ):
        node = rt.get(key, {})
        if isinstance(node, dict):
            for s in node.keys():
                txt = str(s or "").strip().upper()
                if txt:
                    symbols.add(txt)
    symbols.update(trades_by_symbol.keys())
    return sorted(symbols)


def _rate(num: float, den: float) -> float:
    if den <= 0:
        return 0.0
    return float(num) / float(den)


def _build_rows(report: Dict[str, Any], trades_by_symbol: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    rt = report.get("runtime_flow_stats", {}) if isinstance(report, dict) else {}
    funnel_by_symbol = rt.get("blueprint_funnel_by_symbol", {}) if isinstance(rt, dict) else {}
    sig_gen_by_symbol = rt.get("signals_generated_by_symbol", {}) if isinstance(rt, dict) else {}
    sig_sched_by_symbol = rt.get("signals_scheduled_by_symbol", {}) if isinstance(rt, dict) else {}
    exec_by_symbol = rt.get("orders_executed_by_symbol", {}) if isinstance(rt, dict) else {}
    rows: List[Dict[str, Any]] = []
    for symbol in _extract_symbols(report, trades_by_symbol):
        f_node = funnel_by_symbol.get(symbol, {}) if isinstance(funnel_by_symbol, dict) else {}
        t_node = trades_by_symbol.get(symbol, {})
        detected = _safe_int(f_node.get("detected"))
        accepted = _safe_int(f_node.get("accepted"))
        rejected = _safe_int(f_node.get("rejected"))
        generated = _safe_int(sig_gen_by_symbol.get(symbol))
        scheduled = _safe_int(sig_sched_by_symbol.get(symbol))
        executed = _safe_int(exec_by_symbol.get(symbol))
        trades_total = _safe_int(t_node.get("trades_total"))
        wins = _safe_int(t_node.get("wins"))
        losses = _safe_int(t_node.get("losses"))
        gross_profit = _safe_float(t_node.get("gross_profit"))
        gross_loss_abs = abs(_safe_float(t_node.get("gross_loss")))
        pf = (gross_profit / gross_loss_abs) if gross_loss_abs > 0 else (999.0 if gross_profit > 0 else 0.0)
        row = {
            "symbol": symbol,
            "detected": detected,
            "accepted": accepted,
            "rejected": rejected,
            "generated": generated,
            "scheduled": scheduled,
            "executed": executed,
            "trades_total": trades_total,
            "wins": wins,
            "losses": losses,
            "win_rate_pct": round(_rate(wins, trades_total) * 100.0, 2),
            "accept_rate_pct": round(_rate(accepted, detected) * 100.0, 2),
            "schedule_rate_pct": round(_rate(scheduled, accepted or detected) * 100.0, 2),
            "execute_rate_pct": round(_rate(executed, scheduled) * 100.0, 2),
            "net_pnl": round(_safe_float(t_node.get("net_pnl")), 8),
            "profit_factor": round(float(pf), 4),
            "top_reject_reason": _top_reason(f_node.get("reason_histogram", {})),
        }
        rows.append(row)
    rows.sort(key=lambda r: (int(r.get("detected", 0)), int(r.get("executed", 0))), reverse=True)
    return rows


def _top_reason(reason_hist: Any) -> str:
    if not isinstance(reason_hist, dict) or not reason_hist:
        return ""
    best_key = ""
    best_val = -1
    for k, v in reason_hist.items():
        iv = _safe_int(v)
        if iv > best_val:
            best_val = iv
            best_key = str(k or "")
    return best_key


def _top_reasons_global(report: Dict[str, Any], limit: int = 8) -> List[Tuple[str, int]]:
    rt = report.get("runtime_flow_stats", {}) if isinstance(report, dict) else {}
    hist = rt.get("blueprint_reason_histogram", {}) if isinstance(rt, dict) else {}
    if not isinstance(hist, dict):
        return []
    pairs: List[Tuple[str, int]] = []
    for k, v in hist.items():
        pairs.append((str(k or ""), _safe_int(v)))
    pairs.sort(key=lambda x: x[1], reverse=True)
    return pairs[: max(1, int(limit))]


def _write_csv(rows: Iterable[Dict[str, Any]], out_csv: Path) -> None:
    rows_list = list(rows)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    cols = [
        "symbol",
        "detected",
        "accepted",
        "rejected",
        "generated",
        "scheduled",
        "executed",
        "trades_total",
        "wins",
        "losses",
        "win_rate_pct",
        "accept_rate_pct",
        "schedule_rate_pct",
        "execute_rate_pct",
        "net_pnl",
        "profit_factor",
        "top_reject_reason",
    ]
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=cols)
        writer.writeheader()
        for row in rows_list:
            writer.writerow({k: row.get(k) for k in cols})


def _write_runbook(report: Dict[str, Any], runbook_path: Path) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    tops = _top_reasons_global(report, limit=10)
    lines: List[str] = []
    lines.append("# Blueprint Reject Runbook")
    lines.append("")
    lines.append(f"- Generated at UTC: `{now_iso}`")
    lines.append("")
    lines.append("## Top Reject Reasons")
    lines.append("")
    if not tops:
        lines.append("- No reject reasons found.")
    else:
        for reason, count in tops:
            lines.append(f"- `{reason}`: {count}")
    lines.append("")
    lines.append("## Config Knob Mapping")
    lines.append("")
    for reason, count in tops:
        lines.append(f"### {reason} ({count})")
        knobs = REASON_RUNBOOK.get(reason, [])
        if not knobs:
            lines.append("- no direct knob mapping (needs code-level diagnosis)")
        else:
            for knob in knobs:
                lines.append(f"- `{knob}`")
        lines.append("")
    runbook_path.parent.mkdir(parents=True, exist_ok=True)
    runbook_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build per-symbol blueprint funnel report from a backtest report.")
    parser.add_argument("--report", required=True, help="Path to backtest_report.json")
    parser.add_argument("--trades-csv", default="", help="Optional path to backtest_trades.csv")
    parser.add_argument("--out-csv", default="", help="Output CSV path (default: runtime/reports/blueprint_funnel_<run>.csv)")
    parser.add_argument("--runbook-md", default="", help="Output runbook markdown path")
    args = parser.parse_args()

    report_path = Path(args.report).resolve()
    if not report_path.exists():
        raise FileNotFoundError(f"report not found: {report_path}")
    report = _load_json(report_path)

    run_id = report_path.parent.name
    trades_path = Path(args.trades_csv).resolve() if args.trades_csv else (report_path.parent / "backtest_trades.csv")
    rows = _build_rows(report, _load_trades_summary_by_symbol(trades_path))

    out_csv = Path(args.out_csv).resolve() if args.out_csv else Path("runtime") / "reports" / f"blueprint_funnel_{run_id}.csv"
    runbook_path = (
        Path(args.runbook_md).resolve()
        if args.runbook_md
        else Path("runtime") / "reports" / f"blueprint_funnel_runbook_{run_id}.md"
    )

    _write_csv(rows, out_csv)
    _write_runbook(report, runbook_path)

    print(f"funnel_rows={len(rows)}")
    print(f"funnel_csv={out_csv}")
    print(f"runbook_md={runbook_path}")
    tops = _top_reasons_global(report, limit=5)
    print(f"top_reasons={tops}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
