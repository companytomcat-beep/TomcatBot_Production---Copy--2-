import os
import sys
from datetime import datetime, timezone

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backtest.run_backtest import _build_report


def _ts(offset_hours: int) -> datetime:
    return datetime(2026, 1, 1 + max(0, offset_hours // 24), offset_hours % 24, 0, tzinfo=timezone.utc)


def test_build_report_includes_side_performance_and_side_counters():
    trades = pd.DataFrame(
        [
            {
                "symbol": "EURUSD",
                "side": "BUY",
                "net_pnl": 10.0,
                "rr_realized": 0.5,
                "duration_hours": 3.0,
                "volume_initial": 0.01,
                "volume_closed_total": 0.01,
                "partial_events_count": 0,
                "trail_updates_count": 0,
                "be_updates_count": 0,
                "breakeven_applied": False,
                "sltp_modifications": 0,
                "exit_reason": "take_profit",
                "commission_total": 0.0,
                "slippage_total": 0.0,
                "swap_total": 0.0,
                "total_costs": 0.0,
                "gross_pnl": 10.0,
            },
            {
                "symbol": "EURUSD",
                "side": "SELL",
                "net_pnl": -5.0,
                "rr_realized": -0.3,
                "duration_hours": 4.0,
                "volume_initial": 0.01,
                "volume_closed_total": 0.01,
                "partial_events_count": 0,
                "trail_updates_count": 0,
                "be_updates_count": 0,
                "breakeven_applied": False,
                "sltp_modifications": 0,
                "exit_reason": "stop_loss",
                "commission_total": 0.0,
                "slippage_total": 0.0,
                "swap_total": 0.0,
                "total_costs": 0.0,
                "gross_pnl": -5.0,
            },
        ]
    )
    eq = pd.DataFrame(
        [
            {"time": _ts(0), "balance": 1000.0, "equity": 1000.0},
            {"time": _ts(1), "balance": 1005.0, "equity": 1005.0},
        ]
    )
    runtime_stats = {
        "risk_percent": 1.0,
        "max_open_trades": 5,
        "signals_generated_by_side": {"BUY": 3, "SELL": 2},
        "signals_scheduled_by_side": {"BUY": 2, "SELL": 1},
        "orders_executed_by_side": {"BUY": 1, "SELL": 1},
    }
    run_meta = {"initial_balance": 1000.0, "final_balance": 1005.0}
    report = _build_report(
        trades_df=trades,
        equity_curve_df=eq,
        cfg={},
        runtime_stats=runtime_stats,
        run_meta=run_meta,
        temporal_validation={},
    )
    assert "side_performance" in report
    side_perf = report["side_performance"]
    assert isinstance(side_perf, list) and len(side_perf) == 2
    risk_controls = report.get("risk_controls", {})
    assert risk_controls.get("signals_generated_by_side", {}).get("BUY") == 3
    assert report.get("signals_scheduled_by_side", {}).get("SELL") == 1
