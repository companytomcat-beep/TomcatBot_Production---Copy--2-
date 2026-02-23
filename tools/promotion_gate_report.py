"""Generate a real-account promotion gate report from backtest artifacts."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict

import pandas as pd

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(THIS_DIR)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from core.promotion_gate import PromotionCriteria, evaluate_from_backtest_artifacts


def _read_json(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Promotion gate evaluator")
    p.add_argument("--report", required=True, help="Path to backtest_report.json")
    p.add_argument("--trades", required=False, default="", help="Path to backtest_trades.csv")
    p.add_argument("--output", required=False, default="", help="Path to write gate decision JSON")
    p.add_argument("--profit-factor-min", type=float, default=1.30)
    p.add_argument("--positive-weeks-ratio-min", type=float, default=0.60)
    p.add_argument("--max-drawdown-pct-max", type=float, default=10.0)
    p.add_argument("--min-trades", type=int, default=80)
    return p.parse_args()


def main() -> None:
    args = parse_args()
    report = _read_json(args.report)
    trades_df = None
    if args.trades:
        try:
            trades_df = pd.read_csv(args.trades)
        except Exception:
            trades_df = None
    criteria = PromotionCriteria(
        profit_factor_min=float(args.profit_factor_min),
        positive_weeks_ratio_min=float(args.positive_weeks_ratio_min),
        max_drawdown_pct_max=float(args.max_drawdown_pct_max),
        min_trades=int(args.min_trades),
    )
    result = evaluate_from_backtest_artifacts(report=report, trades_df=trades_df, criteria=criteria)
    result["criteria_config"] = {
        "profit_factor_min": float(criteria.profit_factor_min),
        "positive_weeks_ratio_min": float(criteria.positive_weeks_ratio_min),
        "max_drawdown_pct_max": float(criteria.max_drawdown_pct_max),
        "min_trades": int(criteria.min_trades),
    }
    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        print(f"Promotion gate report saved: {args.output}")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

