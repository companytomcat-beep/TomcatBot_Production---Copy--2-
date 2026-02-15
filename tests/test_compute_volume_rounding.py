import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.position_sizing import (
    MIN_VOLUME_EXCEEDS_RISK_CAP,
    ROUNDED_TO_MIN_VOLUME,
    MARGIN_INSUFFICIENT,
    SIZE_OK,
    SL_DISTANCE_ZERO,
    TICK_VALUE_ZERO,
    VOLUME_BELOW_MIN,
    VOLUME_STEP_ROUNDING_TO_ZERO,
    compute_volume,
)


def test_compute_volume_happy_path():
    ok, reason, vol = compute_volume(
        symbol="EURUSD",
        risk_pct=1.0,
        sl_distance=200.0,   # ticks
        tick_value=1.0,      # $ per tick per lot
        min_volume=0.01,
        max_volume=2.0,
        volume_step=0.01,
        free_margin=10000.0,
        account_balance=10000.0,
    )
    assert ok is True
    assert reason == SIZE_OK
    assert abs(vol - 0.5) < 1e-12


def test_compute_volume_reason_codes():
    ok, reason, _ = compute_volume(
        "EURUSD", 1.0, 100.0, 0.0, 0.01, 1.0, 0.01, 10000.0, 10000.0
    )
    assert ok is False and reason == TICK_VALUE_ZERO

    ok, reason, _ = compute_volume(
        "EURUSD", 1.0, 0.0, 1.0, 0.01, 1.0, 0.01, 10000.0, 10000.0
    )
    assert ok is False and reason == SL_DISTANCE_ZERO

    # raw volume below minimum lot
    ok, reason, _ = compute_volume(
        "EURUSD", 1.0, 5000.0, 1.0, 0.10, 1.0, 0.10, 10000.0, 10000.0
    )
    assert ok is False and reason == VOLUME_BELOW_MIN

    # flooring by volume_step rounds to zero
    ok, reason, _ = compute_volume(
        "EURUSD", 1.0, 10000.0, 1.0, None, 1.0, 0.10, 10000.0, 10000.0
    )
    assert ok is False and reason == VOLUME_STEP_ROUNDING_TO_ZERO

    # free margin check
    ok, reason, _ = compute_volume(
        "EURUSD", 1.0, 100.0, 1.0, 0.01, 1.0, 0.01, 10.0, 10000.0
    )
    assert ok is False and reason == MARGIN_INSUFFICIENT


def test_round_up_to_min_volume_allowed_under_cap():
    ok, reason, vol = compute_volume(
        symbol="XAUUSD",
        risk_pct=1.0,
        sl_distance=2500.0,  # target raw volume will be 0.04 for 10k balance
        tick_value=1.0,
        min_volume=0.10,
        max_volume=5.0,
        volume_step=0.01,
        free_margin=10000.0,
        account_balance=10000.0,
        min_volume_policy="ROUND_UP_WITH_CAP",
        max_risk_multiplier_when_rounding=3.0,  # allow up to 3x target risk
    )
    assert ok is True
    assert reason == ROUNDED_TO_MIN_VOLUME
    assert abs(vol - 0.10) < 1e-12


def test_round_up_rejected_when_exceeds_risk_cap():
    ok, reason, vol = compute_volume(
        symbol="XAUUSD",
        risk_pct=1.0,
        sl_distance=2500.0,  # raw volume 0.04
        tick_value=1.0,
        min_volume=0.10,
        max_volume=5.0,
        volume_step=0.01,
        free_margin=10000.0,
        account_balance=10000.0,
        min_volume_policy="ROUND_UP_WITH_CAP",
        max_risk_multiplier_when_rounding=1.2,  # 0.10 implies 2.5x risk -> reject
    )
    assert ok is False
    assert reason == MIN_VOLUME_EXCEEDS_RISK_CAP
    assert vol is None


def test_default_policy_still_rejects_below_min():
    ok, reason, vol = compute_volume(
        symbol="XAUUSD",
        risk_pct=1.0,
        sl_distance=2500.0,
        tick_value=1.0,
        min_volume=0.10,
        max_volume=5.0,
        volume_step=0.01,
        free_margin=10000.0,
        account_balance=10000.0,
    )
    assert ok is False
    assert reason == VOLUME_BELOW_MIN
    assert vol is None
