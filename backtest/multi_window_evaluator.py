"""Run the same strategy across multiple windows and summarize robustness metrics.

Usage example:
  python backtest/multi_window_evaluator.py --mode days --windows-days 7,14,30 --symbols EURUSD,GBPUSD
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

try:
    from backtest.run_backtest import run_backtest
except ModuleNotFoundError:
    # Allows direct execution: python backtest/multi_window_evaluator.py
    ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if ROOT_DIR not in sys.path:
        sys.path.insert(0, ROOT_DIR)
    from backtest.run_backtest import run_backtest


@dataclass
class WindowSpec:
    mode: str  # days | months
    value: int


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


def _parse_int_list(raw: str) -> List[int]:
    out: List[int] = []
    for tok in str(raw or "").split(","):
        tok = tok.strip()
        if not tok:
            continue
        try:
            n = int(tok)
            if n > 0:
                out.append(n)
        except Exception:
            continue
    return out


def _build_windows(args: argparse.Namespace) -> List[WindowSpec]:
    windows: List[WindowSpec] = []
    mode = str(args.mode or "both").strip().lower()
    if mode in ("days", "both"):
        for d in _parse_int_list(args.windows_days):
            windows.append(WindowSpec(mode="days", value=int(d)))
    if mode in ("months", "both"):
        for m in _parse_int_list(args.windows_months):
            windows.append(WindowSpec(mode="months", value=int(m)))
    return windows


def _build_backtest_args(
    *,
    spec: WindowSpec,
    symbols: str,
    timeframe: Optional[str],
    config_path: str,
    output_dir: str,
    run_id: str,
    log_level: str,
) -> argparse.Namespace:
    return argparse.Namespace(
        months=(spec.value if spec.mode == "months" else 1),
        days=(spec.value if spec.mode == "days" else None),
        timeframe=timeframe,
        symbols=symbols,
        initial_balance=None,
        config_path=config_path,
        output_dir=output_dir,
        run_id=run_id,
        progress_file="",
        log_level=log_level,
        oos_ratio=None,
        walk_forward_folds=None,
    )


def _write_csv(path: str, rows: List[Dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fieldnames = [
        "window_mode",
        "window_value",
        "run_id",
        "run_dir",
        "total_trades",
        "net_profit",
        "profit_factor",
        "win_rate",
        "expectancy_per_trade",
        "max_drawdown_pct",
    ]
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k) for k in fieldnames})


def main() -> int:
    parser = argparse.ArgumentParser(description="TomcatBot multi-window backtest evaluator")
    parser.add_argument("--mode", type=str, default="both", choices=["days", "months", "both"]) 
    parser.add_argument("--windows-days", type=str, default="7,14,30")
    parser.add_argument("--windows-months", type=str, default="1,2,3")
    parser.add_argument("--symbols", type=str, default="")
    parser.add_argument("--timeframe", type=str, default=None)
    parser.add_argument("--config-path", type=str, default="")
    parser.add_argument("--output-dir", type=str, default="")
    parser.add_argument("--run-prefix", type=str, default="MW")
    parser.add_argument("--log-level", type=str, default="INFO")
    args = parser.parse_args()

    windows = _build_windows(args)
    if not windows:
        raise RuntimeError("No windows selected for evaluation.")

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    output_dir = str(args.output_dir or os.path.join("backtest", "output"))

    summary_rows: List[Dict[str, Any]] = []

    for i, spec in enumerate(windows, start=1):
        run_id = f"{args.run_prefix}_{spec.mode}_{spec.value}_{ts}_{i:02d}"
        bt_args = _build_backtest_args(
            spec=spec,
            symbols=str(args.symbols or ""),
            timeframe=args.timeframe,
            config_path=str(args.config_path or ""),
            output_dir=output_dir,
            run_id=run_id,
            log_level=str(args.log_level or "INFO"),
        )
        report = run_backtest(bt_args)
        summary = (report or {}).get("summary", {}) if isinstance(report, dict) else {}
        drawdown = (report or {}).get("drawdown", {}) if isinstance(report, dict) else {}
        run_meta = {}
        if isinstance(report, dict):
            run_meta = dict((report or {}).get("run_meta", {}) or {})
            if not run_meta:
                run_meta = dict((report or {}).get("run_metadata", {}) or {})

        summary_rows.append(
            {
                "window_mode": spec.mode,
                "window_value": int(spec.value),
                "run_id": str(run_meta.get("run_id") or run_id),
                "run_dir": str(run_meta.get("run_dir") or run_meta.get("output_directory") or ""),
                "total_trades": _safe_int(summary.get("total_trades", 0), 0),
                "net_profit": _safe_float(summary.get("net_profit", 0.0), 0.0),
                "profit_factor": _safe_float(summary.get("profit_factor", 0.0), 0.0),
                "win_rate": _safe_float(summary.get("win_rate", 0.0), 0.0),
                "expectancy_per_trade": _safe_float(summary.get("expectancy_per_trade", 0.0), 0.0),
                "max_drawdown_pct": _safe_float(drawdown.get("max_drawdown_pct", 0.0), 0.0),
            }
        )

    out_csv = os.path.join(output_dir, f"{args.run_prefix}_multi_window_summary_{ts}.csv")
    _write_csv(out_csv, summary_rows)

    # Lightweight console summary
    print(f"[MW] runs={len(summary_rows)} summary_csv={out_csv}")
    for row in summary_rows:
        print(
            f"[MW] {row['window_mode']}={row['window_value']} trades={row['total_trades']} "
            f"pf={row['profit_factor']:.3f} net={row['net_profit']:.2f} dd={row['max_drawdown_pct']:.2f}%"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
