import pandas as pd

from backtest.run_backtest import _build_report
from core.order_validation import SPREAD_TOO_HIGH, validate_levels


def test_validate_levels_rejects_spread_too_high():
    ok, reason, _, _ = validate_levels(
        symbol="EURUSD",
        direction="BUY",
        entry_price=1.1000,
        sl=1.0990,
        tp=1.1020,
        spread=0.0006,
        tick_size=0.0001,
        min_stop_distance=0.0002,
        freeze_level=0.0,
        max_spread=0.0003,
    )
    assert ok is False
    assert reason == SPREAD_TOO_HIGH


def test_backtest_report_includes_spread_reject_fields():
    report = _build_report(
        trades_df=pd.DataFrame(),
        equity_curve_df=pd.DataFrame(),
        cfg={},
        runtime_stats={
            "risk_percent": 1.0,
            "max_open_trades": 5,
            "spread_rejects_count": 7,
            "spread_rejects_by_symbol": {"EURUSD": 4, "XAUUSD": 3},
        },
        run_meta={"initial_balance": 10000.0, "final_balance": 10000.0},
    )
    assert int(report.get("spread_rejects_count", 0)) == 7
    hist = report.get("spread_rejects_by_symbol", {}) or {}
    assert int(hist.get("EURUSD", 0)) == 4
    assert int(hist.get("XAUUSD", 0)) == 3
