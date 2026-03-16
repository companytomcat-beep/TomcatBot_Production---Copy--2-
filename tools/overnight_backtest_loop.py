from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

try:
    from backtest.run_backtest import run_backtest
except ModuleNotFoundError:
    ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if ROOT_DIR not in sys.path:
        sys.path.insert(0, ROOT_DIR)
    from backtest.run_backtest import run_backtest


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return float(default)


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _top_hist_key(hist: Any) -> str:
    if not isinstance(hist, dict) or not hist:
        return ""
    best_key = ""
    best_val = -1
    for key, value in hist.items():
        cur = _safe_int(value, 0)
        if cur > best_val:
            best_key = str(key or "")
            best_val = cur
    return best_key


def _top_stage_by_total(profile: Any) -> str:
    if not isinstance(profile, dict) or not profile:
        return ""
    best_stage = ""
    best_total = -1.0
    for stage, node in profile.items():
        if not isinstance(node, dict):
            continue
        total = _safe_float(node.get("total_elapsed_ms"), 0.0)
        if total > best_total:
            best_total = total
            best_stage = str(stage or "")
    return best_stage


def _build_backtest_args(
    *,
    args: argparse.Namespace,
    run_id: str,
    output_dir: str,
) -> argparse.Namespace:
    return argparse.Namespace(
        months=int(args.months),
        days=(int(args.days) if args.days is not None else None),
        start=str(args.start or ""),
        end=str(args.end or ""),
        window_id=str(args.window_id or ""),
        label=str(args.label or ""),
        timeframe=args.timeframe,
        symbols=str(args.symbols or ""),
        initial_balance=(float(args.initial_balance) if args.initial_balance is not None else None),
        config_path=str(args.config_path or ""),
        output_dir=output_dir,
        run_id=run_id,
        progress_file="",
        log_level=str(args.log_level or "INFO"),
        stage_trace=bool(args.stage_trace),
        runtime_profile=bool(args.runtime_profile),
        oos_ratio=(float(args.oos_ratio) if args.oos_ratio is not None else None),
        walk_forward_folds=(int(args.walk_forward_folds) if args.walk_forward_folds is not None else None),
        collision_policy=args.collision_policy,
    )


def _extract_row(
    *,
    iteration: int,
    run_id: str,
    elapsed_sec: float,
    result: Dict[str, Any],
) -> Dict[str, Any]:
    summary = dict(result.get("summary", {}) or {})
    runtime = dict(result.get("runtime_flow_stats", {}) or {})
    return {
        "iteration": int(iteration),
        "run_id": str(run_id),
        "run_dir": str(result.get("run_dir") or ""),
        "elapsed_sec": round(float(elapsed_sec), 3),
        "trades": _safe_int(summary.get("total_trades"), 0),
        "profit_factor": _safe_float(summary.get("profit_factor"), 0.0),
        "net_profit": _safe_float(summary.get("net_profit"), 0.0),
        "win_rate_pct": _safe_float(summary.get("win_rate_pct"), 0.0),
        "blueprint_rejects": _safe_int(runtime.get("blueprint_reject_count"), 0),
        "top_reject_reason": _top_hist_key(runtime.get("blueprint_reason_histogram", {})),
        "top_stage_total_ms": _top_stage_by_total(runtime.get("blueprint_stage_profile", {})),
        "generation_avg_ms": _safe_float(runtime.get("blueprint_generation_elapsed_ms_avg"), 0.0),
        "generation_max_ms": _safe_float(runtime.get("blueprint_generation_elapsed_ms_max"), 0.0),
        "stage_trace_path": str(result.get("stage_trace_path") or ""),
        "report_path": str(result.get("report_path") or ""),
    }


def _write_summary_csv(path: str, rows: List[Dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fieldnames = [
        "iteration",
        "run_id",
        "run_dir",
        "elapsed_sec",
        "trades",
        "profit_factor",
        "net_profit",
        "win_rate_pct",
        "blueprint_rejects",
        "top_reject_reason",
        "top_stage_total_ms",
        "generation_avg_ms",
        "generation_max_ms",
        "stage_trace_path",
        "report_path",
    ]
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k) for k in fieldnames})


def main() -> int:
    parser = argparse.ArgumentParser(description="Repeat a two-month backtest loop and keep score per iteration")
    parser.add_argument("--symbols", type=str, required=True, help="Comma-separated symbols")
    parser.add_argument("--start", type=str, default="", help="Exact UTC start date/date-time")
    parser.add_argument("--end", type=str, default="", help="Exact UTC end date/date-time")
    parser.add_argument("--months", type=int, default=2, help="Fallback month range when exact range is not provided")
    parser.add_argument("--days", type=int, default=None, help="Optional explicit day range")
    parser.add_argument("--window-id", type=str, default="", help="Stable window identifier")
    parser.add_argument("--label", type=str, default="", help="Human-readable window label")
    parser.add_argument("--timeframe", type=str, default=None)
    parser.add_argument("--config-path", type=str, default="")
    parser.add_argument("--output-dir", type=str, default=os.path.join("backtest", "output"))
    parser.add_argument("--run-prefix", type=str, default="OVERNIGHT")
    parser.add_argument("--iterations", type=int, default=8)
    parser.add_argument("--sleep-seconds", type=float, default=0.0)
    parser.add_argument("--target-trades", type=int, default=200)
    parser.add_argument("--target-profit-factor", type=float, default=10.0)
    parser.add_argument("--initial-balance", type=float, default=None)
    parser.add_argument("--log-level", type=str, default="INFO")
    parser.add_argument("--stage-trace", action="store_true")
    parser.add_argument("--runtime-profile", action="store_true")
    parser.add_argument("--oos-ratio", type=float, default=None)
    parser.add_argument("--walk-forward-folds", type=int, default=None)
    parser.add_argument("--collision-policy", type=str, default=None)
    args = parser.parse_args()

    if not str(args.start or "").strip() and not str(args.end or "").strip():
        args.months = max(1, int(args.months or 2))

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    loop_dir = os.path.join(str(args.output_dir), f"{args.run_prefix}_loop_{ts}")
    os.makedirs(loop_dir, exist_ok=True)
    rows: List[Dict[str, Any]] = []
    stop_reason = "iterations_exhausted"

    for iteration in range(1, max(1, int(args.iterations)) + 1):
        run_id = f"{args.run_prefix}_{ts}_{iteration:03d}"
        bt_args = _build_backtest_args(args=args, run_id=run_id, output_dir=str(args.output_dir))
        started = time.perf_counter()
        result = run_backtest(bt_args)
        elapsed_sec = time.perf_counter() - started
        row = _extract_row(iteration=iteration, run_id=run_id, elapsed_sec=elapsed_sec, result=result)
        rows.append(row)
        print(
            f"[LOOP] iter={row['iteration']} trades={row['trades']} pf={row['profit_factor']:.4f} "
            f"net={row['net_profit']:.2f} avg_ms={row['generation_avg_ms']:.3f} "
            f"top_stage={row['top_stage_total_ms']} top_reject={row['top_reject_reason']}"
        )
        if int(row["trades"]) >= int(args.target_trades) and float(row["profit_factor"]) >= float(args.target_profit_factor):
            stop_reason = "target_hit"
            break
        if float(args.sleep_seconds or 0.0) > 0 and iteration < int(args.iterations):
            time.sleep(float(args.sleep_seconds))

    summary_csv = os.path.join(loop_dir, "loop_summary.csv")
    summary_json = os.path.join(loop_dir, "loop_summary.json")
    _write_summary_csv(summary_csv, rows)
    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "stop_reason": stop_reason,
        "target_trades": int(args.target_trades),
        "target_profit_factor": float(args.target_profit_factor),
        "rows": rows,
    }
    with open(summary_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    print(f"[LOOP] stop_reason={stop_reason} summary_csv={summary_csv}")
    print(f"[LOOP] summary_json={summary_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
