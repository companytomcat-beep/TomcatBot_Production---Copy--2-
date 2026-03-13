from datetime import datetime, timedelta, timezone

from backtest.run_backtest import BacktestBroker


def _mk_symbol_info() -> dict:
    return {
        "EURUSD": {
            "point": 0.0001,
            "tick_size": 0.0001,
            "tick_value": 10.0,
            "spread_points": 0.0,
            "spread_price": 0.0,
            "volume_min": 0.01,
            "volume_step": 0.01,
            "volume_max": 100.0,
        }
    }


def test_cost_model_applies_entry_and_exit_costs() -> None:
    broker = BacktestBroker(
        symbol_info=_mk_symbol_info(),
        initial_balance=1000.0,
        cost_cfg={
            "commission_per_lot_per_side": 3.0,
            "slippage_points": 2.0,
            "swap_per_lot_per_day_buy": 1.5,
            "swap_per_lot_per_day_sell": 0.5,
        },
        spread_points_default=0.0,
    )

    entry_time = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    opened = broker.open_trade(
        symbol="EURUSD",
        side="BUY",
        entry_price=1.1000,
        volume=0.5,
        sl=1.0950,
        tp=1.1100,
        signal_time=entry_time,
        entry_time=entry_time,
        risk_percent=1.0,
        confidence=80.0,
        source_bar_index=10,
    )
    assert opened["success"] is True

    # Entry costs:
    # commission: 3.0 * 0.5 = 1.5
    # slippage: 2 points * 10 USD/point/lot * 0.5 lot = 10
    # total entry cost = 11.5
    assert abs(broker.get_account_balance() - 988.5) < 1e-9

    ticket = int(opened["ticket"])
    close_time = entry_time + timedelta(days=2)
    closed = broker.close_position(
        position_ticket=ticket,
        symbol="EURUSD",
        price=1.1010,  # +10 points gross for BUY
        close_time=close_time,
        reason="manual_close",
        close_bar_index=20,
    )
    assert closed["success"] is True
    assert closed["partial"] is False

    # Gross move:
    # 10 points * 10 USD/point/lot * 0.5 lot = +50
    # Exit costs:
    # commission: 1.5
    # slippage: 10
    # swap: 1.5/day * 0.5 lot * 2 days = 1.5
    # net close pnl = 50 - 13 = 37
    # total balance = 1000 - 11.5 + 37 = 1025.5
    assert abs(broker.get_account_balance() - 1025.5) < 1e-9

    assert len(broker.closed_trades) == 1
    trade = broker.closed_trades[0]
    assert abs(float(trade["gross_pnl"]) - 50.0) < 1e-9
    assert abs(float(trade["commission_total"]) - 3.0) < 1e-9
    assert abs(float(trade["slippage_total"]) - 20.0) < 1e-9
    assert abs(float(trade["swap_total"]) - 1.5) < 1e-9
    assert abs(float(trade["total_costs"]) - 24.5) < 1e-9
    assert abs(float(trade["net_pnl"]) - 25.5) < 1e-9


def test_cost_model_symbol_override_precedence() -> None:
    broker = BacktestBroker(
        symbol_info=_mk_symbol_info(),
        initial_balance=5000.0,
        cost_cfg={
            "commission_per_lot_per_side": 2.0,
            "commission_per_lot_per_side_by_symbol": {"EURUSD": 4.0},
            "slippage_points": 1.0,
            "slippage_points_by_symbol": {"EURUSD": 3.0},
        },
        spread_points_default=0.0,
    )
    # Per-symbol values must override defaults.
    assert abs(broker._commission_cost("EURUSD", 1.0) - 4.0) < 1e-9
    assert abs(broker._slippage_cost("EURUSD", 1.0) - 30.0) < 1e-9
