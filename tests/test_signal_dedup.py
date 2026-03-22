from types import SimpleNamespace

from core.signal_dedup import (
    DEDUP_REASON_COOLDOWN,
    INVALIDATION_REASON_MOVE_AWAY,
    INVALIDATION_REASON_OPPOSITE_TREND,
    apply_signal_dedup,
    get_setup_invalidation_reason,
)


def _sig(symbol="EURUSD", direction="buy", entry=1.1000, setup_type="LIQUIDITY_SWEEP", setup_level=1.0998):
    return SimpleNamespace(
        symbol=symbol,
        direction=direction,
        entry_price=entry,
        setup_type=setup_type,
        setup_level=setup_level,
    )


def test_signal_dedup_blocks_repeats_within_cooldown():
    state = {}
    signals = [_sig(), _sig()]
    accepted, blocked = apply_signal_dedup(
        signals,
        symbol="EURUSD",
        entry_tf="M15",
        current_bar_index=100,
        atr_value=0.0020,
        state=state,
        enabled=True,
        cooldown_bars=12,
        bucket_atr_mult=0.25,
    )
    assert len(accepted) == 1
    assert len(blocked) == 1
    assert blocked[0]["reason"] == DEDUP_REASON_COOLDOWN

    accepted2, blocked2 = apply_signal_dedup(
        [_sig()],
        symbol="EURUSD",
        entry_tf="M15",
        current_bar_index=105,
        atr_value=0.0020,
        state=state,
        enabled=True,
        cooldown_bars=12,
        bucket_atr_mult=0.25,
    )
    assert len(accepted2) == 0
    assert len(blocked2) == 1
    assert int(blocked2[0]["cooldown_remaining"]) > 0

    accepted3, blocked3 = apply_signal_dedup(
        [_sig()],
        symbol="EURUSD",
        entry_tf="M15",
        current_bar_index=112,
        atr_value=0.0020,
        state=state,
        enabled=True,
        cooldown_bars=12,
        bucket_atr_mult=0.25,
    )
    assert len(blocked3) == 0
    assert len(accepted3) == 1


def test_setup_invalidation_reasons_minimal():
    reason_trend = get_setup_invalidation_reason(
        direction="BUY",
        setup_entry=1.1000,
        current_price=1.1010,
        atr_value=0.0010,
        max_move_atr_mult=1.5,
        trend_state="BEARISH",
        enabled=True,
    )
    assert reason_trend == INVALIDATION_REASON_OPPOSITE_TREND

    reason_move = get_setup_invalidation_reason(
        direction="BUY",
        setup_entry=1.1000,
        current_price=1.1040,
        atr_value=0.0010,
        max_move_atr_mult=1.5,
        trend_state="BULLISH",
        enabled=True,
    )
    assert reason_move == INVALIDATION_REASON_MOVE_AWAY


def test_signal_dedup_uses_signal_id_when_present():
    state = {}
    sig1 = _sig(symbol="USDJPY", direction="sell", entry=157.10, setup_type="BLUEPRINT", setup_level=157.10)
    sig2 = _sig(symbol="USDJPY", direction="sell", entry=157.12, setup_type="BLUEPRINT", setup_level=157.12)
    sig3 = _sig(symbol="USDJPY", direction="sell", entry=157.15, setup_type="BLUEPRINT", setup_level=157.15)
    setattr(sig1, "signal_id", "bp-usdjpy-1-sell")
    setattr(sig2, "signal_id", "bp-usdjpy-2-sell")
    setattr(sig3, "signal_id", "bp-usdjpy-2-sell")

    accepted1, blocked1 = apply_signal_dedup(
        [sig1],
        symbol="USDJPY",
        entry_tf="M15",
        current_bar_index=100,
        atr_value=0.10,
        state=state,
        enabled=True,
        cooldown_bars=12,
        bucket_atr_mult=0.25,
    )
    assert len(accepted1) == 1
    assert len(blocked1) == 0

    accepted2, blocked2 = apply_signal_dedup(
        [sig2],
        symbol="USDJPY",
        entry_tf="M15",
        current_bar_index=101,
        atr_value=0.10,
        state=state,
        enabled=True,
        cooldown_bars=12,
        bucket_atr_mult=0.25,
    )
    assert len(accepted2) == 1
    assert len(blocked2) == 0

    accepted3, blocked3 = apply_signal_dedup(
        [sig3],
        symbol="USDJPY",
        entry_tf="M15",
        current_bar_index=102,
        atr_value=0.10,
        state=state,
        enabled=True,
        cooldown_bars=12,
        bucket_atr_mult=0.25,
    )
    assert len(accepted3) == 0
    assert len(blocked3) == 1
    assert blocked3[0]["reason"] == DEDUP_REASON_COOLDOWN


def test_signal_dedup_prefers_stable_rearm_key_over_signal_id():
    state = {}
    sig1 = _sig(symbol="USDJPY", direction="buy", entry=156.63, setup_type="BLUEPRINT", setup_level=156.63)
    sig2 = _sig(symbol="USDJPY", direction="buy", entry=156.44, setup_type="BLUEPRINT", setup_level=156.44)
    setattr(sig1, "signal_id", "bp-usdjpy-1-buy")
    setattr(sig2, "signal_id", "bp-usdjpy-2-buy")
    setattr(sig1, "rearm_key", "USDJPY|BUY|BLUEPRINT|M15|OB_FVG|156.455000|156.455000|DISCOUNT|ASIA|D1_RANGE|CHOPPY_WAIT")
    setattr(sig2, "rearm_key", "USDJPY|BUY|BLUEPRINT|M15|OB_FVG|156.455000|156.455000|DISCOUNT|ASIA|D1_RANGE|CHOPPY_WAIT")

    accepted1, blocked1 = apply_signal_dedup(
        [sig1],
        symbol="USDJPY",
        entry_tf="M15",
        current_bar_index=100,
        atr_value=0.10,
        state=state,
        enabled=True,
        cooldown_bars=12,
        bucket_atr_mult=0.25,
    )
    assert len(accepted1) == 1
    assert len(blocked1) == 0

    accepted2, blocked2 = apply_signal_dedup(
        [sig2],
        symbol="USDJPY",
        entry_tf="M15",
        current_bar_index=101,
        atr_value=0.10,
        state=state,
        enabled=True,
        cooldown_bars=12,
        bucket_atr_mult=0.25,
    )
    assert len(accepted2) == 0
    assert len(blocked2) == 1
    assert blocked2[0]["reason"] == DEDUP_REASON_COOLDOWN
