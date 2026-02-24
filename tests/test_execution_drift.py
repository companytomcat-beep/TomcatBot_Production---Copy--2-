from core.execution_drift import update_execution_drift


def test_execution_drift_disabled():
    cfg = {"execution": {"execution_drift_monitor_enabled": False}}
    out = update_execution_drift(
        cfg,
        state={},
        symbol="EURUSD",
        direction="BUY",
        signal_entry=1.1000,
        fill_price=1.1001,
        sl=1.0990,
        tp=1.1020,
        point=0.0001,
        tick_size=0.0001,
    )
    assert out["enabled"] is False


def test_execution_drift_wrong_side_breach():
    cfg = {
        "execution": {
            "execution_drift_monitor_enabled": True,
            "execution_drift_window_trades": 10,
            "execution_drift_max_fill_slippage_points": 1000.0,
            "execution_drift_max_wrong_side_rate": 0.2,
            "execution_drift_force_shadow_on_breach": False,
        }
    }
    state = {}
    out = update_execution_drift(
        cfg,
        state=state,
        symbol="EURUSD",
        direction="BUY",
        signal_entry=1.1000,
        fill_price=1.1001,
        sl=1.1010,
        tp=1.0990,
        point=0.0001,
        tick_size=0.0001,
    )
    assert out["enabled"] is True
    assert out["breach"] is True
    assert "WRONG_SIDE_RATE_HIGH" in out["reason"]


def test_execution_drift_force_shadow_on_breach():
    cfg = {
        "execution": {
            "execution_drift_monitor_enabled": True,
            "execution_drift_window_trades": 10,
            "execution_drift_max_fill_slippage_points": 1.0,
            "execution_drift_max_wrong_side_rate": 1.0,
            "execution_drift_force_shadow_on_breach": True,
        }
    }
    state = {}
    out = update_execution_drift(
        cfg,
        state=state,
        symbol="XAUUSD",
        direction="SELL",
        signal_entry=2000.0,
        fill_price=2005.0,
        sl=2010.0,
        tp=1990.0,
        point=0.1,
        tick_size=0.1,
    )
    assert out["breach"] is True
    assert out["force_shadow"] is True
