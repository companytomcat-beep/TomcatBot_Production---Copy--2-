from core.strategy_blueprint.contracts import (
    AvandraResultStub,
    Candle,
    DataBundle,
    DataBundleMeta,
    GhostSLResultStub,
    ITEEResultStub,
    WallHunterResultStub,
)
from core.strategy_blueprint.orchestrator import BlueprintRunners, run_blueprint


def _bundle():
    candles = []
    base = 1700000000
    for i in range(8):
        candles.append(
            Candle(
                ts_utc=base + (i * 900),
                open=1.0 + i * 0.001,
                high=1.1 + i * 0.001,
                low=0.9 + i * 0.001,
                close=1.05 + i * 0.001,
                volume=100 + i,
            )
        )
    return DataBundle(
        asset="EURUSD",
        timeframes={"M15": candles, "H1": candles[::4]},
        meta=DataBundleMeta(tick_size=0.0001, pip_size=0.0001, exclude_last_unclosed=True),
        entry_price=1.1111,
    )


def _cfg(enabled=True, avandra_enabled=True, ghost_enabled=True, wall_enabled=True, stage_trace_enabled=False):
    return {
        "strategy_blueprint": {
            "enabled": enabled,
            "shadow_mode": True,
            "dump_json": True,
            "dump_path": "backtest/output",
            "min_size_factor": 0.25,
            "mode": "conservative",
            "stage_trace_enabled": stage_trace_enabled,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": avandra_enabled},
            "ghost_sl": {"enabled": ghost_enabled},
            "wall_hunter": {"enabled": wall_enabled},
        },
    }


def test_orchestrator_disabled_returns_none():
    called = {"itee": 0}

    def run_itee(_):
        called["itee"] += 1
        return ITEEResultStub(0.0, "N", {}, False, False, False)

    setup = run_blueprint(
        _bundle(),
        BlueprintRunners(run_itee=run_itee),
        _cfg(enabled=False),
    )
    assert setup is None
    assert called["itee"] == 0


def test_orchestrator_call_order_and_gating(monkeypatch):
    calls = []
    shadow = {"count": 0}

    def fake_dump(*args, **kwargs):
        shadow["count"] += 1
        return "/tmp/blueprint.json"

    monkeypatch.setattr("core.strategy_blueprint.orchestrator.telemetry.dump_unified_setup", fake_dump)

    def run_itee(bundle):
        calls.append(("itee", len(bundle.timeframes["M15"])))
        return ITEEResultStub(45.0, "IMPULSE", {"D1": "UP", "H4": "UP", "H1": "UP"}, False, False, False)

    def run_avandra(bundle):
        calls.append(("avandra", len(bundle.timeframes["M15"])))
        return AvandraResultStub(
            score=85,
            status="SET-READY",
            side="BUY",
            entry_zone={"top": 1.2, "bottom": 1.0, "tf": "M15"},
            suggested_sl=0.95,
            tp=[1.4, 1.5, 1.6],
            killzone="LONDON",
            data_error=False,
        )

    def run_wall(bundle):
        calls.append(("wall", len(bundle.timeframes["M15"])))
        return WallHunterResultStub(pools=[1.1], poi=[{"x": 1}], targets=[1.5], data_error=False)

    def run_ghost(bundle):
        calls.append(("ghost", len(bundle.timeframes["M15"])))
        return GhostSLResultStub(sl=0.95, risk_pct=1.0, risk_status="OK", data_error=False)

    setup = run_blueprint(
        _bundle(),
        BlueprintRunners(
            run_itee=run_itee,
            run_avandra=run_avandra,
            run_ghost_sl=run_ghost,
            run_wall_hunter=run_wall,
        ),
        _cfg(enabled=True),
    )

    assert setup is not None
    assert calls == [("itee", 7), ("avandra", 7), ("wall", 7), ("ghost", 7)]
    assert shadow["count"] == 1
    assert setup.state in ("ARMED", "EXECUTE_READY")


def test_orchestrator_records_stage_trace_when_enabled(monkeypatch):
    monkeypatch.setattr(
        "core.strategy_blueprint.orchestrator.telemetry.dump_unified_setup",
        lambda *args, **kwargs: None,
    )

    def run_itee(_):
        return ITEEResultStub(45.0, "IMPULSE", {"D1": "UP", "H4": "UP", "H1": "UP"}, False, False, False)

    def run_avandra(_):
        return AvandraResultStub(
            score=85,
            status="SET-READY",
            side="BUY",
            entry_zone={"top": 1.2, "bottom": 1.0, "tf": "M15"},
            suggested_sl=0.95,
            tp=[1.4, 1.5, 1.6],
            killzone="LONDON",
            data_error=False,
        )

    def run_wall(_):
        return WallHunterResultStub(pools=[1.1], poi=[{"x": 1}], targets=[1.5], data_error=False)

    def run_ghost(_):
        return GhostSLResultStub(sl=0.95, risk_pct=1.0, risk_status="OK", data_error=False)

    setup = run_blueprint(
        _bundle(),
        BlueprintRunners(
            run_itee=run_itee,
            run_avandra=run_avandra,
            run_ghost_sl=run_ghost,
            run_wall_hunter=run_wall,
        ),
        _cfg(enabled=True, stage_trace_enabled=True),
    )

    assert setup is not None
    trace = list(setup.diagnostics.get("stage_trace", []))
    names = [row.get("stage") for row in trace]
    assert names == [
        "sanitize_data_bundle",
        "itee",
        "avandra",
        "wall_hunter",
        "ghost_sl",
        "conflict_rules",
        "state_machine",
    ]
    assert all(float(row.get("elapsed_ms", 0.0)) >= 0.0 for row in trace)


def test_orchestrator_skips_wall_and_ghost_if_score_below_70(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "core.strategy_blueprint.orchestrator.telemetry.dump_unified_setup",
        lambda *args, **kwargs: None,
    )

    def run_itee(_):
        calls.append("itee")
        return ITEEResultStub(40.0, "R", {}, False, False, False)

    def run_avandra(_):
        calls.append("avandra")
        return AvandraResultStub(
            score=65,
            status="OBSERVATION",
            side="NONE",
            entry_zone=None,
            suggested_sl=None,
            tp=None,
            killzone="NONE",
            data_error=False,
        )

    def run_wall(_):
        calls.append("wall")
        return WallHunterResultStub([], [], [], False)

    def run_ghost(_):
        calls.append("ghost")
        return GhostSLResultStub(None, None, "OK", False)

    setup = run_blueprint(
        _bundle(),
        BlueprintRunners(
            run_itee=run_itee,
            run_avandra=run_avandra,
            run_wall_hunter=run_wall,
            run_ghost_sl=run_ghost,
        ),
        _cfg(enabled=True),
    )
    assert setup is not None
    assert calls == ["itee", "avandra"]
    assert setup.state == "OBSERVATION"


def test_orchestrator_uses_avandra_status_not_hardcoded_score(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "core.strategy_blueprint.orchestrator.telemetry.dump_unified_setup",
        lambda *args, **kwargs: None,
    )

    def run_itee(_):
        calls.append("itee")
        return ITEEResultStub(40.0, "R", {}, False, False, False)

    def run_avandra(_):
        calls.append("avandra")
        return AvandraResultStub(
            score=65,
            status="SET-READY",
            side="BUY",
            entry_zone={"top": 1.2, "bottom": 1.0, "tf": "M15"},
            suggested_sl=0.95,
            tp=[1.4, 1.5, 1.6],
            killzone="LONDON",
            data_error=False,
        )

    def run_wall(_):
        calls.append("wall")
        return WallHunterResultStub([], [], [], False)

    def run_ghost(_):
        calls.append("ghost")
        return GhostSLResultStub(0.95, 1.0, "OK", False)

    setup = run_blueprint(
        _bundle(),
        BlueprintRunners(
            run_itee=run_itee,
            run_avandra=run_avandra,
            run_wall_hunter=run_wall,
            run_ghost_sl=run_ghost,
        ),
        _cfg(enabled=True),
    )
    assert setup is not None
    assert calls == ["itee", "avandra", "wall", "ghost"]
    assert setup.state == "EXECUTE_READY"


def test_orchestrator_allows_avandra_suggested_sl_fallback(monkeypatch):
    monkeypatch.setattr(
        "core.strategy_blueprint.orchestrator.telemetry.dump_unified_setup",
        lambda *args, **kwargs: None,
    )

    def run_itee(_):
        return ITEEResultStub(40.0, "R", {}, False, False, False)

    def run_avandra(_):
        return AvandraResultStub(
            score=65,
            status="SET-READY",
            side="SELL",
            entry_zone={"top": 1.2, "bottom": 1.0, "tf": "M15"},
            suggested_sl=1.25,
            tp=[0.9, 0.8, 0.7],
            killzone="LONDON",
            data_error=False,
        )

    setup = run_blueprint(
        _bundle(),
        BlueprintRunners(
            run_itee=run_itee,
            run_avandra=run_avandra,
        ),
        _cfg(enabled=True, ghost_enabled=False, wall_enabled=False),
    )

    assert setup is not None
    assert setup.sl == 1.25
    assert setup.state == "EXECUTE_READY"
