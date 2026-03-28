from datetime import datetime, timezone

import pytest
import pandas as pd

from backtest.run_backtest import BacktestBroker


SYMBOL = "EURUSD"


def _base_symbol_info(spread_price: float = 0.0002):
    return {
        SYMBOL: {
            "tick_value": 10.0,
            "tick_size": 0.0001,
            "point": 0.0001,
            "volume_min": 0.01,
            "volume_step": 0.01,
            "volume_max": 100.0,
            "spread_price": spread_price,
            "spread_points": spread_price / 0.0001,
        }
    }


def _open_buy(broker: BacktestBroker) -> str:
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
        confidence=0.8,
        source_bar_index=1,
    )
    assert res.get("success") is True
    return str(res["ticket"])


def test_open_trade_tracks_fill_bar_index_separately_from_signal_bar_index():
    broker = BacktestBroker(symbol_info=_base_symbol_info(), initial_balance=10000.0)
    t0 = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    res = broker.open_trade(
        symbol=SYMBOL,
        side="SELL",
        entry_price=1.2000,
        volume=0.10,
        sl=1.2010,
        tp=1.1980,
        signal_time=t0,
        entry_time=t0,
        risk_percent=1.0,
        confidence=0.8,
        source_bar_index=10,
        entry_bar_index=11,
    )
    assert res.get("success") is True
    pos = broker.open_positions[str(res["ticket"])]
    assert pos["signal_bar_index"] == 10
    assert pos["entry_bar_index"] == 11


def test_entry_fill_price_uses_bid_ask_offsets_when_enabled():
    broker = BacktestBroker(symbol_info=_base_symbol_info(), initial_balance=10000.0)
    assert broker.compute_entry_fill_price(SYMBOL, "BUY", 1.2000) == pytest.approx(1.2001)
    assert broker.compute_entry_fill_price(SYMBOL, "SELL", 1.2000) == pytest.approx(1.1999)

    broker_mid = BacktestBroker(
        symbol_info=_base_symbol_info(),
        initial_balance=10000.0,
        simulate_bid_ask_fills=False,
    )
    assert broker_mid.compute_entry_fill_price(SYMBOL, "BUY", 1.2000) == pytest.approx(1.2000)
    assert broker_mid.compute_entry_fill_price(SYMBOL, "SELL", 1.2000) == pytest.approx(1.2000)


def test_gap_open_closes_buy_at_open_exec_price_not_level():
    broker = BacktestBroker(symbol_info=_base_symbol_info(), initial_balance=10000.0, gap_exit_at_open=True)
    _open_buy(broker)
    bar = pd.Series({"open": 1.1985, "high": 1.1990, "low": 1.1980, "close": 1.1988})
    broker.process_bar(
        symbol=SYMBOL,
        bar=bar,
        bar_time=datetime(2026, 1, 1, 0, 15, tzinfo=timezone.utc),
        bar_index=2,
    )
    assert len(broker.closed_trades) == 1
    tr = broker.closed_trades[0]
    assert tr["exit_reason"] == "stop_loss_gap_open"
    # BUY close executes on bid approximation (mid - half spread).
    assert tr["exit_price"] == pytest.approx(1.1984)
    assert broker.gap_exit_stop_loss_count == 1


def test_spread_aware_triggers_prevent_false_tp_touch_for_buy():
    broker = BacktestBroker(
        symbol_info=_base_symbol_info(),
        initial_balance=10000.0,
        spread_aware_stop_triggers=True,
    )
    _open_buy(broker)
    bar = pd.Series({"open": 1.2000, "high": 1.2010, "low": 1.1992, "close": 1.2008})
    broker.process_bar(
        symbol=SYMBOL,
        bar=bar,
        bar_time=datetime(2026, 1, 1, 0, 15, tzinfo=timezone.utc),
        bar_index=2,
    )
    assert len(broker.closed_trades) == 0
    assert len(broker.open_positions) == 1

    broker_no_spread_gate = BacktestBroker(
        symbol_info=_base_symbol_info(),
        initial_balance=10000.0,
        spread_aware_stop_triggers=False,
    )
    _open_buy(broker_no_spread_gate)
    broker_no_spread_gate.process_bar(
        symbol=SYMBOL,
        bar=bar,
        bar_time=datetime(2026, 1, 1, 0, 15, tzinfo=timezone.utc),
        bar_index=2,
    )
    assert len(broker_no_spread_gate.closed_trades) == 1
    assert broker_no_spread_gate.closed_trades[0]["exit_reason"] == "take_profit"


def test_backtest_spread_override_points_are_used_for_fill():
    info = _base_symbol_info(spread_price=0.0002)
    broker = BacktestBroker(
        symbol_info=info,
        initial_balance=10000.0,
        spread_points_default=4.0,  # 4 points on 5-digit FX => 0.0004 total spread
    )
    assert broker.compute_entry_fill_price(SYMBOL, "BUY", 1.2000) == pytest.approx(1.2002)
    assert broker.compute_entry_fill_price(SYMBOL, "SELL", 1.2000) == pytest.approx(1.1998)

    broker_sym_override = BacktestBroker(
        symbol_info=info,
        initial_balance=10000.0,
        spread_points_default=4.0,
        spread_points_by_symbol={SYMBOL: 10.0},
    )
    # Symbol override has priority: 10 points => 0.0010 spread => half=0.0005
    assert broker_sym_override.compute_entry_fill_price(SYMBOL, "BUY", 1.2000) == pytest.approx(1.2005)


def test_live_snapshot_spread_is_ignored_without_backtest_override():
    info = _base_symbol_info(spread_price=0.0004)
    info[SYMBOL]["spread_source"] = "live_snapshot"

    broker = BacktestBroker(
        symbol_info=info,
        initial_balance=10000.0,
    )

    spread_meta = broker.get_backtest_spread_inputs(SYMBOL)
    assert spread_meta["spread_source"] == "ignored_live_snapshot"
    assert broker.compute_entry_fill_price(SYMBOL, "BUY", 1.2000) == pytest.approx(1.2000)
    assert broker.compute_entry_fill_price(SYMBOL, "SELL", 1.2000) == pytest.approx(1.2000)


def test_backtest_spread_override_wins_over_live_snapshot_spread():
    info = _base_symbol_info(spread_price=0.0004)
    info[SYMBOL]["spread_source"] = "live_snapshot"

    broker = BacktestBroker(
        symbol_info=info,
        initial_balance=10000.0,
        spread_points_by_symbol={SYMBOL: 10.0},
    )

    spread_meta = broker.get_backtest_spread_inputs(SYMBOL)
    assert spread_meta["spread_source"] == "backtest_symbol_override"
    assert broker.compute_entry_fill_price(SYMBOL, "BUY", 1.2000) == pytest.approx(1.2005)
    assert broker.compute_entry_fill_price(SYMBOL, "SELL", 1.2000) == pytest.approx(1.1995)
