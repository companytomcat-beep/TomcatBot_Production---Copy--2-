from core.strategy_blueprint.conflict_rules import apply_conflict_rules, compute_rr
from core.strategy_blueprint.contracts import (
    AvandraResultStub,
    GhostSLResultStub,
    ITEEResultStub,
)


def _itee(**kwargs):
    return ITEEResultStub(
        tes=kwargs.get("tes", 40.0),
        phase="X",
        labels={"D1": "UP", "H4": "UP", "H1": "UP"},
        data_error=kwargs.get("data_error", False),
        choppy=kwargs.get("choppy", False),
        uncertain_regime=kwargs.get("uncertain_regime", False),
    )


def _avandra(**kwargs):
    return AvandraResultStub(
        score=kwargs.get("score", 90),
        status=kwargs.get("status", "SET-READY"),
        side=kwargs.get("side", "BUY"),
        entry_zone=None,
        suggested_sl=1.0,
        tp=[2.0, 3.0, 4.0],
        killzone="LONDON",
        data_error=kwargs.get("data_error", False),
    )


def _ghost(**kwargs):
    return GhostSLResultStub(
        sl=kwargs.get("sl", 1.0),
        risk_pct=kwargs.get("risk_pct", 1.0),
        risk_status=kwargs.get("risk_status", "OK"),
        data_error=kwargs.get("data_error", False),
    )


def test_conflict_rules_hard_veto_data_error():
    d = apply_conflict_rules(
        itee=_itee(data_error=True),
        avandra=_avandra(),
        ghost=_ghost(),
        mode="conservative",
        min_size_factor=0.25,
    )
    assert d.hard_veto is True
    assert d.vetoes["data_error"] is True


def test_conflict_rules_soft_reductions_accumulate():
    d = apply_conflict_rules(
        itee=_itee(tes=60.0),
        avandra=_avandra(score=80, status="CONDITIONAL"),
        ghost=_ghost(risk_pct=1.0),
        mode="aggressive",
        min_size_factor=0.0,
    )
    # uncertain(0.5) * score_band(0.5) * conditional(0.5) = 0.125
    assert abs(d.size_factor - 0.125) < 1e-9
    assert d.vetoes["uncertain_regime"] is True
    assert d.vetoes["mtf_conflict"] is True
    assert d.hard_veto is False


def test_conflict_rules_high_exposure_conservative_veto():
    d = apply_conflict_rules(
        itee=_itee(),
        avandra=_avandra(score=95),
        ghost=_ghost(risk_pct=2.5, risk_status="WARNING_HIGH_EXPOSURE"),
        mode="conservative",
        min_size_factor=0.25,
    )
    assert d.vetoes["high_exposure"] is True
    assert d.hard_veto is True


def test_conflict_rules_high_exposure_aggressive_reduce():
    d = apply_conflict_rules(
        itee=_itee(),
        avandra=_avandra(score=95),
        ghost=_ghost(risk_pct=2.5, risk_status="WARNING_HIGH_EXPOSURE"),
        mode="aggressive",
        min_size_factor=0.25,
    )
    assert d.vetoes["high_exposure"] is True
    assert d.hard_veto is False
    assert abs(d.size_factor - 0.5) < 1e-9


def test_conflict_rules_min_size_factor_veto():
    d = apply_conflict_rules(
        itee=_itee(tes=60.0),
        avandra=_avandra(score=80, status="CONDITIONAL"),
        ghost=_ghost(risk_pct=1.0),
        mode="aggressive",
        min_size_factor=0.25,
    )
    assert d.hard_veto is True
    assert "VETO_SIZE_FACTOR_BELOW_MIN" in d.reasons


def test_compute_rr_buy_sell_and_invalid():
    assert abs(compute_rr("BUY", 100.0, 99.0, 102.0) - 2.0) < 1e-9
    assert abs(compute_rr("SELL", 100.0, 101.0, 98.0) - 2.0) < 1e-9
    assert compute_rr("BUY", 100.0, 100.0, 102.0) is None
