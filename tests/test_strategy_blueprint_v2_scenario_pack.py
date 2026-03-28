from __future__ import annotations

from core.strategy_blueprint_v2.scenario_pack import build_required_scenarios, generate_limited_variant


def test_required_scenario_pack_covers_expected_cases():
    scenarios = build_required_scenarios()
    required = {
        "healthy_bullish_trend_buy",
        "healthy_bearish_trend_sell",
        "valid_pullback_entry",
        "range_probe_entry",
        "itee_avandra_direction_conflict",
        "ghost_primary_m15",
        "ghost_fallback_h1",
        "ghost_fallback_h4",
        "ghost_data_error_blocks_trade",
        "wall_multi_target_projection",
        "avandra_sweep_without_displacement",
        "equilibrium_low_volume",
        "equilibrium_healthy_volume",
        "missing_delta_blocks_trade",
        "weekend_gap_data_guard",
    }
    assert required.issubset(set(scenarios.keys()))


def test_required_scenarios_evaluate_to_expected_outcomes():
    scenarios = build_required_scenarios()
    for name, scenario in scenarios.items():
        setup = scenario.evaluate(rr_floor=1.0)
        assert setup.status == scenario.expected_status, name
        if scenario.expected_side != "NONE":
            assert setup.side == scenario.expected_side, name
        if scenario.expected_sl_source:
            assert setup.sl_source == scenario.expected_sl_source, name
        if scenario.expected_tp_source:
            assert setup.tp_sources[0] == scenario.expected_tp_source, name
        for reason in list(scenario.expected_reasons or []):
            assert reason in list(setup.reasons or []), name


def test_limited_variant_can_force_non_executable_delta_case():
    base = build_required_scenarios()["healthy_bullish_trend_buy"]
    variant = generate_limited_variant(
        base,
        session_shift_hours=5,
        entry_zone_width_scale=0.8,
        stop_distance_scale=1.2,
        volume_factor=0.7,
        delta_sign=-1.0,
        sweep_intensity=0.9,
    )
    setup = variant.evaluate(rr_floor=1.0)
    assert variant.context.avandra.killzone == "LONDON"
    assert setup.status == "NO_TRADE"
    assert "NO_DELTA" in list(setup.reasons or [])
