import pytest

from datetime import datetime, timezone

from backtest.run_backtest import BacktestBroker


def test_backtest_broker_applies_commission_slippage_swap_costs():
    symbol = "EURUSD"
    broker = BacktestBroker(
        symbol_info={
            symbol: {
                "tick_value": 10.0,
                "tick_size": 0.0001,
                "point": 0.0001,
            }
        },
        initial_balance=10000.0,
        cost_cfg={
            "commission_per_lot_per_side": 7.0,
            "slippage_points": 2.0,
            "swap_per_lot_per_day_buy": 3.0,
            "swap_per_lot_per_day_sell": 3.0,
        },
    )
    entry_time = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    open_res = broker.open_trade(
        symbol=symbol,
        side="BUY",
        entry_price=1.2000,
        volume=1.0,
        sl=1.1900,
        tp=1.2100,
        signal_time=entry_time,
        entry_time=entry_time,
        risk_percent=1.0,
        confidence=0.9,
        source_bar_index=100,
    )
    assert open_res.get("success") is True
    # Entry costs = commission(7) + slippage(2 points * 10$ per point) = 27
    assert broker.balance == 9973.0

    close_res = broker.close_position(
        position_ticket=int(open_res["ticket"]),
        symbol=symbol,
        price=1.2010,
        close_time=datetime(2026, 1, 3, 0, 0, tzinfo=timezone.utc),
        reason="tp_hit",
        close_bar_index=120,
    )
    assert close_res.get("success") is True
    closed = broker.closed_trades[-1]
    # Gross = 10 pips * 10$ = 100
    assert closed["gross_pnl"] == pytest.approx(100.0, rel=1e-9, abs=1e-9)
    # Total costs = entry(27) + close commission(7) + close slippage(20) + swap(6) = 60
    assert closed["total_costs"] == pytest.approx(60.0, rel=1e-9, abs=1e-9)
    assert closed["commission_total"] == pytest.approx(14.0, rel=1e-9, abs=1e-9)
    assert closed["slippage_total"] == pytest.approx(40.0, rel=1e-9, abs=1e-9)
    assert closed["swap_total"] == pytest.approx(6.0, rel=1e-9, abs=1e-9)
    assert closed["net_pnl"] == pytest.approx(40.0, rel=1e-9, abs=1e-9)
    assert broker.balance == pytest.approx(10040.0, rel=1e-9, abs=1e-9)
