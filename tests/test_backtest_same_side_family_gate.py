from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

from backtest import run_backtest as rb


def test_make_setup_family_key_splits_distinct_entry_buckets():
    family_a = rb._make_setup_family_key(
        symbol="USDJPY",
        side="SELL",
        setup_type="BLUEPRINT",
        entry_price=155.00,
        atr_value=1.0,
        bucket_atr_mult=0.25,
    )
    family_b = rb._make_setup_family_key(
        symbol="USDJPY",
        side="SELL",
        setup_type="BLUEPRINT",
        entry_price=155.40,
        atr_value=1.0,
        bucket_atr_mult=0.25,
    )

    assert family_a == "USDJPY|SELL|BLUEPRINT|620"
    assert family_b == "USDJPY|SELL|BLUEPRINT|621"
    assert family_a != family_b


def test_position_matches_setup_family_uses_family_key_when_present():
    position = {
        "setup_family_key": "USDJPY|SELL|BLUEPRINT|4",
        "signal_key": "USDJPY|SELL|M15|BLUEPRINT|7",
        "setup_type": "BLUEPRINT",
        "setup_level_bucket": 7,
    }

    assert rb._position_matches_setup_family(
        position,
        setup_family_key="USDJPY|SELL|BLUEPRINT|4",
        signal_key="USDJPY|SELL|M15|OTHER|1",
        setup_type="OTHER",
        setup_level_bucket=1,
    ) is True
    assert rb._position_matches_setup_family(
        position,
        setup_family_key="USDJPY|SELL|BLUEPRINT|5",
        signal_key="USDJPY|SELL|M15|BLUEPRINT|7",
        setup_type="BLUEPRINT",
        setup_level_bucket=7,
    ) is False


def test_position_matches_setup_family_uses_signal_key_when_family_key_missing():
    position = {
        "signal_key": "USDJPY|SELL|M15|BLUEPRINT|7",
        "setup_type": "BLUEPRINT",
        "setup_level_bucket": 7,
    }

    assert rb._position_matches_setup_family(
        position,
        setup_family_key="",
        signal_key="USDJPY|SELL|M15|BLUEPRINT|7",
        setup_type="OTHER",
        setup_level_bucket=1,
    ) is True
    assert rb._position_matches_setup_family(
        position,
        setup_family_key="",
        signal_key="USDJPY|SELL|M15|BLUEPRINT|8",
        setup_type="BLUEPRINT",
        setup_level_bucket=7,
    ) is False


def test_position_matches_setup_family_falls_back_to_type_and_bucket():
    position = {
        "setup_type": "BLUEPRINT",
        "setup_level_bucket": 12,
    }

    assert rb._position_matches_setup_family(
        position,
        setup_family_key="",
        signal_key="",
        setup_type="blueprint",
        setup_level_bucket=12,
    ) is True
    assert rb._position_matches_setup_family(
        position,
        setup_family_key="",
        signal_key="",
        setup_type="blueprint",
        setup_level_bucket=9,
    ) is False


def test_open_trade_persists_setup_family_metadata():
    broker = rb.BacktestBroker(symbol_info={}, initial_balance=1000.0)
    now = datetime(2026, 2, 1, tzinfo=timezone.utc)

    res = broker.open_trade(
        symbol="USDJPY",
        side="SELL",
        entry_price=155.0,
        volume=0.1,
        sl=156.0,
        tp=153.0,
        signal_time=now,
        entry_time=now,
        risk_percent=0.5,
        confidence=79.0,
        source_bar_index=100,
        signal_key="USDJPY|SELL|M15|BLUEPRINT|4",
        setup_family_key="USDJPY|SELL|BLUEPRINT|4",
        setup_type="BLUEPRINT",
        setup_level_bucket=4,
    )

    assert res["success"] is True
    position = res["position"]
    assert position["signal_key"] == "USDJPY|SELL|M15|BLUEPRINT|4"
    assert position["setup_family_key"] == "USDJPY|SELL|BLUEPRINT|4"
    assert position["setup_type"] == "BLUEPRINT"
    assert position["setup_level_bucket"] == 4


def test_resolve_signal_setup_family_key_prefers_explicit_signal_key():
    sig = SimpleNamespace(setup_family_key="USDJPY|BUY|BLUEPRINT|M15|OB_FVG|156.455000|156.455000|DISCOUNT|ASIA|D1_RANGE|CHOPPY_WAIT")
    family = rb._resolve_signal_setup_family_key(
        sig,
        symbol="USDJPY",
        side="BUY",
        setup_type="BLUEPRINT",
        entry_price=156.63,
        atr_value=0.15,
        bucket_atr_mult=0.25,
    )

    assert family == "USDJPY|BUY|BLUEPRINT|M15|OB_FVG|156.455000|156.455000|DISCOUNT|ASIA|D1_RANGE|CHOPPY_WAIT"
