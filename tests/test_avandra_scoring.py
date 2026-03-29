from __future__ import annotations

from core.avandra_v9.engine import _effective_ready_floors, score_components


def test_scoring_weight_sum_with_eqh_bonus_component():
    out = score_components(
        killzone="PRE_NY",
        h4_zone="DISCOUNT",
        side="BUY",
        displacement_valid=True,
        displacement_vol_mult=3.0,
        sweep_points=24.0,  # 20 + 20% EQH/EQL bonus
        delta_flip="CONFIRMED",
        mtf_confluence_points=0.0,
    )
    assert out["killzone_points"] == 15.0
    assert out["bias_points"] == 20.0
    assert out["displacement_points"] == 25.0
    assert out["delta_points"] == 10.0
    assert out["sweep_points"] == 24.0
    assert out["score"] == 94.0
    assert out["confidence"] == 94


def test_scoring_caps_at_100():
    out = score_components(
        killzone="PRE_NY",
        h4_zone="PREMIUM",
        side="SELL",
        displacement_valid=True,
        displacement_vol_mult=3.0,
        sweep_points=24.0,
        delta_flip="CONFIRMED",
        mtf_confluence_points=10.0,
    )
    assert out["score_raw"] > 100.0
    assert out["score"] == 100.0
    assert out["confidence"] == 100


def test_scoring_adds_continuation_bias_when_direction_hint_and_trends_align():
    out = score_components(
        killzone="NONE",
        h4_zone="PREMIUM",
        side="BUY",
        displacement_valid=True,
        displacement_vol_mult=1.6,
        sweep_points=20.0,
        delta_flip="NO",
        mtf_confluence_points=5.0,
        direction_hint="BUY",
        h4_trend_label="BULLISH",
        h1_trend_label="BULLISH",
    )
    assert out["bias_points"] == 23.0
    assert out["setup_family"] == "CONTINUATION_STRONG"
    assert out["score"] == 73.0


def test_effective_ready_floors_relax_for_strong_continuation_alignment():
    ready, plus = _effective_ready_floors(
        set_ready_floor=70,
        a_plus_floor=90,
        side="BUY",
        direction_hint="BUY",
        h4_zone="PREMIUM",
        h4_trend_label="BULLISH",
        h1_trend_label="BULLISH",
    )
    assert ready == 60
    assert plus == 82
