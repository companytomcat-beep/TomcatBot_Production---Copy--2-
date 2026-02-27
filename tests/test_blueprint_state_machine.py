from core.strategy_blueprint.state_machine import (
    STATE_ARMED,
    STATE_EXECUTE_READY,
    STATE_NO_TRADE,
    STATE_OBSERVATION,
    evaluate_unified_state,
)


def test_state_machine_hard_veto_to_no_trade():
    st = evaluate_unified_state(
        hard_veto=True,
        avandra_score=95,
        avandra_status="SET-READY",
        itee_vetoed=False,
        ghost_sl=1.1,
        ghost_risk_status="OK",
        size_factor=1.0,
    )
    assert st == STATE_NO_TRADE


def test_state_machine_low_score_observation():
    st = evaluate_unified_state(
        hard_veto=False,
        avandra_score=65,
        avandra_status="OBSERVATION",
        itee_vetoed=False,
        ghost_sl=None,
        ghost_risk_status="OK",
        size_factor=1.0,
    )
    assert st == STATE_OBSERVATION


def test_state_machine_armed_without_ghost_sl():
    st = evaluate_unified_state(
        hard_veto=False,
        avandra_score=85,
        avandra_status="SET-READY",
        itee_vetoed=False,
        ghost_sl=None,
        ghost_risk_status="OK",
        size_factor=1.0,
    )
    assert st == STATE_ARMED


def test_state_machine_execute_ready_with_ghost_sl():
    st = evaluate_unified_state(
        hard_veto=False,
        avandra_score=85,
        avandra_status="SET-READY",
        itee_vetoed=False,
        ghost_sl=1.2345,
        ghost_risk_status="OK",
        size_factor=1.0,
    )
    assert st == STATE_EXECUTE_READY


def test_state_machine_execute_ready_when_reduced_risk():
    st = evaluate_unified_state(
        hard_veto=False,
        avandra_score=85,
        avandra_status="SET-READY",
        itee_vetoed=False,
        ghost_sl=1.2345,
        ghost_risk_status="WARNING_HIGH_EXPOSURE",
        size_factor=0.5,
    )
    assert st == STATE_EXECUTE_READY
