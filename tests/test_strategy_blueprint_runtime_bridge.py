import os
import sys
import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.strategy_blueprint import runtime_bridge as rb
from core.strategy_blueprint.telemetry import build_candle_audit_row
from core.itee.models import ITEEResult, ITEEFlags, IndicatorSnapshot, MTFBiasResult, TFResult
from core.avandra_v9.models import AvandraResult, Execution, Flags, Levels, Metrics, POIZone, TrapInfo
from core.sl_finder_ghost.models import GhostSLResult, GhostTFResult


@pytest.fixture(autouse=True)
def _reset_runtime_bridge_caches():
    rb._ITEE_RUNTIME_CACHE.clear()
    rb._BUNDLE_TF_CACHE.clear()
    rb.LAST_BLUEPRINT_DIAGNOSTICS.clear()
    yield
    rb._ITEE_RUNTIME_CACHE.clear()
    rb._BUNDLE_TF_CACHE.clear()
    rb.LAST_BLUEPRINT_DIAGNOSTICS.clear()


def _mk_df(rows: int, start: datetime, step_minutes: int, base: float) -> pd.DataFrame:
    times = [start + timedelta(minutes=step_minutes * i) for i in range(rows)]
    return pd.DataFrame(
        {
            "time": times,
            "open": [base + (i * 0.0001) for i in range(rows)],
            "high": [base + 0.0003 + (i * 0.0001) for i in range(rows)],
            "low": [base - 0.0003 + (i * 0.0001) for i in range(rows)],
            "close": [base + 0.0001 + (i * 0.0001) for i in range(rows)],
            "tick_volume": [100 + i for i in range(rows)],
            "delta": [50 - i for i in range(rows)],
        }
    )


def _tf_result(label: str) -> TFResult:
    return TFResult(
        label=label,
        indicators=IndicatorSnapshot(),
        swings_major=[],
        swings_minor=[],
        structure_events=[],
        engine_scores={},
        engine_diagnostics={},
    )


def _itee_result(*, entry_ready: bool = True) -> ITEEResult:
    tf = _tf_result("UP")
    return ITEEResult(
        per_tf={"D1": tf, "H4": tf, "H1": tf},
        mtf_bias=MTFBiasResult(
            D1="UP",
            H4="UP",
            H1="UP" if entry_ready else "DOWN",
            combined_bias="Bullish_Trend" if entry_ready else "Bullish_Pullback",
            entry_ready=entry_ready,
            entry_reason="TREND_ALIGNED" if entry_ready else "WAIT_H1_BULLISH_FLIP",
        ),
        trend_exhaustion_score=40.0,
        exhaustion_probability=40.0,
        trend_phase="Strong",
        base_engines={},
        base_engine_statuses={},
        reversal_zones=[],
        flags=ITEEFlags(data_error=False, no_trade=False, uncertain=False, choppy=False, reason="OK"),
    )


def _itee_bearish_probe_result() -> ITEEResult:
    return ITEEResult(
        per_tf={
            "D1": _tf_result("RANGE"),
            "H4": _tf_result("DOWN"),
            "H1": _tf_result("DOWN"),
        },
        mtf_bias=MTFBiasResult(
            D1="RANGE",
            H4="DOWN",
            H1="DOWN",
            combined_bias="Range_Bearish_Probe",
            entry_ready=True,
            entry_reason="D1_RANGE_H4_H1_BEARISH",
        ),
        trend_exhaustion_score=40.0,
        exhaustion_probability=40.0,
        trend_phase="Probe",
        base_engines={},
        base_engine_statuses={},
        reversal_zones=[],
        flags=ITEEFlags(data_error=False, no_trade=False, uncertain=False, choppy=False, reason="OK"),
    )


def _itee_bearish_trend_result() -> ITEEResult:
    return ITEEResult(
        per_tf={
            "D1": _tf_result("DOWN"),
            "H4": _tf_result("DOWN"),
            "H1": _tf_result("DOWN"),
        },
        mtf_bias=MTFBiasResult(
            D1="DOWN",
            H4="DOWN",
            H1="DOWN",
            combined_bias="Bearish_Trend",
            entry_ready=True,
            entry_reason="TREND_ALIGNED",
        ),
        trend_exhaustion_score=40.0,
        exhaustion_probability=40.0,
        trend_phase="Strong",
        base_engines={},
        base_engine_statuses={},
        reversal_zones=[],
        flags=ITEEFlags(data_error=False, no_trade=False, uncertain=False, choppy=False, reason="OK"),
    )


def _itee_d1_range_result(*, uncertain: bool = False, tes: float = 40.0, phase=None) -> ITEEResult:
    return ITEEResult(
        per_tf={
            "D1": _tf_result("RANGE"),
            "H4": _tf_result("RANGE"),
            "H1": _tf_result("UP"),
        },
        mtf_bias=MTFBiasResult(
            D1="RANGE",
            H4="RANGE",
            H1="UP",
            combined_bias="Choppy_Wait",
            entry_ready=False,
            entry_reason="D1_RANGE",
        ),
        trend_exhaustion_score=float(tes),
        exhaustion_probability=float(tes),
        trend_phase=str(phase) if phase is not None else ("Near Exhaustion" if uncertain else "Range"),
        base_engines={},
        base_engine_statuses={},
        reversal_zones=[],
        flags=ITEEFlags(
            data_error=False,
            no_trade=False,
            uncertain=bool(uncertain),
            choppy=False,
            reason="UNCERTAIN_REDUCE_RISK" if uncertain else "OK",
        ),
    )


def _itee_wait_h4_range_result() -> ITEEResult:
    return ITEEResult(
        per_tf={
            "D1": _tf_result("UP"),
            "H4": _tf_result("RANGE"),
            "H1": _tf_result("RANGE"),
        },
        mtf_bias=MTFBiasResult(
            D1="UP",
            H4="RANGE",
            H1="RANGE",
            combined_bias="Conflict",
            entry_ready=False,
            entry_reason="WAIT_H4_RANGE",
        ),
        trend_exhaustion_score=35.0,
        exhaustion_probability=35.0,
        trend_phase="Weakening",
        base_engines={},
        base_engine_statuses={},
        reversal_zones=[],
        flags=ITEEFlags(data_error=False, no_trade=False, uncertain=False, choppy=False, reason="OK"),
    )


def _avandra_result() -> AvandraResult:
    return AvandraResult(
        asset="EURUSD",
        timestamp_tehran="2026-02-27T12:00:00+03:30",
        bias="BULLISH",
        killzone="LONDON",
        trap_info=TrapInfo(type="BUY_TRAP", confidence_score=85, probability_pct=85.0),
        levels=Levels(
            asia_core={"low": 1.0980, "mid": 1.0990, "high": 1.1000},
            asia_high=1.1005,
            asia_low=1.0975,
            liquidity_swept=1.0976,
            choch_level=1.1002,
            poi_zone=None,
        ),
        execution=Execution(
            status="SET-READY",
            side="BUY",
            entry=1.1000,
            sl=1.0980,
            tp=[1.1040, 1.1060, 1.1080],
            rr=2.0,
            risk_mode="FULL",
            size_factor=1.0,
        ),
        metrics=Metrics(),
        flags=Flags(data_error=False, reason="OK"),
    )


def _avandra_range_result(*, side: str, zone: str, status: str = "SET-READY", reason: str = "OK") -> AvandraResult:
    av = _avandra_result()
    side_up = str(side).upper()
    zone_up = str(zone).upper()
    av.execution.status = status
    av.execution.side = side_up
    av.metrics.h4_zone = zone_up
    av.flags.reason = reason
    if side_up == "SELL":
        av.bias = "BEARISH"
        av.trap_info.type = "SELL_TRAP"
        av.execution.entry = 1.1000
        av.execution.sl = 1.1020
        av.execution.tp = [1.0960, 1.0940, 1.0920]
        av.execution.rr = 2.0
    else:
        av.bias = "BULLISH"
        av.trap_info.type = "BUY_TRAP"
        av.execution.entry = 1.1000
        av.execution.sl = 1.0980
        av.execution.tp = [1.1040, 1.1060, 1.1080]
        av.execution.rr = 2.0
    return av


def _ghost_result() -> GhostSLResult:
    return GhostSLResult(
        signal_id="x",
        timestamp="2026-02-27T08:30:00+00:00",
        H4=GhostTFResult(sl_price=1.0975, status="PASS", anchor_type="OB_A", gate_failed=None),
        H1=GhostTFResult(sl_price=1.0978, status="PASS", anchor_type="OB_A", gate_failed=None),
        M15=GhostTFResult(sl_price=1.0980, status="PASS", anchor_type="OB_A", gate_failed=None),
        verification_hash="HASH",
        invalidation_criteria="Price close beyond Anchor level",
        execution_mode="Ghost_v4.0",
        risk_dist_pct=0.5,
        risk_status="OK",
        audit_log=[],
    )


def _ghost_failed_neutral_result() -> GhostSLResult:
    return GhostSLResult(
        signal_id="y",
        timestamp="2026-02-27T08:30:00+00:00",
        H4=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
        H1=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
        M15=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
        verification_hash="NONE",
        invalidation_criteria="Price close beyond Anchor level",
        execution_mode="Ghost_v4.0",
        risk_dist_pct=0.0,
        risk_status="OK",
        audit_log=[],
    )


def _ghost_failed_coherence_result() -> GhostSLResult:
    return GhostSLResult(
        signal_id="z",
        timestamp="2026-02-27T08:30:00+00:00",
        H4=GhostTFResult(sl_price=None, status="FAILED_COHERENCE", anchor_type="NONE", gate_failed="G4"),
        H1=GhostTFResult(sl_price=None, status="FAILED_COHERENCE", anchor_type="NONE", gate_failed="G4"),
        M15=GhostTFResult(sl_price=None, status="FAILED_COHERENCE", anchor_type="NONE", gate_failed="G4"),
        verification_hash="NONE",
        invalidation_criteria="Price close beyond Anchor level",
        execution_mode="Ghost_v4.0",
        risk_dist_pct=0.0,
        risk_status="OK",
        audit_log=[],
    )


def test_generate_blueprint_signals_builds_executable_signal(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "min_size_factor": 0.25,
            "mode": "conservative",
            "stage_trace_enabled": True,
            "runtime_profile_enabled": True,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "itee": {"min_candles": 10, "analysis_window": 20},
        "avandra": {"tehran_offset_minutes": 210},
        "ghost_sl": {"tick_size": 0.0001},
    }

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_result(entry_ready=True))
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_result())
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )

    assert setup is not None
    assert len(signals) == 1
    sig = signals[0]
    assert sig.direction == "buy"
    assert abs(sig.entry_price - 1.1000) < 1e-9
    assert abs(sig.sl - 1.0980) < 1e-9
    assert abs(sig.tp - 1.1040) < 1e-9
    assert abs(float(getattr(sig, "risk_scale_factor", 0.0)) - 0.5) < 1e-9
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "SIGNAL_ACCEPTED"
    assert float(diag.get("generation_elapsed_ms", 0.0)) >= 0.0
    assert len(list(diag.get("stage_trace", []))) >= 6
    assert diag.get("module_snapshots", {}).get("itee", {}).get("entry_ready") is True
    assert diag.get("module_snapshots", {}).get("avandra", {}).get("execution_status") == "SET-READY"
    assert diag.get("module_snapshots", {}).get("avandra", {}).get("bias") == "BULLISH"
    assert diag.get("module_snapshots", {}).get("avandra", {}).get("trap_type") == "BUY_TRAP"
    assert diag.get("module_snapshots", {}).get("avandra", {}).get("h4_zone") == "EQUILIBRIUM"
    assert diag.get("module_snapshots", {}).get("ghost_sl", {}).get("risk_status") == "OK"
    assert diag.get("orchestrator_snapshot", {}).get("state") == str(setup.state)
    assert diag.get("final_decision_snapshot", {}).get("reason") == "SIGNAL_ACCEPTED"
    assert diag.get("emitted_signal_snapshot", {}).get("entry") == pytest.approx(sig.entry_price)
    assert diag.get("emitted_signal_snapshot", {}).get("sl") == pytest.approx(sig.sl)
    assert diag.get("emitted_signal_snapshot", {}).get("tp1") == pytest.approx(sig.tp)
    assert diag.get("final_decision_snapshot", {}).get("emitted_signal", {}).get("signal_id") == getattr(sig, "signal_id")


def test_generate_blueprint_signals_can_anchor_entry_to_signal_bar_close(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "entry_anchor_mode": "signal_bar_close",
        },
        "strategy": {
            "entry_tf": "M15",
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "itee": {"min_candles": 10, "analysis_window": 20},
        "avandra": {"tehran_offset_minutes": 210},
        "ghost_sl": {"tick_size": 0.0001},
    }

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_result(entry_ready=True))
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_result())
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
        bar_time=start,
    )

    assert setup is not None
    assert len(signals) == 1
    sig = signals[0]
    expected_entry = float(frames["M15"]["close"].iat[-1])
    assert sig.entry_price == pytest.approx(expected_entry)
    assert getattr(sig, "entry_anchor_mode") == "SIGNAL_BAR_CLOSE"

    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("emitted_signal_snapshot", {}).get("entry") == pytest.approx(expected_entry)
    assert diag.get("emitted_signal_snapshot", {}).get("entry_anchor_mode") == "SIGNAL_BAR_CLOSE"

    row = build_candle_audit_row(diag, bar_time=start.isoformat(), symbol="EURUSD")
    assert row["emitted_signal_entry"] == pytest.approx(expected_entry)
    assert row["emitted_signal_entry_anchor_mode"] == "SIGNAL_BAR_CLOSE"


def test_generate_blueprint_signals_emits_stable_rearm_identity_across_bars(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames_1 = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    frames_2 = {
        "D1": frames_1["D1"],
        "H4": frames_1["H4"],
        "H1": frames_1["H1"],
        "M15": _mk_df(121, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "entry_anchor_mode": "signal_bar_close",
        },
        "strategy": {
            "entry_tf": "M15",
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.001},
    }

    av = _avandra_range_result(side="BUY", zone="DISCOUNT")
    av.levels.poi_zone = POIZone(top=1.1020, bottom=1.1000, tf="M15", kind="OB_FVG", direction="BUY")
    av.killzone = "ASIA"

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_d1_range_result())
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: av)
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals_1, _ = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames_1,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.001},
        bar_time=frames_1["M15"]["time"].iat[-1],
    )
    signals_2, _ = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames_2,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.001},
        bar_time=frames_2["M15"]["time"].iat[-1],
    )

    assert len(signals_1) == 1
    assert len(signals_2) == 1
    sig1 = signals_1[0]
    sig2 = signals_2[0]
    diag = rb.snapshot_blueprint_diagnostics()
    row = build_candle_audit_row(diag, bar_time=frames_2["M15"]["time"].iat[-1].isoformat(), symbol="EURUSD")

    assert sig1.entry_price != pytest.approx(sig2.entry_price)
    assert getattr(sig1, "rearm_key") == getattr(sig2, "rearm_key")
    assert getattr(sig1, "setup_family_key") == getattr(sig2, "setup_family_key")
    assert getattr(sig1, "rearm_key") == "EURUSD|BUY|BLUEPRINT|M15|OB_FVG|1.100000|1.102000|DISCOUNT|ASIA|D1_RANGE|CHOPPY_WAIT"
    assert diag.get("emitted_signal_snapshot", {}).get("rearm_key") == getattr(sig2, "rearm_key")
    assert diag.get("emitted_signal_snapshot", {}).get("setup_family_key") == getattr(sig2, "setup_family_key")
    assert diag.get("emitted_signal_snapshot", {}).get("blueprint_killzone") == "ASIA"
    assert diag.get("emitted_signal_snapshot", {}).get("blueprint_bias") == "Choppy_Wait"
    assert row["emitted_signal_rearm_key"] == getattr(sig2, "rearm_key")
    assert row["emitted_signal_setup_family_key"] == getattr(sig2, "setup_family_key")
    assert row["emitted_signal_blueprint_killzone"] == "ASIA"
    assert row["emitted_signal_blueprint_bias"] == "Choppy_Wait"


def test_candle_audit_row_keeps_orchestrator_tp_and_emitted_tp_separate(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
        },
        "strategy": {
            "min_rr_quality_floor": 1.5,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    av = _avandra_result()
    av.execution.tp = [1.1010, 1.1040, 1.1080]

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_result(entry_ready=True))
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: av)
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
        bar_time=start,
    )

    assert setup is not None
    assert len(signals) == 1
    sig = signals[0]
    assert sig.tp == pytest.approx(1.1040)

    diag = rb.snapshot_blueprint_diagnostics()
    row = build_candle_audit_row(diag, bar_time=start.isoformat(), symbol="EURUSD")

    assert row["orchestrator_tp1"] == pytest.approx(1.1010)
    assert row["emitted_signal_tp1"] == pytest.approx(1.1040)
    assert row["emitted_signal_entry"] == pytest.approx(sig.entry_price)
    assert row["emitted_signal_sl"] == pytest.approx(sig.sl)
    assert row["emitted_signal_rr"] == pytest.approx(2.0)
    assert row["emitted_signal_risk_scale_factor"] == pytest.approx(0.5)
    assert row["emitted_signal_id"] == getattr(sig, "signal_id")
    assert row["emitted_signal_entry_anchor_mode"] == "SETUP_ENTRY"
    assert "\"tp1\": 1.104" in row["emitted_signal_json"]
    assert "\"tp1\": 1.104" in row["final_decision_json"]


def test_generate_blueprint_signals_blocks_when_itee_not_entry_ready(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "itee_soft_entry_enabled": False,
            "state_soft_entry_enabled": False,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_result(entry_ready=False))
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_result())
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )

    assert setup is not None
    assert signals == []


def test_generate_blueprint_signals_blocks_when_itee_trend_direction_conflicts(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_bearish_trend_result())
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_result())
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )

    assert setup is not None
    assert signals == []
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "ITEE_DIRECTION_CONFLICT"


def test_generate_blueprint_signals_does_not_hard_block_range_probe_direction_mismatch(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_bearish_probe_result())
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_result())
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )

    assert setup is not None
    assert len(signals) == 1
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "SIGNAL_ACCEPTED"


def test_build_candle_audit_row_flattens_module_and_decision_snapshots(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "stage_trace_enabled": True,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_result(entry_ready=False))
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_result())
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
        bar_time=start,
    )

    assert setup is not None
    assert signals == []
    diag = rb.snapshot_blueprint_diagnostics()
    row = build_candle_audit_row(diag, bar_time=start.isoformat(), symbol="EURUSD")

    assert row["symbol"] == "EURUSD"
    assert row["final_reason"] == "WAIT_H1_BULLISH_FLIP"
    assert row["itee_entry_ready"] is False
    assert row["itee_entry_reason"] == "WAIT_H1_BULLISH_FLIP"
    assert row["avandra_status"] == "SET-READY"
    assert row["avandra_bias"] == "BULLISH"
    assert row["avandra_h4_zone"] == "EQUILIBRIUM"
    assert row["avandra_trap_type"] == "BUY_TRAP"
    assert row["ghost_risk_status"] == "OK"
    assert row["orchestrator_state"] == str(setup.state)
    assert "WAIT_H1_BULLISH_FLIP" in row["final_decision_json"]
    assert "\"entry_ready\": false" in row["itee_json"]


def test_generate_blueprint_signals_accepts_explicit_d1_range_contract(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_d1_range_result())
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_range_result(side="BUY", zone="DISCOUNT"))
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )

    assert setup is not None
    assert len(signals) == 1
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "SIGNAL_ACCEPTED"


def test_generate_blueprint_signals_blocks_uncertain_explicit_d1_range_contract(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_d1_range_result(uncertain=True, tes=55.0))
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_range_result(side="BUY", zone="DISCOUNT"))
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )

    assert setup is not None
    assert signals == []
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "D1_RANGE_UNCERTAIN_REGIME"


def test_generate_blueprint_signals_blocks_explicit_d1_range_entry_beyond_zone(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    frames["M15"].loc[frames["M15"].index[-1], ["open", "high", "low", "close"]] = [1.1021, 1.1025, 1.1019, 1.1023]
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "entry_anchor_mode": "signal_bar_close",
        },
        "strategy": {
            "entry_tf": "M15",
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    av = _avandra_range_result(side="BUY", zone="DISCOUNT")
    av.levels.poi_zone = POIZone(top=1.1020, bottom=1.1000, tf="M15", kind="OB_FVG", direction="BUY")

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_d1_range_result())
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: av)
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
        bar_time=frames["M15"]["time"].iat[-1],
    )

    assert setup is not None
    assert signals == []
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "D1_RANGE_ENTRY_BEYOND_ZONE"


def test_generate_blueprint_signals_blocks_explicit_d1_range_entry_before_zone(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    frames["M15"].loc[frames["M15"].index[-1], ["open", "high", "low", "close"]] = [1.0997, 1.1001, 1.0995, 1.0998]
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "entry_anchor_mode": "signal_bar_close",
        },
        "strategy": {
            "entry_tf": "M15",
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    av = _avandra_range_result(side="BUY", zone="DISCOUNT")
    av.levels.poi_zone = POIZone(top=1.1020, bottom=1.1000, tf="M15", kind="OB_FVG", direction="BUY")

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_d1_range_result())
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: av)
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
        bar_time=frames["M15"]["time"].iat[-1],
    )

    assert setup is not None
    assert signals == []
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "D1_RANGE_ENTRY_BEFORE_ZONE"


def test_generate_blueprint_signals_accepts_explicit_d1_range_inside_zone(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    frames["M15"].loc[frames["M15"].index[-1], ["open", "high", "low", "close"]] = [1.1006, 1.1010, 1.1004, 1.1008]
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "entry_anchor_mode": "signal_bar_close",
        },
        "strategy": {
            "entry_tf": "M15",
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    av = _avandra_range_result(side="BUY", zone="DISCOUNT")
    av.levels.poi_zone = POIZone(top=1.1020, bottom=1.1000, tf="M15", kind="OB_FVG", direction="BUY")

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_d1_range_result())
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: av)
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
        bar_time=frames["M15"]["time"].iat[-1],
    )

    assert setup is not None
    assert len(signals) == 1
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "SIGNAL_ACCEPTED"


def test_generate_blueprint_signals_accepts_asia_wait_h4_range_contract(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    frames["M15"].loc[frames["M15"].index[-1], ["open", "high", "low", "close"]] = [1.1007, 1.1009, 1.1005, 1.1008]
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "entry_anchor_mode": "signal_bar_close",
            "ghost_coherence_hard_block": False,
        },
        "strategy": {
            "entry_tf": "M15",
            "min_rr_quality_floor": 1.0,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    av = _avandra_range_result(side="SELL", zone="PREMIUM")
    av.killzone = "ASIA"
    av.levels.poi_zone = POIZone(top=1.1000, bottom=1.0990, tf="M15", kind="OB_FVG", direction="SELL")

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_wait_h4_range_result())
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: av)
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
        bar_time=frames["M15"]["time"].iat[-1],
    )

    assert setup is not None
    assert len(signals) == 1
    assert getattr(signals[0], "blueprint_killzone") == "ASIA"
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "SIGNAL_ACCEPTED"


def test_generate_blueprint_signals_blocks_non_asia_wait_h4_range_contract(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    frames["M15"].loc[frames["M15"].index[-1], ["open", "high", "low", "close"]] = [1.1007, 1.1009, 1.1005, 1.1008]
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "entry_anchor_mode": "signal_bar_close",
            "ghost_coherence_hard_block": False,
        },
        "strategy": {
            "entry_tf": "M15",
            "min_rr_quality_floor": 1.0,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    av = _avandra_range_result(side="SELL", zone="PREMIUM")
    av.killzone = "NY"
    av.levels.poi_zone = POIZone(top=1.1000, bottom=1.0990, tf="M15", kind="OB_FVG", direction="SELL")

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_wait_h4_range_result())
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: av)
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
        bar_time=frames["M15"]["time"].iat[-1],
    )

    assert setup is not None
    assert signals == []
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "WAIT_H4_RANGE_NON_ASIA_KILLZONE"


def test_generate_blueprint_signals_blocks_wait_h4_range_when_ghost_coherence_fails(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    frames["M15"].loc[frames["M15"].index[-1], ["open", "high", "low", "close"]] = [1.1007, 1.1009, 1.1005, 1.1008]
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "entry_anchor_mode": "signal_bar_close",
            "ghost_coherence_hard_block": False,
        },
        "strategy": {
            "entry_tf": "M15",
            "min_rr_quality_floor": 1.0,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    av = _avandra_range_result(side="SELL", zone="PREMIUM")
    av.killzone = "ASIA"
    av.levels.poi_zone = POIZone(top=1.1000, bottom=1.0990, tf="M15", kind="OB_FVG", direction="SELL")

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_wait_h4_range_result())
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: av)
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_failed_coherence_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
        bar_time=frames["M15"]["time"].iat[-1],
    )

    assert setup is not None
    assert signals == []
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "WAIT_H4_RANGE_GHOST_COHERENCE_FAILED"


def test_generate_blueprint_signals_blocks_exhausted_explicit_d1_range_contract(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    frames["M15"].loc[frames["M15"].index[-1], ["open", "high", "low", "close"]] = [1.1006, 1.1010, 1.1004, 1.1008]
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "entry_anchor_mode": "signal_bar_close",
        },
        "strategy": {
            "entry_tf": "M15",
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    av = _avandra_range_result(side="BUY", zone="DISCOUNT")
    av.levels.poi_zone = POIZone(top=1.1020, bottom=1.1000, tf="M15", kind="OB_FVG", direction="BUY")

    monkeypatch.setattr(
        rb,
        "analyze_itee",
        lambda *args, **kwargs: _itee_d1_range_result(tes=75.0, phase="Exhausted"),
    )
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: av)
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
        bar_time=frames["M15"]["time"].iat[-1],
    )

    assert setup is not None
    assert signals == []
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "D1_RANGE_EXHAUSTED_PHASE"


def test_generate_blueprint_signals_blocks_entry_ready_d1_range_probe_before_zone(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    frames["M15"].loc[frames["M15"].index[-1], ["open", "high", "low", "close"]] = [1.0997, 1.1001, 1.0995, 1.0998]
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "entry_anchor_mode": "signal_bar_close",
        },
        "strategy": {
            "entry_tf": "M15",
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    av = _avandra_range_result(
        side="BUY",
        zone="DISCOUNT",
        status="CONDITIONAL",
        reason="MTF_CONFLICT_H4_BEARISH_H1_BEARISH",
    )
    av.levels.poi_zone = POIZone(top=1.1020, bottom=1.1000, tf="M15", kind="OB_FVG", direction="BUY")

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_bearish_probe_result())
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: av)
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
        bar_time=frames["M15"]["time"].iat[-1],
    )

    assert setup is not None
    assert signals == []
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "D1_RANGE_PROBE_ENTRY_BEFORE_ZONE"


def test_generate_blueprint_signals_blocks_entry_ready_d1_range_probe_beyond_zone(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    frames["M15"].loc[frames["M15"].index[-1], ["open", "high", "low", "close"]] = [1.1021, 1.1025, 1.1019, 1.1023]
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "entry_anchor_mode": "signal_bar_close",
        },
        "strategy": {
            "entry_tf": "M15",
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    av = _avandra_range_result(
        side="BUY",
        zone="DISCOUNT",
        status="CONDITIONAL",
        reason="MTF_CONFLICT_H4_BEARISH_H1_BEARISH",
    )
    av.levels.poi_zone = POIZone(top=1.1020, bottom=1.1000, tf="M15", kind="OB_FVG", direction="BUY")

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_bearish_probe_result())
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: av)
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
        bar_time=frames["M15"]["time"].iat[-1],
    )

    assert setup is not None
    assert signals == []
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "D1_RANGE_PROBE_ENTRY_BEYOND_ZONE"


def test_generate_blueprint_signals_accepts_entry_ready_d1_range_probe_inside_zone(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    frames["M15"].loc[frames["M15"].index[-1], ["open", "high", "low", "close"]] = [1.1006, 1.1010, 1.1004, 1.1008]
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "entry_anchor_mode": "signal_bar_close",
        },
        "strategy": {
            "entry_tf": "M15",
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    av = _avandra_range_result(
        side="BUY",
        zone="DISCOUNT",
        status="CONDITIONAL",
        reason="MTF_CONFLICT_H4_BEARISH_H1_BEARISH",
    )
    av.levels.poi_zone = POIZone(top=1.1020, bottom=1.1000, tf="M15", kind="OB_FVG", direction="BUY")

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_bearish_probe_result())
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: av)
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
        bar_time=frames["M15"]["time"].iat[-1],
    )

    assert setup is not None
    assert len(signals) == 1
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "SIGNAL_ACCEPTED"


def test_generate_blueprint_signals_blocks_misaligned_d1_range_contract(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_d1_range_result())
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_range_result(side="BUY", zone="PREMIUM"))
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )

    assert setup is not None
    assert signals == []
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "D1_RANGE"


def test_slice_frames_to_time_is_causal():
    start = datetime(2026, 2, 27, 0, 0, tzinfo=timezone.utc)
    frame = _mk_df(4, start, 15, 1.1000)
    sliced = rb.slice_frames_to_time({"M15": frame}, start + timedelta(minutes=30))
    assert "M15" in sliced
    assert len(sliced["M15"]) == 3
    assert pd.to_datetime(sliced["M15"]["time"], utc=True).max() <= pd.Timestamp(start + timedelta(minutes=30))


def test_slice_frames_to_time_matches_legacy_mask_logic():
    start = datetime(2026, 2, 27, 0, 0, tzinfo=timezone.utc)
    frame = _mk_df(24, start, 15, 1.1000)

    def legacy_slice(frames_by_tf, bar_time, requirements=None):
        bt = pd.to_datetime(bar_time, utc=True, errors="coerce")
        req_map = requirements if isinstance(requirements, dict) else {}
        out = {}
        for tf, raw_df in frames_by_tf.items():
            tf_key = str(tf).upper()
            df = rb._frame_with_time(raw_df)
            if df.empty or "time" not in df.columns:
                continue
            sliced = df[df["time"] <= bt].copy()
            if sliced.empty:
                continue
            req = int(req_map.get(tf_key, 0) or 0)
            if req > 0 and len(sliced) > req:
                sliced = sliced.tail(req).reset_index(drop=True)
            out[tf_key] = sliced.reset_index(drop=True)
        return out

    checks = [
        (start + timedelta(minutes=14), 0),
        (start + timedelta(minutes=15), 0),
        (start + timedelta(minutes=140), 5),
        (start + timedelta(minutes=260), 10),
        (start + timedelta(minutes=360), 50),
    ]
    for cut, req in checks:
        current = rb.slice_frames_to_time({"M15": frame}, cut, requirements={"M15": req})
        legacy = legacy_slice({"M15": frame}, cut, requirements={"M15": req})
        assert ("M15" in current) == ("M15" in legacy)
        if "M15" not in legacy:
            continue
        pd.testing.assert_frame_equal(
            current["M15"].reset_index(drop=True),
            legacy["M15"].reset_index(drop=True),
            check_dtype=False,
        )


def test_generate_runtime_signals_does_not_fallback_to_legacy_when_blueprint_disabled():
    start = datetime(2026, 2, 27, 0, 0, tzinfo=timezone.utc)
    frames = {"M15": _mk_df(10, start, 15, 1.1000)}
    signals, setup = rb.generate_runtime_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg={"strategy_blueprint": {"enabled": False}},
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )
    diag = rb.snapshot_blueprint_diagnostics()
    assert signals == []
    assert setup is None
    assert diag.get("reason") == "BLUEPRINT_DISABLED"


def test_failed_neutral_ghost_is_not_mapped_to_data_error():
    stub = rb._actual_ghost_to_stub(_ghost_failed_neutral_result())
    assert stub.data_error is False
    assert stub.sl is None


def test_generate_blueprint_signals_blocks_when_ghost_coherence_fails(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {"enabled": True, "shadow_mode": False, "dump_json": False},
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_result(entry_ready=True))
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_result())
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_failed_coherence_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )

    assert setup is not None
    assert signals == []
    diag = rb.snapshot_blueprint_diagnostics()
    assert diag.get("reason") == "GHOST_COHERENCE_FAILED"


def test_generate_blueprint_signals_chooses_tp_that_meets_rr_floor(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {"enabled": True, "shadow_mode": False, "dump_json": False, "min_size_factor": 0.25, "mode": "conservative"},
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "strategy": {"min_rr_quality_floor": 1.2},
        "itee": {"min_candles": 10, "analysis_window": 20},
        "avandra": {"tehran_offset_minutes": 210},
        "ghost_sl": {"tick_size": 0.0001},
    }

    av = _avandra_result()
    av.execution.tp = [1.1005, 1.1008, 1.1040]
    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_result(entry_ready=True))
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: av)
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )

    assert setup is not None
    assert len(signals) == 1
    assert abs(signals[0].tp - 1.1040) < 1e-9


def test_generate_blueprint_signals_reuses_itee_result_when_higher_timeframes_do_not_change(monkeypatch):
    rb._ITEE_RUNTIME_CACHE.clear()
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "stage_trace_enabled": True,
            "runtime_profile_enabled": True,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }
    calls = {"itee": 0}

    def fake_itee(*args, **kwargs):
        calls["itee"] += 1
        return _itee_result(entry_ready=True)

    monkeypatch.setattr(rb, "analyze_itee", fake_itee)
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_result())
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals_1, _ = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf={
            "D1": frames["D1"],
            "H4": frames["H4"],
            "H1": frames["H1"],
            "M15": frames["M15"].iloc[:100].copy(),
        },
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )
    diag_1 = rb.snapshot_blueprint_diagnostics()

    signals_2, _ = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf={
            "D1": frames["D1"],
            "H4": frames["H4"],
            "H1": frames["H1"],
            "M15": frames["M15"].iloc[:101].copy(),
        },
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )
    diag_2 = rb.snapshot_blueprint_diagnostics()

    assert len(signals_1) == 1
    assert len(signals_2) == 1
    assert calls["itee"] == 1
    assert diag_1.get("itee_cache_hit") is False
    assert diag_2.get("itee_cache_hit") is True


def test_generate_blueprint_signals_passes_runtime_candles_directly_to_avandra(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {"enabled": True, "shadow_mode": False, "dump_json": False},
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }
    seen = {}

    def fake_avandra(asset, h4, h1, m15, **kwargs):
        seen["asset"] = asset
        seen["h4_type"] = type(h4[0]).__name__
        seen["m15_type"] = type(m15[0]).__name__
        seen["h4_ts"] = getattr(h4[0], "ts_utc", None)
        seen["m15_ts"] = getattr(m15[-1], "ts_utc", None)
        assert isinstance(h4[0], rb.Candle)
        assert isinstance(h1[0], rb.Candle)
        assert isinstance(m15[0], rb.Candle)
        return _avandra_result()

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_result(entry_ready=True))
    monkeypatch.setattr(rb, "analyze_avandra", fake_avandra)
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )

    assert setup is not None
    assert len(signals) == 1
    assert seen["asset"] == "EURUSD"
    assert seen["h4_type"] == "Candle"
    assert seen["m15_type"] == "Candle"
    assert int(seen["h4_ts"]) > 0
    assert int(seen["m15_ts"]) > 0


def test_generate_blueprint_signals_excludes_open_higher_tf_candle_for_itee_and_wall(monkeypatch):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {"enabled": True, "shadow_mode": False, "dump_json": False},
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": True},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }
    seen = {}

    def fake_itee(d1, h4, h1, **kwargs):
        seen["itee_lengths"] = (len(d1), len(h4), len(h1))
        return _itee_result(entry_ready=False)

    def fake_wall(h4, **kwargs):
        seen["wall_length"] = len(h4)
        return SimpleNamespace(
            liquidity_pools=[],
            order_blocks=[],
            fvg_zones=[],
            sweeps=[],
            projected_path=SimpleNamespace(direction="", target_level=None),
        )

    monkeypatch.setattr(rb, "analyze_itee", fake_itee)
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_result())
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())
    monkeypatch.setattr(rb, "analyze_4h_context", fake_wall)

    signals, setup = rb.generate_blueprint_signals(
        symbol="EURUSD",
        frames_by_tf=frames,
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
    )

    assert setup is not None
    assert signals == []
    assert seen["itee_lengths"] == (19, 39, 79)
    assert seen["wall_length"] == 39


def test_build_data_bundle_reuses_cached_timeframe_conversions(monkeypatch):
    rb._BUNDLE_TF_CACHE.clear()
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {"strategy_blueprint": {"enabled": True}}
    calls = {"count": 0}
    original = rb._frame_to_bundle_candles

    def wrapped(frame):
        calls["count"] += 1
        return original(frame)

    monkeypatch.setattr(rb, "_frame_to_bundle_candles", wrapped)

    bundle_1 = rb.build_data_bundle(symbol="EURUSD", frames_by_tf=frames, cfg=cfg, symbol_info={"point": 0.0001, "digits": 5})
    bundle_2 = rb.build_data_bundle(
        symbol="EURUSD",
        frames_by_tf={key: value.copy() for key, value in frames.items()},
        cfg=cfg,
        symbol_info={"point": 0.0001, "digits": 5},
    )

    assert set(bundle_1.timeframes.keys()) == {"H4", "H1", "M15"}
    assert set(bundle_2.timeframes.keys()) == {"H4", "H1", "M15"}
    assert calls["count"] == 3


def test_generate_blueprint_signals_keeps_rejection_logs_out_of_info_by_default(monkeypatch, caplog):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {"enabled": True, "shadow_mode": False, "dump_json": False},
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_result(entry_ready=False))
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_result())
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    with caplog.at_level("INFO"):
        signals, setup = rb.generate_blueprint_signals(
            symbol="EURUSD",
            frames_by_tf=frames,
            cfg=cfg,
            symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
            logger=logging.getLogger("blueprint-test-default-info"),
        )

    assert setup is not None
    assert signals == []
    assert not any("no-signal: itee entry gate blocked" in rec.getMessage() for rec in caplog.records)


def test_generate_blueprint_signals_can_promote_rejection_logs_to_info(monkeypatch, caplog):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "verbose_decision_logs": True,
            "itee_soft_entry_enabled": False,
            "state_soft_entry_enabled": False,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_result(entry_ready=False))
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_result())
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    with caplog.at_level("INFO"):
        signals, setup = rb.generate_blueprint_signals(
            symbol="EURUSD",
            frames_by_tf=frames,
            cfg=cfg,
            symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
            logger=logging.getLogger("blueprint-test-verbose-info"),
        )

    assert setup is not None
    assert signals == []
    assert any("no-signal: itee entry gate blocked" in rec.getMessage() for rec in caplog.records)


def test_generate_blueprint_signals_keeps_accept_logs_out_of_info_by_default(monkeypatch, caplog):
    start = datetime(2026, 2, 20, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(20, start, 1440, 1.0500),
        "H4": _mk_df(40, start, 240, 1.0700),
        "H1": _mk_df(80, start, 60, 1.0800),
        "M15": _mk_df(120, start, 15, 1.0900),
    }
    cfg = {
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
            "verbose_decision_logs": False,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": False},
        },
        "ghost_sl": {"tick_size": 0.0001},
    }

    monkeypatch.setattr(rb, "analyze_itee", lambda *args, **kwargs: _itee_result(entry_ready=True))
    monkeypatch.setattr(rb, "analyze_avandra", lambda *args, **kwargs: _avandra_result())
    monkeypatch.setattr(rb, "compute_sl_package", lambda *args, **kwargs: _ghost_result())

    with caplog.at_level("INFO"):
        signals, setup = rb.generate_blueprint_signals(
            symbol="EURUSD",
            frames_by_tf=frames,
            cfg=cfg,
            symbol_info={"point": 0.0001, "digits": 5, "tick_size": 0.0001},
            logger=logging.getLogger("blueprint-test-accept-default"),
        )

    assert setup is not None
    assert len(signals) == 1
    assert not any("signal=SELL" in rec.getMessage() or "signal=BUY" in rec.getMessage() for rec in caplog.records)


def test_augment_tp_candidates_with_wall_targets_appends_unique_values():
    setup = SimpleNamespace(
        modules={
            "wall_hunter": SimpleNamespace(targets=[1.1060, 1.1040, "bad", None]),
        }
    )
    base = [1.1005, 1.1040, None]
    merged = rb._augment_tp_candidates_with_wall_targets(setup=setup, tp_values=base)
    assert merged[:3] == base
    assert 1.1060 in merged
    assert merged.count(1.1040) == 1


def test_try_repair_levels_fixes_wrong_side_buy_levels():
    sl, tp, repaired = rb._try_repair_levels(
        side="BUY",
        entry=1.34693,
        sl=1.34793,
        tp=1.3489485,
    )
    assert repaired is True
    assert sl is not None and tp is not None
    assert rb._levels_are_valid("BUY", 1.34693, sl, tp)


def test_can_accept_explicit_d1_range_contract_requires_zone_alignment_and_ready_state():
    setup = SimpleNamespace(state="EXECUTE_READY")
    itee = _itee_d1_range_result()
    av = _avandra_range_result(side="BUY", zone="PREMIUM")
    assert rb._can_accept_explicit_d1_range_contract(
        setup=setup,
        result=itee,
        actual_avandra=av,
    ) is False
    av.metrics.h4_zone = "DISCOUNT"
    assert rb._can_accept_explicit_d1_range_contract(
        setup=setup,
        result=itee,
        actual_avandra=av,
    ) is True
    assert rb._can_accept_explicit_d1_range_contract(
        setup=setup,
        result=_itee_d1_range_result(tes=75.0, phase="Exhausted"),
        actual_avandra=av,
    ) is False
