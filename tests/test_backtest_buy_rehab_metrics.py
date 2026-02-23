import os
import sys
from datetime import datetime, timezone

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backtest.run_backtest import _build_report


def _ts(hour: int) -> datetime:
    return datetime(2026, 1, 1, hour, 0, tzinfo=timezone.utc)


def test_build_report_includes_buy_rehab_runtime_fields():
    trades = pd.DataFrame(
        [
            {
                "symbol": "EURUSD",
                "side": "BUY",
                "net_pnl": 1.0,
                "rr_realized": 0.1,
                "duration_hours": 1.0,
                "volume_initial": 0.01,
                "volume_closed_total": 0.01,
                "partial_events_count": 0,
                "trail_updates_count": 0,
                "be_updates_count": 0,
                "breakeven_applied": False,
                "sltp_modifications": 0,
                "exit_reason": "manual",
                "commission_total": 0.0,
                "slippage_total": 0.0,
                "swap_total": 0.0,
                "total_costs": 0.0,
                "gross_pnl": 1.0,
            }
        ]
    )
    eq = pd.DataFrame(
        [
            {"time": _ts(0), "balance": 1000.0, "equity": 1000.0},
            {"time": _ts(1), "balance": 1001.0, "equity": 1001.0},
        ]
    )
    report = _build_report(
        trades_df=trades,
        equity_curve_df=eq,
        cfg={},
        runtime_stats={
            "buy_rehab_reject_count": 12,
            "buy_rehab_reasons": {"BUY_REHAB_VOLUME_REQUIRED": 8, "BUY_REHAB_DISPLACEMENT_REQUIRED": 4},
        },
        run_meta={"initial_balance": 1000.0, "final_balance": 1001.0},
        temporal_validation={},
    )
    assert int(report.get("buy_rehab_reject_count", 0)) == 12
    reasons = report.get("buy_rehab_reasons", {})
    assert int(reasons.get("BUY_REHAB_VOLUME_REQUIRED", 0)) == 8
