"""Parameter sweep for Scoring V2 thresholds.

Runs backtests over a fixed grid and writes:
- backtest/output/scoring_v2_parameter_sweep.csv
- backtest/output/best_profit_factor_config.json

No strategy/execution code is modified; only runtime config override is used.
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import logging
import os
import sys
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(THIS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from backtest.run_backtest import run_backtest
from core import config_loader


MIN_QUALITY_GRID = [40, 50, 60, 70, 80]
MIN_CONFIDENCE_GRID = [0.4, 0.5, 0.6, 0.7, 0.8]
MIN_RANK_MARGIN_GRID = [0, 5, 10, 15, 20]
TOP_N_GRID = [1, 2]


@dataclass(frozen=True)
class SweepCombo:
    min_quality: int
    min_confidence: float
    min_rank_margin: int
    top_n: int


def _parse_list(raw: Optional[str], cast_type: type, default: List[Any]) -> List[Any]:
    if raw is None or str(raw).strip() == "":
        return list(default)
    out: List[Any] = []
    for tok in str(raw).split(","):
        tok_s = str(tok).strip()
        if not tok_s:
            continue
        out.append(cast_type(tok_s))
    return out if out else list(default)


def iter_combos(
    *,
    min_quality_grid: List[int],
    min_confidence_grid: List[float],
    min_rank_margin_grid: List[int],
    top_n_grid: List[int],
) -> Iterable[SweepCombo]:
    for min_quality in min_quality_grid:
        for min_conf in min_confidence_grid:
            for min_margin in min_rank_margin_grid:
                for top_n in top_n_grid:
                    yield SweepCombo(
                        min_quality=int(min_quality),
                        min_confidence=float(min_conf),
                        min_rank_margin=int(min_margin),
                        top_n=int(top_n),
                    )


def _ensure_dir_for_file(path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)


def _override_runtime_config(cfg: Dict[str, Any]) -> None:
    def _load_override(path: Optional[str] = None) -> Dict[str, Any]:
        _ = path
        return cfg

    config_loader.config._loaded = True
    config_loader.config._data = cfg
    config_loader.config.load = _load_override


def _read_metrics(report: Dict[str, Any]) -> Dict[str, float]:
    summary = report.get("summary", {}) if isinstance(report, dict) else {}
    drawdown = report.get("drawdown", {}) if isinstance(report, dict) else {}
    return {
        "profit_factor": float(summary.get("profit_factor", 0.0) or 0.0),
        "winrate": float(summary.get("win_rate_pct", 0.0) or 0.0),
        "total_trades": int(summary.get("total_trades", 0) or 0),
        "max_drawdown": float(drawdown.get("max_drawdown_pct", 0.0) or 0.0),
        "expectancy": float(summary.get("expectancy_per_trade", 0.0) or 0.0),
    }


def _row_from_combo_and_metrics(combo: SweepCombo, metrics: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "min_quality": int(combo.min_quality),
        "min_confidence": float(combo.min_confidence),
        "min_rank_margin": int(combo.min_rank_margin),
        "top_n": int(combo.top_n),
        "profit_factor": float(metrics.get("profit_factor", 0.0) or 0.0),
        "winrate": float(metrics.get("winrate", 0.0) or 0.0),
        "total_trades": int(metrics.get("total_trades", 0) or 0),
        "max_drawdown": float(metrics.get("max_drawdown", 0.0) or 0.0),
        "expectancy": float(metrics.get("expectancy", 0.0) or 0.0),
    }


def _write_rows_csv(path: str, rows: List[Dict[str, Any]]) -> None:
    _ensure_dir_for_file(path)
    fieldnames = [
        "min_quality",
        "min_confidence",
        "min_rank_margin",
        "top_n",
        "profit_factor",
        "winrate",
        "total_trades",
        "max_drawdown",
        "expectancy",
    ]
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _select_best(rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not rows:
        return None

    def _sort_key(r: Dict[str, Any]) -> tuple:
        # Primary objective: max profit factor.
        # Tie-breakers: higher winrate, lower drawdown, higher expectancy, more trades.
        return (
            float(r.get("profit_factor", 0.0) or 0.0),
            float(r.get("winrate", 0.0) or 0.0),
            -float(r.get("max_drawdown", 0.0) or 0.0),
            float(r.get("expectancy", 0.0) or 0.0),
            int(r.get("total_trades", 0) or 0),
        )

    return max(rows, key=_sort_key)


def run_sweep(args: argparse.Namespace) -> Dict[str, Any]:
    base_cfg = copy.deepcopy(config_loader.config.load() or {})
    min_quality_grid = _parse_list(args.min_quality_grid, int, MIN_QUALITY_GRID)
    min_confidence_grid = _parse_list(args.min_confidence_grid, float, MIN_CONFIDENCE_GRID)
    min_rank_margin_grid = _parse_list(args.min_rank_margin_grid, int, MIN_RANK_MARGIN_GRID)
    top_n_grid = _parse_list(args.top_n_grid, int, TOP_N_GRID)

    symbols = [s.strip() for s in str(args.symbols or "").split(",") if s.strip()]
    if symbols:
        base_cfg["symbols"] = symbols
    else:
        symbols = list(base_cfg.get("symbols", []) or [])
    symbols_arg = ",".join(symbols)

    total = len(min_quality_grid) * len(min_confidence_grid) * len(min_rank_margin_grid) * len(top_n_grid)
    max_runs = int(args.max_runs or 0)
    rows: List[Dict[str, Any]] = []
    run_refs: List[Dict[str, Any]] = []

    for idx, combo in enumerate(
        iter_combos(
            min_quality_grid=min_quality_grid,
            min_confidence_grid=min_confidence_grid,
            min_rank_margin_grid=min_rank_margin_grid,
            top_n_grid=top_n_grid,
        ),
        start=1,
    ):
        if max_runs > 0 and idx > max_runs:
            break
        cfg = copy.deepcopy(base_cfg)
        strategy = cfg.setdefault("strategy", {})
        strategy.update(
            {
                "scoring_v2_selection_enabled": True,
                "scoring_v2_production_enabled": True,
                "scoring_v2_shadow_mode": False,
                "scoring_v2_fallback_on_error": True,
                "scoring_v2_kill_switch_enabled": True,
                "scoring_v2_min_quality": int(combo.min_quality),
                "scoring_v2_min_confidence": float(combo.min_confidence),
                "scoring_v2_min_rank_margin": int(combo.min_rank_margin),
                "scoring_v2_top_n_per_cycle": int(combo.top_n),
            }
        )
        _override_runtime_config(cfg)

        logging.warning(
            "Sweep %d/%d | min_quality=%s min_confidence=%s min_rank_margin=%s top_n=%s",
            idx,
            total,
            combo.min_quality,
            combo.min_confidence,
            combo.min_rank_margin,
            combo.top_n,
        )

        bt_args = argparse.Namespace(
            months=int(args.months),
            days=(int(args.days) if args.days is not None else None),
            timeframe=(str(args.timeframe).upper() if args.timeframe else None),
            symbols=symbols_arg,
            initial_balance=(float(args.initial_balance) if args.initial_balance is not None else None),
            output_dir=str(args.run_output_dir or ""),
            log_level=str(args.backtest_log_level or "INFO"),
        )
        result = run_backtest(bt_args)
        report_path = str(result.get("report_path") or "")
        with open(report_path, "r", encoding="utf-8") as f:
            report = json.load(f)

        metrics = _read_metrics(report)
        row = _row_from_combo_and_metrics(combo, metrics)
        rows.append(row)
        run_refs.append(
            {
                "combo": {
                    "min_quality": combo.min_quality,
                    "min_confidence": combo.min_confidence,
                    "min_rank_margin": combo.min_rank_margin,
                    "top_n": combo.top_n,
                },
                "run_dir": result.get("run_dir"),
                "report_path": report_path,
            }
        )

        # Keep an always-fresh CSV in case sweep is interrupted.
        _write_rows_csv(args.output_csv, rows)

    best = _select_best(rows)
    if best is None:
        raise RuntimeError("Sweep produced no rows.")

    best_json = {
        "best_by": "profit_factor",
        "best_config": {
            "scoring_v2_min_quality": int(best["min_quality"]),
            "scoring_v2_min_confidence": float(best["min_confidence"]),
            "scoring_v2_min_rank_margin": int(best["min_rank_margin"]),
            "scoring_v2_top_n_per_cycle": int(best["top_n"]),
            "scoring_v2_selection_enabled": True,
            "scoring_v2_production_enabled": True,
            "scoring_v2_shadow_mode": False,
            "scoring_v2_fallback_on_error": True,
            "scoring_v2_kill_switch_enabled": True,
        },
        "metrics": {
            "profit_factor": float(best["profit_factor"]),
            "winrate": float(best["winrate"]),
            "total_trades": int(best["total_trades"]),
            "max_drawdown": float(best["max_drawdown"]),
            "expectancy": float(best["expectancy"]),
        },
        "grid": {
            "scoring_v2_min_quality": min_quality_grid,
            "scoring_v2_min_confidence": min_confidence_grid,
            "scoring_v2_min_rank_margin": min_rank_margin_grid,
            "scoring_v2_top_n_per_cycle": top_n_grid,
        },
        "dataset": {
            "months": int(args.months),
            "days": (int(args.days) if args.days is not None else None),
            "timeframe": (str(args.timeframe).upper() if args.timeframe else None),
            "symbols": symbols,
        },
        "runs_count": len(rows),
        "run_references_path": os.path.abspath(args.run_refs_json),
    }

    _ensure_dir_for_file(args.best_json)
    with open(args.best_json, "w", encoding="utf-8") as f:
        json.dump(best_json, f, indent=2, ensure_ascii=False)

    _ensure_dir_for_file(args.run_refs_json)
    with open(args.run_refs_json, "w", encoding="utf-8") as f:
        json.dump({"runs": run_refs}, f, indent=2, ensure_ascii=False)

    return {
        "output_csv": os.path.abspath(args.output_csv),
        "best_json": os.path.abspath(args.best_json),
        "run_refs_json": os.path.abspath(args.run_refs_json),
        "rows": len(rows),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scoring V2 parameter sweep runner")
    parser.add_argument("--months", type=int, default=1, help="Backtest months for each sweep run")
    parser.add_argument("--days", type=int, default=None, help="Optional explicit day range; when set, overrides months")
    parser.add_argument(
        "--timeframe",
        type=str,
        default="H4",
        help="Backtest timeframe for each run (e.g., M15/H1/H4).",
    )
    parser.add_argument(
        "--symbols",
        type=str,
        default="EURUSD,GBPUSD,XAUUSD",
        help="Comma-separated symbols; default aligns with recent comparison dataset.",
    )
    parser.add_argument("--initial-balance", type=float, default=None, help="Optional initial balance override")
    parser.add_argument(
        "--run-output-dir",
        type=str,
        default="",
        help="Optional output root for individual run folders; empty => backtest/output",
    )
    parser.add_argument(
        "--output-csv",
        type=str,
        default=os.path.join("backtest", "output", "scoring_v2_parameter_sweep.csv"),
        help="Final sweep CSV output path.",
    )
    parser.add_argument(
        "--best-json",
        type=str,
        default=os.path.join("backtest", "output", "best_profit_factor_config.json"),
        help="Best config JSON output path.",
    )
    parser.add_argument(
        "--run-refs-json",
        type=str,
        default=os.path.join("backtest", "output", "scoring_v2_parameter_sweep_runs.json"),
        help="Stores per-combo run_dir/report_path references.",
    )
    parser.add_argument(
        "--backtest-log-level",
        type=str,
        default="WARNING",
        help="Backtest logging level for each run.",
    )
    parser.add_argument("--min-quality-grid", type=str, default="", help="Comma list, e.g. 50,60,70")
    parser.add_argument("--min-confidence-grid", type=str, default="", help="Comma list, e.g. 0.4,0.6,0.8")
    parser.add_argument("--min-rank-margin-grid", type=str, default="", help="Comma list, e.g. 0,5,10")
    parser.add_argument("--top-n-grid", type=str, default="", help="Comma list, e.g. 1,2")
    parser.add_argument("--max-runs", type=int, default=0, help="Optional hard cap on combinations (0=all)")
    parser.add_argument("--log-level", type=str, default="INFO", help="Sweep logger level.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    lvl = getattr(logging, str(args.log_level).upper(), logging.INFO)
    logging.basicConfig(level=lvl, format="[%(asctime)s] %(levelname)s: %(message)s")
    result = run_sweep(args)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
