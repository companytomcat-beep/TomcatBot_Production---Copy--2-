from __future__ import annotations

from core.wall_hunter import engine
from core.wall_hunter.models import Candle, LiquidityLevel, StructureEvent


def _event(
    index: int,
    *,
    direction: str,
    confirmed: bool,
    ev_type: str = "BOS",
) -> StructureEvent:
    return StructureEvent(
        index=index,
        timestamp=1_700_000_000 + index * 14_400,
        type=ev_type,
        direction=direction,
        broken_pivot_index=max(0, index - 1),
        broken_pivot_price=150.0,
        close=150.0,
        buffer=0.1,
        valid=True,
        reason="VOLUME_CONFIRMED" if confirmed else "LOW_VOLUME_CONFIRMATION",
        institutional_confirmed=confirmed,
        volume=100.0,
        sma_vol20=80.0,
    )


def test_effective_last_confirmed_direction_keeps_confirmed_bias_when_recent_pressure_has_no_confirmed_support():
    events = [
        _event(10, direction="BEAR", confirmed=True),
        _event(38, direction="BULL", confirmed=False, ev_type="CHoCH"),
        _event(39, direction="BULL", confirmed=False, ev_type="CHoCH"),
    ]
    effective, meta = engine._effective_last_confirmed_direction(
        events,
        current_index=40,
        max_confirmed_age_bars=24,
        recent_opposite_lookback_bars=12,
        min_recent_opposite_events=1,
    )
    assert effective == "DOWN"
    assert meta["last_confirmed_direction_raw"] == "DOWN"
    assert meta["last_confirmed_direction_effective"] == "DOWN"
    assert meta["effective_direction_source"] == "STALE_CONFIRMED"
    assert meta["last_confirmed_direction_age_bars"] == 30
    assert meta["recent_opposite_events_after_last_confirmed"] == 2
    assert meta["direction_stale"] is True
    assert meta["recent_pressure_direction"] == "UP"
    assert meta["recent_pressure_bull_confirmed_count"] == 0


def test_effective_last_confirmed_direction_uses_latest_confirmed_event_when_recent_opposite_is_confirmed():
    events = [
        _event(10, direction="BEAR", confirmed=True),
        _event(38, direction="BULL", confirmed=True, ev_type="CHoCH"),
        _event(39, direction="BULL", confirmed=False, ev_type="CHoCH"),
    ]
    effective, meta = engine._effective_last_confirmed_direction(
        events,
        current_index=40,
        max_confirmed_age_bars=24,
        recent_opposite_lookback_bars=12,
        min_recent_opposite_events=1,
    )
    assert effective == "UP"
    assert meta["last_confirmed_direction_raw"] == "UP"
    assert meta["last_confirmed_direction_effective"] == "UP"
    assert meta["effective_direction_source"] == "CONFIRMED"
    assert meta["direction_stale"] is False


def test_effective_last_confirmed_direction_keeps_bias_when_no_recent_contradiction():
    events = [
        _event(10, direction="BEAR", confirmed=True),
        _event(20, direction="BULL", confirmed=False, ev_type="CHoCH"),
        _event(25, direction="BEAR", confirmed=False, ev_type="BOS"),
    ]
    effective, meta = engine._effective_last_confirmed_direction(
        events,
        current_index=40,
        max_confirmed_age_bars=24,
        recent_opposite_lookback_bars=12,
        min_recent_opposite_events=1,
    )
    assert effective == "DOWN"
    assert meta["direction_stale"] is False


def test_effective_last_confirmed_direction_keeps_confirmed_bias_when_recent_pressure_is_mixed():
    events = [
        _event(10, direction="BEAR", confirmed=True),
        _event(38, direction="BULL", confirmed=False, ev_type="CHoCH"),
        _event(39, direction="BEAR", confirmed=False, ev_type="BOS"),
    ]
    effective, meta = engine._effective_last_confirmed_direction(
        events,
        current_index=40,
        max_confirmed_age_bars=24,
        recent_opposite_lookback_bars=12,
        min_recent_opposite_events=1,
    )
    assert effective == "DOWN"
    assert meta["effective_direction_source"] == "STALE_CONFIRMED"
    assert meta["direction_stale"] is True


def test_analyze_4h_context_keeps_confirmed_path_when_recent_pressure_is_unconfirmed(monkeypatch):
    candles = [
        Candle(
            timestamp=1_700_000_000 + i * 14_400,
            open=150.0 + i * 0.01,
            high=150.5 + i * 0.01,
            low=149.5 + i * 0.01,
            close=150.1 + i * 0.01,
            volume=100.0,
        )
        for i in range(60)
    ]
    liquidity = [
        LiquidityLevel(price=152.0, type="BSL", score=12.0, touches=3, age_in_candles=10, pivot_index=11),
        LiquidityLevel(price=149.0, type="SSL", score=10.0, touches=2, age_in_candles=15, pivot_index=9),
    ]
    structure_events = [
        _event(10, direction="BEAR", confirmed=True),
        _event(52, direction="BULL", confirmed=False, ev_type="CHoCH"),
        _event(58, direction="BULL", confirmed=False, ev_type="CHoCH"),
    ]

    monkeypatch.setattr(engine, "atr14", lambda *args, **kwargs: [1.0] * len(candles))
    monkeypatch.setattr(engine, "sma_volume20", lambda *args, **kwargs: [100.0] * len(candles))
    monkeypatch.setattr(engine, "detect_pivots_n3", lambda *args, **kwargs: [])
    monkeypatch.setattr(engine, "build_liquidity_levels", lambda *args, **kwargs: liquidity)
    monkeypatch.setattr(engine, "detect_structure_events", lambda *args, **kwargs: (structure_events, "DOWN"))
    monkeypatch.setattr(engine, "build_ob_fvg_state", lambda *args, **kwargs: ([], []))
    monkeypatch.setattr(engine, "detect_sweeps", lambda *args, **kwargs: [])

    result = engine.analyze_4h_context(
        candles,
        symbol="USDJPY",
        pip_size=0.01,
        max_confirmed_direction_age_bars=24,
        recent_opposite_lookback_bars=12,
        min_recent_opposite_events=1,
    )

    assert result.meta["last_confirmed_direction_raw"] == "DOWN"
    assert result.meta["last_confirmed_direction_effective"] == "DOWN"
    assert result.meta["effective_direction_source"] == "STALE_CONFIRMED"
    assert result.meta["direction_stale"] is True
    assert result.projected_path.projected_path == "BEARISH_CONTINUATION_TO_SELL_SIDE_LIQUIDITY"
    assert result.projected_path.target_level == 149.0


def test_effective_last_confirmed_direction_uses_recent_pressure_when_bias_is_very_stale():
    events = [
        _event(10, direction="BEAR", confirmed=True),
        _event(140, direction="BULL", confirmed=False, ev_type="CHoCH"),
        _event(141, direction="BULL", confirmed=False, ev_type="CHoCH"),
        _event(142, direction="BEAR", confirmed=False, ev_type="BOS"),
    ]
    effective, meta = engine._effective_last_confirmed_direction(
        events,
        current_index=142,
        max_confirmed_age_bars=24,
        recent_opposite_lookback_bars=36,
        min_recent_opposite_events=1,
    )
    assert effective == "UP"
    assert meta["effective_direction_source"] == "RECENT_PRESSURE"
    assert meta["direction_stale"] is True
    assert meta["recent_pressure_direction"] == "UP"


def test_analyze_4h_context_uses_recent_pressure_path_when_bias_is_very_stale(monkeypatch):
    candles = [
        Candle(
            timestamp=1_700_000_000 + i * 14_400,
            open=150.0 + i * 0.01,
            high=150.5 + i * 0.01,
            low=149.5 + i * 0.01,
            close=150.1 + i * 0.01,
            volume=100.0,
        )
        for i in range(160)
    ]
    liquidity = [
        LiquidityLevel(price=152.0, type="BSL", score=12.0, touches=3, age_in_candles=10, pivot_index=11),
        LiquidityLevel(price=149.0, type="SSL", score=10.0, touches=2, age_in_candles=15, pivot_index=9),
    ]
    structure_events = [
        _event(10, direction="BEAR", confirmed=True),
        _event(150, direction="BULL", confirmed=False, ev_type="CHoCH"),
        _event(151, direction="BULL", confirmed=False, ev_type="CHoCH"),
        _event(152, direction="BEAR", confirmed=False, ev_type="BOS"),
    ]

    monkeypatch.setattr(engine, "atr14", lambda *args, **kwargs: [1.0] * len(candles))
    monkeypatch.setattr(engine, "sma_volume20", lambda *args, **kwargs: [100.0] * len(candles))
    monkeypatch.setattr(engine, "detect_pivots_n3", lambda *args, **kwargs: [])
    monkeypatch.setattr(engine, "build_liquidity_levels", lambda *args, **kwargs: liquidity)
    monkeypatch.setattr(engine, "detect_structure_events", lambda *args, **kwargs: (structure_events, "DOWN"))
    monkeypatch.setattr(engine, "build_ob_fvg_state", lambda *args, **kwargs: ([], []))
    monkeypatch.setattr(engine, "detect_sweeps", lambda *args, **kwargs: [])

    result = engine.analyze_4h_context(
        candles,
        symbol="USDJPY",
        pip_size=0.01,
        max_confirmed_direction_age_bars=24,
        recent_opposite_lookback_bars=36,
        min_recent_opposite_events=1,
    )

    assert result.meta["last_confirmed_direction_raw"] == "DOWN"
    assert result.meta["last_confirmed_direction_effective"] == "UP"
    assert result.meta["effective_direction_source"] == "RECENT_PRESSURE"
    assert result.projected_path.projected_path == "WEAK_BULLISH_PRESSURE_TO_BUY_SIDE_LIQUIDITY"
    assert result.projected_path.target_level == 152.0
