import pandas as pd

from execution_layer.trade_guardian import manage_open_positions
from execution_layer.time_management import _resolve_age_and_start_pos


class DummyEngine:
    def __init__(self):
        self.management_events = []
        self.close_calls = []
        self._context_time = pd.Timestamp("2026-01-01T00:00:00Z")

    def close_position(self, position_ticket, symbol, **kwargs):
        self.close_calls.append(
            {
                "ticket": position_ticket,
                "symbol": symbol,
                "kwargs": dict(kwargs),
            }
        )
        return {"success": True}


def _mk_df(
    closes,
    *,
    trend_states=None,
    entry_states=None,
    event_types=None,
    event_dirs=None,
):
    n = len(closes)
    ts = pd.date_range("2026-01-01T00:00:00Z", periods=n, freq="15min", tz="UTC")
    trend_states = trend_states or ["BULLISH"] * n
    entry_states = entry_states or ["BULLISH"] * n
    event_types = event_types or ["NONE"] * n
    event_dirs = event_dirs or ["NEUTRAL"] * n
    rows = []
    for i in range(n):
        c = float(closes[i])
        rows.append(
            {
                "time": ts[i],
                "open": c,
                "high": c + 0.0004,
                "low": c - 0.0004,
                "close": c,
                "trend_state": trend_states[i],
                "entry_structure_state": entry_states[i],
                "entry_structure_event_type": event_types[i],
                "entry_structure_event_direction": event_dirs[i],
            }
        )
    return pd.DataFrame(rows)


def _base_trade():
    return {
        "symbol": "EURUSD",
        "type": "buy",
        "entry": 1.0000,
        "sl": 0.9900,
        "tp": 1.0200,
        "position_ticket": 101,
        "entry_time": "2026-01-01T00:00:00Z",
    }


def _tm_cfg(**overrides):
    cfg = {
        "time_mgmt_enabled": True,
        "time_mgmt_entry_tf_only": True,
        "time_mgmt_grace_bars": 1,
        "time_mgmt_protection_bars": 2,
        "time_mgmt_hard_bars": 3,
        "time_mgmt_allow_loss_exit": False,
        "time_mgmt_max_loss_r_multiple": 0.2,
        "time_mgmt_min_progress_r": 0.2,
    }
    cfg.update(overrides)
    return cfg


def test_time_mgmt_no_time_only_loss_close_when_disallowed():
    engine = DummyEngine()
    df = _mk_df(
        [1.0000, 0.9980, 0.9970, 0.9960, 0.9950],
        trend_states=["BEARISH"] * 5,
        entry_states=["BEARISH"] * 5,
    )
    trade = _base_trade()

    out = manage_open_positions(
        [trade],
        df,
        be_enabled=False,
        trailing_enabled=False,
        engine=engine,
        time_mgmt_cfg=_tm_cfg(time_mgmt_allow_loss_exit=False),
        management_timeframe="M15",
        entry_timeframe="M15",
    )

    assert len(out) == 1
    assert len(engine.close_calls) == 0
    assert bool(out[0].get("_tm_time_invalid_but_protected_logged", False)) is True
    evt_types = [str(e.get("event_type")) for e in engine.management_events]
    assert "TIME_MGMT_EDGE_INVALID_PROTECTED" in evt_types


def test_time_mgmt_closes_edge_invalid_after_protection_when_non_negative():
    engine = DummyEngine()
    df = _mk_df(
        [1.0000, 1.0005, 1.0010, 1.0010],
        trend_states=["BEARISH"] * 4,
        entry_states=["BEARISH"] * 4,
    )
    trade = _base_trade()

    _ = manage_open_positions(
        [trade],
        df,
        be_enabled=False,
        trailing_enabled=False,
        engine=engine,
        time_mgmt_cfg=_tm_cfg(time_mgmt_hard_bars=8),
        management_timeframe="M15",
        entry_timeframe="M15",
    )

    assert len(engine.close_calls) == 1
    reason = str(engine.close_calls[0]["kwargs"].get("reason"))
    assert reason == "EDGE_INVALID_AFTER_TIME"
    close_events = [e for e in engine.management_events if str(e.get("event_type")) == "TIME_MGMT_CLOSE_EDGE_INVALID"]
    assert len(close_events) == 1
    assert str(close_events[0].get("reason_code")) == "EDGE_INVALID_AFTER_TIME"


def test_time_mgmt_closes_stalled_after_hard_limit_when_non_negative():
    engine = DummyEngine()
    df = _mk_df(
        [1.0000, 1.0002, 1.0003, 1.0004, 1.0005],
        trend_states=["BULLISH"] * 5,
        entry_states=["BULLISH"] * 5,
    )
    trade = _base_trade()

    _ = manage_open_positions(
        [trade],
        df,
        be_enabled=False,
        trailing_enabled=False,
        engine=engine,
        time_mgmt_cfg=_tm_cfg(),
        management_timeframe="M15",
        entry_timeframe="M15",
    )

    assert len(engine.close_calls) == 1
    reason = str(engine.close_calls[0]["kwargs"].get("reason"))
    assert reason == "STALLED_HARD_LIMIT"
    close_events = [e for e in engine.management_events if str(e.get("event_type")) == "TIME_MGMT_CLOSE_STALLED"]
    assert len(close_events) == 1
    assert str(close_events[0].get("reason_code")) == "STALLED_HARD_LIMIT"


def test_time_mgmt_small_loss_exit_only_when_enabled_and_within_cap():
    df = _mk_df(
        [1.0000, 0.9995, 0.9993, 0.9990],
        trend_states=["BEARISH"] * 4,
        entry_states=["BEARISH"] * 4,
    )
    trade = _base_trade()

    engine_off = DummyEngine()
    _ = manage_open_positions(
        [trade],
        df,
        be_enabled=False,
        trailing_enabled=False,
        engine=engine_off,
        time_mgmt_cfg=_tm_cfg(time_mgmt_allow_loss_exit=False),
        management_timeframe="M15",
        entry_timeframe="M15",
    )
    assert len(engine_off.close_calls) == 0

    engine_on = DummyEngine()
    _ = manage_open_positions(
        [trade],
        df,
        be_enabled=False,
        trailing_enabled=False,
        engine=engine_on,
        time_mgmt_cfg=_tm_cfg(time_mgmt_allow_loss_exit=True, time_mgmt_max_loss_r_multiple=0.2),
        management_timeframe="M15",
        entry_timeframe="M15",
    )
    assert len(engine_on.close_calls) == 1
    reason = str(engine_on.close_calls[0]["kwargs"].get("reason"))
    assert reason == "EDGE_INVALID_SMALL_LOSS_EXIT"
    evt = [e for e in engine_on.management_events if str(e.get("event_type")) == "TIME_MGMT_CLOSE_SMALL_LOSS"]
    assert len(evt) == 1
    assert str(evt[0].get("reason_code")) == "EDGE_INVALID_SMALL_LOSS_EXIT"
    assert "invalid_reasons" in evt[0]


def test_time_mgmt_age_uses_entry_bar_index_and_increments_by_bar():
    ts = pd.date_range("2026-01-01T00:00:00Z", periods=6, freq="15min", tz="UTC")
    df = pd.DataFrame(
        {
            "time": ts,
            "close": [1.0, 1.0001, 1.0002, 1.0003, 1.0004, 1.0005],
        },
        index=[300, 301, 302, 303, 304, 305],
    )
    trade = {
        "entry_bar_index": 304,
        "entry_time": "1999-01-01T00:00:00Z",
    }

    age0, start0 = _resolve_age_and_start_pos(trade, df.iloc[:5].copy())
    age1, start1 = _resolve_age_and_start_pos(trade, df.iloc[:6].copy())

    assert age0 == 0
    assert age1 == 1
    assert start0 == 4
    assert start1 == 4
