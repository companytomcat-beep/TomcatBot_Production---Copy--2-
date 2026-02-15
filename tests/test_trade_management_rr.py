import pandas as pd

from execution_layer.trade_guardian import manage_open_positions


def _mk_df(last_close: float, ts: str) -> pd.DataFrame:
    rows = [
        {"time": "2026-01-01T00:00:00Z", "open": 1.0000, "high": 1.0100, "low": 0.9900, "close": 1.0000},
        {"time": "2026-01-01T00:15:00Z", "open": 1.0000, "high": 1.0150, "low": 0.9950, "close": 1.0050},
        {"time": ts, "open": 1.0050, "high": last_close, "low": last_close, "close": last_close},
    ]
    df = pd.DataFrame(rows)
    df["time"] = pd.to_datetime(df["time"], utc=True)
    return df


def test_be_does_not_trigger_before_threshold(monkeypatch):
    monkeypatch.setattr("execution_layer.trade_guardian.identify_swings", lambda _df: [])
    df = _mk_df(last_close=1.0070, ts="2026-01-01T00:30:00Z")  # 0.7R
    positions = [{"symbol": "TEST", "type": "buy", "entry": 1.0, "sl": 0.99, "tp": 1.02, "position_ticket": 1}]

    out = manage_open_positions(
        positions,
        df,
        be_enabled=True,
        be_trigger_rr=0.8,
        be_offset_ticks=2,
        trailing_enabled=False,
        tick_size=0.0001,
    )

    assert out[0]["sl"] == 0.99


def test_be_triggers_after_threshold_with_offset(monkeypatch):
    monkeypatch.setattr("execution_layer.trade_guardian.identify_swings", lambda _df: [])
    df = _mk_df(last_close=1.0090, ts="2026-01-01T00:30:00Z")  # 0.9R
    positions = [{"symbol": "TEST", "type": "buy", "entry": 1.0, "sl": 0.99, "tp": 1.02, "position_ticket": 2}]

    out = manage_open_positions(
        positions,
        df,
        be_enabled=True,
        be_trigger_rr=0.8,
        be_offset_ticks=2,
        trailing_enabled=False,
        tick_size=0.0001,
    )

    assert round(float(out[0]["sl"]), 6) == round(1.0002, 6)


def test_trailing_does_not_activate_before_trailing_start_rr(monkeypatch):
    monkeypatch.setattr(
        "execution_layer.trade_guardian.identify_swings",
        lambda _df: [{"type": "low", "idx": 2, "price": 1.0050}],
    )
    df = _mk_df(last_close=1.0100, ts="2026-01-01T00:30:00Z")  # 1.0R
    positions = [{"symbol": "TEST", "type": "buy", "entry": 1.0, "sl": 0.99, "tp": 1.02, "position_ticket": 3}]

    out = manage_open_positions(
        positions,
        df,
        trail_atr_multiplier=0.0,
        be_enabled=False,
        trailing_enabled=True,
        trailing_start_rr=1.2,
        trailing_step_rr=0.3,
        tick_size=0.0001,
    )

    assert out[0]["sl"] == 0.99


def test_trailing_moves_forward_only_and_never_backward(monkeypatch):
    swings = [{"type": "low", "idx": 2, "price": 1.0150}]
    monkeypatch.setattr("execution_layer.trade_guardian.identify_swings", lambda _df: swings)
    pos = [{"symbol": "TEST", "type": "buy", "entry": 1.0, "sl": 0.99, "tp": 1.03, "position_ticket": 4}]

    df1 = _mk_df(last_close=1.0200, ts="2026-01-01T00:30:00Z")  # 2.0R
    out1 = manage_open_positions(
        pos,
        df1,
        trail_atr_multiplier=0.0,
        be_enabled=False,
        trailing_enabled=True,
        trailing_start_rr=1.2,
        trailing_step_rr=0.3,
    )
    sl_after_first = float(out1[0]["sl"])
    assert sl_after_first > 0.99

    # Next bar with a lower swing candidate should not move SL backward.
    swings[:] = [{"type": "low", "idx": 2, "price": 1.0100}]
    df2 = _mk_df(last_close=1.0300, ts="2026-01-01T00:45:00Z")
    out2 = manage_open_positions(
        out1,
        df2,
        trail_atr_multiplier=0.0,
        be_enabled=False,
        trailing_enabled=True,
        trailing_start_rr=1.2,
        trailing_step_rr=0.3,
    )
    assert float(out2[0]["sl"]) >= sl_after_first


def test_trailing_updates_at_most_once_per_bar(monkeypatch):
    monkeypatch.setattr(
        "execution_layer.trade_guardian.identify_swings",
        lambda _df: [{"type": "low", "idx": 2, "price": 1.0150}],
    )
    pos = [{"symbol": "TEST", "type": "buy", "entry": 1.0, "sl": 0.99, "tp": 1.03, "position_ticket": 5}]
    df = _mk_df(last_close=1.0200, ts="2026-01-01T00:30:00Z")

    out1 = manage_open_positions(
        pos,
        df,
        trail_atr_multiplier=0.0,
        be_enabled=False,
        trailing_enabled=True,
        trailing_start_rr=1.2,
        trailing_step_rr=0.3,
    )
    sl_once = float(out1[0]["sl"])

    # Same bar/time should not produce another trailing move.
    monkeypatch.setattr(
        "execution_layer.trade_guardian.identify_swings",
        lambda _df: [{"type": "low", "idx": 2, "price": 1.0200}],
    )
    out2 = manage_open_positions(
        out1,
        df,
        trail_atr_multiplier=0.0,
        be_enabled=False,
        trailing_enabled=True,
        trailing_start_rr=1.2,
        trailing_step_rr=0.3,
    )
    assert round(float(out2[0]["sl"]), 6) == round(sl_once, 6)
