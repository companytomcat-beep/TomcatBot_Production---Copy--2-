from datetime import datetime, timezone

import pandas as pd

from backtest.run_backtest import BacktestBroker


SYMBOL = "EURUSD"


def _broker(policy: str) -> BacktestBroker:
    return BacktestBroker(
        symbol_info={
            SYMBOL: {
                "tick_value": 10.0,
                "tick_size": 0.0001,
                "point": 0.0001,
                "volume_min": 0.01,
                "volume_step": 0.01,
                "volume_max": 100.0,
            }
        },
        initial_balance=10000.0,
        collision_policy=policy,
    )


def _open_buy_trade(broker: BacktestBroker) -> None:
    t0 = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    res = broker.open_trade(
        symbol=SYMBOL,
        side="BUY",
        entry_price=1.2000,
        volume=0.10,
        sl=1.1990,
        tp=1.2010,
        signal_time=t0,
        entry_time=t0,
        risk_percent=1.0,
        confidence=0.9,
        source_bar_index=1,
    )
    assert res.get("success") is True


def _process_collision_bar(broker: BacktestBroker, bar_open: float) -> None:
    bar = pd.Series(
        {
            "open": bar_open,
            "high": 1.2012,
            "low": 1.1988,
            "close": 1.2002,
        }
    )
    broker.process_bar(
        symbol=SYMBOL,
        bar=bar,
        bar_time=datetime(2026, 1, 1, 0, 15, tzinfo=timezone.utc),
        bar_index=2,
    )


def test_collision_policy_default_sl_first():
    broker = _broker("SL_FIRST")
    _open_buy_trade(broker)
    _process_collision_bar(broker, bar_open=1.2005)

    assert len(broker.closed_trades) == 1
    assert broker.closed_trades[0]["exit_reason"] == "sl_and_tp_hit_sl_first"
    assert broker.collision_resolved_to_sl == 1
    assert broker.collision_resolved_to_tp == 0


def test_collision_policy_tp_first():
    broker = _broker("TP_FIRST")
    _open_buy_trade(broker)
    _process_collision_bar(broker, bar_open=1.2005)

    assert len(broker.closed_trades) == 1
    assert broker.closed_trades[0]["exit_reason"] == "sl_and_tp_hit_tp_first"
    assert broker.collision_resolved_to_sl == 0
    assert broker.collision_resolved_to_tp == 1


def test_collision_policy_open_distance_prefers_nearest_level():
    broker = _broker("OPEN_DISTANCE")
    _open_buy_trade(broker)
    _process_collision_bar(broker, bar_open=1.2009)  # near TP

    assert len(broker.closed_trades) == 1
    assert broker.closed_trades[0]["exit_reason"] == "sl_and_tp_hit_open_distance_tp"
    assert broker.collision_resolved_to_tp == 1


def test_collision_policy_open_distance_ambiguous_falls_back_sl():
    broker = _broker("OPEN_DISTANCE")
    _open_buy_trade(broker)
    _process_collision_bar(broker, bar_open=1.2000)  # equal distance

    assert len(broker.closed_trades) == 1
    assert broker.closed_trades[0]["exit_reason"] == "sl_and_tp_hit_open_distance_ambiguous_sl_first"
    assert broker.collision_resolved_to_sl == 1
