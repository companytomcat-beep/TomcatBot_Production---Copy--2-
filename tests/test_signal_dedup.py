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
        mtf_enabled=True,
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
        mtf_enabled=True,
        enabled=True,
    )
    assert reason_move == INVALIDATION_REASON_MOVE_AWAY
