import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.promotion_gate import (
    PromotionCriteria,
    compute_positive_weeks_ratio,
    evaluate_from_backtest_artifacts,
)


def test_compute_positive_weeks_ratio():
    df = pd.DataFrame(
        {
            "exit_time": [
                "2026-01-05T12:00:00Z",  # week 2
                "2026-01-06T12:00:00Z",  # week 2
                "2026-01-13T12:00:00Z",  # week 3
                "2026-01-14T12:00:00Z",  # week 3
            ],
            "net_pnl": [10.0, -3.0, -4.0, -2.0],
        }
    )
    ratio = compute_positive_weeks_ratio(df)
    # week2=+7, week3=-6 => 1/2
    assert abs(ratio - 0.5) < 1e-12


def test_evaluate_from_backtest_artifacts_go():
    report = {
        "summary": {"profit_factor": 1.5, "total_trades": 120},
        "drawdown": {"max_drawdown_pct": 8.0},
    }
    trades = pd.DataFrame(
        {
            "exit_time": [
                "2026-01-05T12:00:00Z",
                "2026-01-06T12:00:00Z",
                "2026-01-13T12:00:00Z",
                "2026-01-14T12:00:00Z",
            ],
            "net_pnl": [10.0, -3.0, 5.0, 1.0],
        }
    )
    criteria = PromotionCriteria(
        profit_factor_min=1.3,
        positive_weeks_ratio_min=0.5,
        max_drawdown_pct_max=10.0,
        min_trades=80,
    )
    out = evaluate_from_backtest_artifacts(report=report, trades_df=trades, criteria=criteria)
    assert out["decision"] == "GO"
    assert out["all_criteria_passed"] is True


def test_evaluate_from_backtest_artifacts_no_go_on_drawdown():
    report = {
        "summary": {"profit_factor": 1.6, "total_trades": 160},
        "drawdown": {"max_drawdown_pct": 14.0},
    }
    trades = pd.DataFrame(
        {
            "exit_time": ["2026-01-05T12:00:00Z", "2026-01-13T12:00:00Z"],
            "net_pnl": [10.0, 5.0],
        }
    )
    criteria = PromotionCriteria(
        profit_factor_min=1.3,
        positive_weeks_ratio_min=0.5,
        max_drawdown_pct_max=10.0,
        min_trades=80,
    )
    out = evaluate_from_backtest_artifacts(report=report, trades_df=trades, criteria=criteria)
    assert out["decision"] == "NO_GO"
    assert out["criteria"]["max_drawdown_pct"]["passed"] is False
