from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd

from core.signal_models import Signal
from core.strategy_blueprint.contracts import Candle, DataBundle, DataBundleMeta
from core.strategy_blueprint import runtime_bridge as rb
from core.strategy_blueprint.telemetry import build_candle_audit_row
from core.strategy_blueprint_v2.contracts import EntryZone, FusionSetup
from core.strategy_blueprint_v2.telemetry import build_emitted_signal_snapshot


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


def _mk_candles(rows: int, start_ts: int, step_seconds: int, base: float) -> list[Candle]:
    out: list[Candle] = []
    for i in range(rows):
        price = base + (i * 0.001)
        out.append(
            Candle(
                ts_utc=start_ts + (step_seconds * i),
                open=price,
                high=price + 0.002,
                low=price - 0.002,
                close=price + 0.001,
                volume=100 + i,
                delta=10 - i,
            )
        )
    return out


def _cfg(version: str, *, candle_audit_enabled: bool = True) -> dict:
    return {
        "strategy_blueprint": {
            "enabled": True,
            "engine_version": version,
            "candle_audit_enabled": candle_audit_enabled,
        },
        "strategy": {"entry_tf": "M15"},
        "itee": {},
        "avandra": {},
        "ghost_sl": {},
        "wall_hunter": {},
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": True},
        },
    }


def test_runtime_shadow_keeps_v1_output_and_records_shadow_diff(monkeypatch):
    def fake_v1(**kwargs):
        signal = Signal(
            symbol="USDJPY",
            direction="buy",
            entry_price=1.1,
            sl=1.09,
            tp=1.12,
            confidence_score=80.0,
            setup_type="BLUEPRINT",
        )
        setup = type("Setup", (), {"state": "EXECUTE_READY"})()
        rb._set_blueprint_diag(
            detected_count=1,
            accepted_count=1,
            state="EXECUTE_READY",
            reason="SIGNAL_ACCEPTED",
            symbol="USDJPY",
        )
        return [signal], setup

    def fake_v2(**kwargs):
        signal = Signal(
            symbol="USDJPY",
            direction="buy",
            entry_price=1.101,
            sl=1.091,
            tp=1.121,
            confidence_score=82.0,
            setup_type="BLUEPRINT_V2",
        )
        setup = FusionSetup(
            status="EXECUTE_READY",
            symbol="USDJPY",
            ts_utc=1_700_000_000,
            side="BUY",
            regime_class="trend",
            entry=1.101,
            entry_zone=EntryZone(top=1.1012, bottom=1.1008, source="AVANDRA_M15_OB_FVG"),
            sl=1.091,
            sl_source="GHOST_M15",
            tp=[1.121, 1.13, 1.14],
            tp_sources=["WALL_PROJECTED_PATH", "WALL_POOL_BSL", "WALL_POOL_BSL"],
            rr=2.0,
            size_factor=1.0,
            reasons=[],
            metadata={"avandra_score": 82},
        )
        return [signal], setup, {"engine_version": "v2"}

    monkeypatch.setattr(rb, "generate_blueprint_signals", fake_v1)
    import core.strategy_blueprint_v2.runtime as v2_runtime

    monkeypatch.setattr(v2_runtime, "generate_blueprint_signals_v2", fake_v2)

    start = datetime(2026, 2, 27, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(10, start, 1440, 1.0),
        "H4": _mk_df(10, start, 240, 1.0),
        "H1": _mk_df(10, start, 60, 1.0),
        "M15": _mk_df(10, start, 15, 1.0),
    }
    signals, _ = rb.generate_runtime_signals(symbol="USDJPY", frames_by_tf=frames, cfg=_cfg("v2_shadow"))
    diag = rb.snapshot_blueprint_diagnostics()
    assert len(signals) == 1
    assert diag["engine_version"] == "v2_shadow"
    assert diag["shadow_diff"]["accepted_changed"] is False


def test_runtime_active_returns_v2_signal(monkeypatch):
    def fake_v2(**kwargs):
        signal = Signal(
            symbol="USDJPY",
            direction="sell",
            entry_price=1.2,
            sl=1.21,
            tp=1.18,
            confidence_score=90.0,
            setup_type="BLUEPRINT_V2",
        )
        setup = FusionSetup(
            status="EXECUTE_READY",
            symbol="USDJPY",
            ts_utc=1_700_000_000,
            side="SELL",
            regime_class="trend",
            entry=1.2,
            entry_zone=EntryZone(top=1.2002, bottom=1.1998, source="AVANDRA_M15_OB_FVG"),
            sl=1.21,
            sl_source="GHOST_M15",
            tp=[1.18, 1.17, 1.16],
            tp_sources=["WALL_PROJECTED_PATH", "WALL_POOL_SSL", "WALL_POOL_SSL"],
            rr=2.0,
            size_factor=1.0,
            reasons=[],
            metadata={"avandra_score": 90},
        )
        return [signal], setup, {"engine_version": "v2"}

    import core.strategy_blueprint_v2.runtime as v2_runtime

    monkeypatch.setattr(v2_runtime, "generate_blueprint_signals_v2", fake_v2)

    start = datetime(2026, 2, 27, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(10, start, 1440, 1.0),
        "H4": _mk_df(10, start, 240, 1.0),
        "H1": _mk_df(10, start, 60, 1.0),
        "M15": _mk_df(10, start, 15, 1.0),
    }
    signals, setup = rb.generate_runtime_signals(symbol="USDJPY", frames_by_tf=frames, cfg=_cfg("v2_active"))
    diag = rb.snapshot_blueprint_diagnostics()
    assert len(signals) == 1
    assert setup.status == "EXECUTE_READY"
    assert diag["engine_version"] == "v2_active"


def test_runtime_active_fast_mode_uses_slim_diagnostics(monkeypatch):
    def fake_v2(**kwargs):
        signal = Signal(
            symbol="USDJPY",
            direction="sell",
            entry_price=1.2,
            sl=1.21,
            tp=1.18,
            confidence_score=90.0,
            setup_type="BLUEPRINT_V2",
        )
        setup = FusionSetup(
            status="EXECUTE_READY",
            symbol="USDJPY",
            ts_utc=1_700_000_000,
            side="SELL",
            regime_class="trend",
            entry=1.2,
            entry_zone=EntryZone(top=1.2002, bottom=1.1998, source="AVANDRA_M15_OB_FVG"),
            sl=1.21,
            sl_source="GHOST_M15",
            tp=[1.18, 1.17, 1.16],
            tp_sources=["WALL_PROJECTED_PATH", "WALL_POOL_SSL", "WALL_POOL_SSL"],
            rr=2.0,
            size_factor=1.0,
            reasons=[],
            metadata={"avandra_score": 90},
        )
        return [signal], setup, {"engine_version": "v2"}

    import core.strategy_blueprint_v2.runtime as v2_runtime

    monkeypatch.setattr(v2_runtime, "generate_blueprint_signals_v2", fake_v2)

    start = datetime(2026, 2, 27, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(10, start, 1440, 1.0),
        "H4": _mk_df(10, start, 240, 1.0),
        "H1": _mk_df(10, start, 60, 1.0),
        "M15": _mk_df(10, start, 15, 1.0),
    }
    signals, setup = rb.generate_runtime_signals(
        symbol="USDJPY",
        frames_by_tf=frames,
        cfg=_cfg("v2_active", candle_audit_enabled=False),
    )
    diag = rb.snapshot_blueprint_diagnostics()
    assert len(signals) == 1
    assert setup.status == "EXECUTE_READY"
    assert diag["engine_version"] == "v2_active"
    assert diag["module_snapshots"] == {}


def test_active_candle_audit_row_reads_v2_setup_shape(monkeypatch):
    def fake_v2(**kwargs):
        signal = Signal(
            symbol="USDJPY",
            direction="sell",
            entry_price=1.2,
            sl=1.21,
            tp=1.18,
            confidence_score=90.0,
            setup_type="BLUEPRINT_V2",
        )
        setattr(signal, "tp_targets", [1.18, 1.17, 1.16])
        setattr(signal, "risk_scale_factor", 0.75)
        setattr(signal, "entry_anchor_mode", "FUSION_AVANDRA")
        setattr(signal, "signal_id", "bpv2-test")
        setattr(signal, "blueprint_rr", 2.0)
        setup = FusionSetup(
            status="EXECUTE_READY",
            symbol="USDJPY",
            ts_utc=1_700_000_000,
            side="SELL",
            regime_class="trend",
            entry=1.2,
            entry_zone=EntryZone(top=1.2002, bottom=1.1998, source="AVANDRA_M15_OB_FVG"),
            sl=1.21,
            sl_source="GHOST_M15",
            tp=[1.18, 1.17, 1.16],
            tp_sources=["WALL_PROJECTED_PATH", "WALL_POOL_SSL", "WALL_POOL_SSL"],
            rr=2.0,
            size_factor=0.75,
            reasons=[],
            metadata={"avandra_score": 90},
        )
        diag = {
            "engine_version": "v2",
            "context": {
                "itee": {"trend_phase": "Strong", "combined_bias": "Bearish_Trend", "entry_reason": "TREND_ALIGNED"},
                "avandra": {"status": "SET-READY", "side": "SELL", "score": 90, "h4_zone": "PREMIUM"},
                "ghost": {"selected_sl": 1.21, "blocking_reason": "OK"},
                "wall": {"targets": [{"price": 1.18, "source": "WALL_PROJECTED_PATH"}]},
            },
            "setup": setup.to_dict(),
            "emitted_signal_snapshot": {
                "direction": "sell",
                "entry": 1.2,
                "sl": 1.21,
                "tp1": 1.18,
                "rr": 2.0,
                "setup_rr": 2.0,
                "risk_scale_factor": 0.75,
                "signal_id": "bpv2-test",
                "entry_anchor_mode": "FUSION_AVANDRA",
            },
        }
        return [signal], setup, diag

    import core.strategy_blueprint_v2.runtime as v2_runtime

    monkeypatch.setattr(v2_runtime, "generate_blueprint_signals_v2", fake_v2)

    start = datetime(2026, 2, 27, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(10, start, 1440, 1.0),
        "H4": _mk_df(10, start, 240, 1.0),
        "H1": _mk_df(10, start, 60, 1.0),
        "M15": _mk_df(10, start, 15, 1.0),
    }
    rb.generate_runtime_signals(symbol="USDJPY", frames_by_tf=frames, cfg=_cfg("v2_active"))
    row = build_candle_audit_row(
        rb.snapshot_blueprint_diagnostics(),
        bar_time=frames["M15"]["time"].iat[-1].isoformat(),
        symbol="USDJPY",
    )
    assert row["engine_version"] == "v2_active"
    assert row["orchestrator_state"] == "EXECUTE_READY"
    assert row["ghost_sl"] == 1.21
    assert row["itee_phase"] == "Strong"


def test_build_emitted_signal_snapshot_keeps_none_tp_targets():
    signal = Signal(
        symbol="USDJPY",
        direction="buy",
        entry_price=1.1,
        sl=1.09,
        tp=1.12,
        confidence_score=80.0,
        setup_type="BLUEPRINT",
    )
    setattr(signal, "tp_targets", [1.12, None, 1.14])
    snapshot = build_emitted_signal_snapshot(signal)
    assert snapshot["tp_targets"] == [1.12, None, 1.14]


def test_v2_emit_signal_assigns_stable_rearm_and_setup_family_keys():
    import core.strategy_blueprint_v2.runtime as v2_runtime

    setup = FusionSetup(
        status="EXECUTE_READY",
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        side="BUY",
        regime_class="trend",
        entry=156.455,
        entry_zone=EntryZone(top=156.50, bottom=156.40, source="AVANDRA_M15_OB_FVG"),
        sl=156.18,
        sl_source="GHOST_M15",
        tp=[156.988, 157.20, 157.40],
        tp_sources=["WALL_PROJECTED_PATH", "WALL_POOL_BSL", "WALL_POOL_BSL"],
        rr=1.9,
        size_factor=0.75,
        reasons=[],
        metadata={"avandra_score": 69},
    )
    setup_shifted = FusionSetup(
        status="EXECUTE_READY",
        symbol="USDJPY",
        ts_utc=1_700_000_900,
        side="BUY",
        regime_class="trend",
        entry=156.6555,
        entry_zone=EntryZone(top=156.6630, bottom=156.6480, source="AVANDRA_M15_OB_FVG"),
        sl=156.382,
        sl_source="GHOST_M15",
        tp=[156.988, 157.20, 157.40],
        tp_sources=["WALL_PROJECTED_PATH", "WALL_POOL_BSL", "WALL_POOL_BSL"],
        rr=1.2,
        size_factor=0.75,
        reasons=[],
        metadata={"avandra_score": 69},
    )
    signal_a = v2_runtime._emit_signal(
        setup,
        symbol="USDJPY",
        bar_time=datetime(2026, 2, 9, 12, 15, tzinfo=timezone.utc),
        actual_itee=None,
        actual_avandra=None,
        tick_size=0.001,
    )
    signal_b = v2_runtime._emit_signal(
        setup_shifted,
        symbol="USDJPY",
        bar_time=datetime(2026, 2, 9, 14, 15, tzinfo=timezone.utc),
        actual_itee=None,
        actual_avandra=None,
        tick_size=0.001,
    )

    assert signal_a is not None
    assert signal_b is not None
    assert getattr(signal_a, "rearm_key", "")
    assert getattr(signal_a, "setup_family_key", "")
    assert getattr(signal_a, "rearm_key", "") == getattr(signal_b, "rearm_key", "")
    assert getattr(signal_a, "setup_family_key", "") == getattr(signal_b, "setup_family_key", "")


def test_build_emitted_signal_snapshot_includes_rearm_identity_fields():
    signal = Signal(
        symbol="USDJPY",
        direction="buy",
        entry_price=1.1,
        sl=1.09,
        tp=1.12,
        confidence_score=80.0,
        setup_type="BLUEPRINT_V2",
    )
    setattr(signal, "signal_id", "bpv2-test")
    setattr(signal, "rearm_key", "USDJPY|BUY|BLUEPRINT_V2")
    setattr(signal, "setup_family_key", "USDJPY|BUY|BLUEPRINT_V2")
    snapshot = build_emitted_signal_snapshot(signal)
    assert snapshot["rearm_key"] == "USDJPY|BUY|BLUEPRINT_V2"
    assert snapshot["setup_family_key"] == "USDJPY|BUY|BLUEPRINT_V2"


def test_shadow_candle_audit_row_includes_shadow_payload(monkeypatch):
    def fake_v1(**kwargs):
        signal = Signal(
            symbol="USDJPY",
            direction="buy",
            entry_price=1.1,
            sl=1.09,
            tp=1.12,
            confidence_score=80.0,
            setup_type="BLUEPRINT",
        )
        setup = type("Setup", (), {"state": "EXECUTE_READY"})()
        rb._set_blueprint_diag(
            detected_count=1,
            accepted_count=1,
            state="EXECUTE_READY",
            reason="SIGNAL_ACCEPTED",
            symbol="USDJPY",
            emitted_signal_snapshot={"direction": "buy", "entry": 1.1, "sl": 1.09, "tp1": 1.12},
        )
        return [signal], setup

    def fake_v2(**kwargs):
        setup = FusionSetup(
            status="SETUP_READY",
            symbol="USDJPY",
            ts_utc=1_700_000_000,
            side="BUY",
            regime_class="pullback",
            entry=1.101,
            entry_zone=EntryZone(top=1.1012, bottom=1.1008, source="AVANDRA_M15_OB_FVG"),
            sl=1.091,
            sl_source="GHOST_M15",
            tp=[1.121, None, None],
            tp_sources=["WALL_PROJECTED_PATH", "NONE", "NONE"],
            rr=0.8,
            size_factor=0.75,
            reasons=["RR_BELOW_FLOOR"],
            metadata={"avandra_score": 82},
        )
        return [], setup, {"engine_version": "v2", "context": {"itee": {}, "avandra": {}, "ghost": {}, "wall": {}}, "setup": setup.to_dict()}

    monkeypatch.setattr(rb, "generate_blueprint_signals", fake_v1)
    import core.strategy_blueprint_v2.runtime as v2_runtime

    monkeypatch.setattr(v2_runtime, "generate_blueprint_signals_v2", fake_v2)

    start = datetime(2026, 2, 27, tzinfo=timezone.utc)
    frames = {
        "D1": _mk_df(10, start, 1440, 1.0),
        "H4": _mk_df(10, start, 240, 1.0),
        "H1": _mk_df(10, start, 60, 1.0),
        "M15": _mk_df(10, start, 15, 1.0),
    }
    rb.generate_runtime_signals(symbol="USDJPY", frames_by_tf=frames, cfg=_cfg("v2_shadow"))
    row = build_candle_audit_row(
        rb.snapshot_blueprint_diagnostics(),
        bar_time=frames["M15"]["time"].iat[-1].isoformat(),
        symbol="USDJPY",
    )
    assert row["engine_version"] == "v2_shadow"
    assert row["shadow_v1_state"] == "EXECUTE_READY"
    assert row["shadow_v2_state"] == "SETUP_READY"
    assert row["shadow_accepted_changed"] is True
    assert "RR_BELOW_FLOOR" in row["shadow_diff_json"]


def test_actual_module_results_cache_reuses_itee_and_wall(monkeypatch):
    import logging
    import core.strategy_blueprint_v2.runtime as v2_runtime

    v2_runtime._MODULE_DICT_CACHE.clear()
    v2_runtime._ITEE_RESULT_CACHE.clear()
    v2_runtime._WALL_RESULT_CACHE.clear()

    calls = {"itee": 0, "wall": 0}

    def fake_itee(*args, **kwargs):
        calls["itee"] += 1
        return object()

    def fake_wall(*args, **kwargs):
        calls["wall"] += 1
        return object()

    monkeypatch.setattr(v2_runtime, "analyze_itee", fake_itee)
    monkeypatch.setattr(v2_runtime, "analyze_avandra", lambda *args, **kwargs: None)
    monkeypatch.setattr(v2_runtime, "compute_sl_package", lambda *args, **kwargs: None)
    monkeypatch.setattr(v2_runtime, "analyze_4h_context", fake_wall)

    bundle = DataBundle(
        asset="USDJPY",
        timeframes={
            "D1": _mk_candles(10, 1_700_000_000, 86_400, 150.0),
            "H4": _mk_candles(20, 1_700_000_000, 14_400, 150.0),
            "H1": _mk_candles(30, 1_700_000_000, 3_600, 150.0),
            "M15": _mk_candles(40, 1_700_000_000, 900, 150.0),
        },
        meta=DataBundleMeta(tick_size=0.001, pip_size=0.01, exclude_last_unclosed=False),
    )
    cfg = {
        "strategy_blueprint": {"enabled": True, "engine_version": "v2_active"},
        "itee": {"min_candles": 200, "recommended_candles": 500},
        "wall_hunter": {"top_k_liquidity": 10},
        "avandra": {},
    }

    v2_runtime._actual_module_results(bundle, cfg, logger=logging.getLogger(__name__))
    v2_runtime._actual_module_results(bundle, cfg, logger=logging.getLogger(__name__))

    assert calls["itee"] == 1
    assert calls["wall"] == 1


def test_actual_module_results_excludes_open_higher_tf_candle_for_itee_and_wall(monkeypatch):
    import logging
    import core.strategy_blueprint_v2.runtime as v2_runtime

    v2_runtime._MODULE_DICT_CACHE.clear()
    v2_runtime._ITEE_RESULT_CACHE.clear()
    v2_runtime._WALL_RESULT_CACHE.clear()

    captured: dict[str, object] = {}

    def fake_itee(d1, h4, h1, **kwargs):
        captured["itee_lengths"] = (len(d1), len(h4), len(h1))
        return object()

    def fake_wall(h4, **kwargs):
        captured["wall_length"] = len(h4)
        return object()

    monkeypatch.setattr(v2_runtime, "analyze_itee", fake_itee)
    monkeypatch.setattr(v2_runtime, "analyze_avandra", lambda *args, **kwargs: None)
    monkeypatch.setattr(v2_runtime, "compute_sl_package", lambda *args, **kwargs: None)
    monkeypatch.setattr(v2_runtime, "analyze_4h_context", fake_wall)

    bundle = DataBundle(
        asset="USDJPY",
        timeframes={
            "D1": _mk_candles(10, 1_700_000_000, 86_400, 150.0),
            "H4": _mk_candles(20, 1_700_000_000, 14_400, 150.0),
            "H1": _mk_candles(30, 1_700_000_000, 3_600, 150.0),
            "M15": _mk_candles(40, 1_700_000_000, 900, 150.0),
        },
        meta=DataBundleMeta(tick_size=0.001, pip_size=0.01, exclude_last_unclosed=False),
    )
    cfg = {
        "strategy_blueprint": {"enabled": True, "engine_version": "v2_active"},
        "itee": {"min_candles": 200, "recommended_candles": 500},
        "wall_hunter": {"top_k_liquidity": 10},
        "avandra": {},
    }

    v2_runtime._actual_module_results(bundle, cfg, logger=logging.getLogger(__name__))

    assert captured["itee_lengths"] == (9, 19, 29)
    assert captured["wall_length"] == 19


def test_actual_module_results_respects_avandra_threshold_from_config(monkeypatch):
    import logging
    import core.strategy_blueprint_v2.runtime as v2_runtime

    captured: dict[str, object] = {}

    monkeypatch.setattr(v2_runtime, "analyze_itee", lambda *args, **kwargs: None)
    monkeypatch.setattr(v2_runtime, "analyze_4h_context", lambda *args, **kwargs: None)
    monkeypatch.setattr(v2_runtime, "compute_sl_package", lambda *args, **kwargs: None)

    def fake_avandra(*args, **kwargs):
        captured["set_ready_threshold"] = kwargs.get("set_ready_threshold")
        captured["a_plus_threshold"] = kwargs.get("a_plus_threshold")
        return None

    monkeypatch.setattr(v2_runtime, "analyze_avandra", fake_avandra)

    bundle = DataBundle(
        asset="USDJPY",
        timeframes={
            "D1": _mk_candles(10, 1_700_000_000, 86_400, 150.0),
            "H4": _mk_candles(20, 1_700_000_000, 14_400, 150.0),
            "H1": _mk_candles(30, 1_700_000_000, 3_600, 150.0),
            "M15": _mk_candles(40, 1_700_000_000, 900, 150.0),
        },
        meta=DataBundleMeta(tick_size=0.001, pip_size=0.01, exclude_last_unclosed=False),
    )
    cfg = {
        "strategy_blueprint": {"enabled": True, "engine_version": "v2_active"},
        "itee": {"min_candles": 200, "recommended_candles": 500},
        "avandra": {"set_ready_threshold": 65, "a_plus_threshold": 90},
        "wall_hunter": {"top_k_liquidity": 10},
    }

    v2_runtime._actual_module_results(bundle, cfg, logger=logging.getLogger(__name__))

    assert captured["set_ready_threshold"] == 65
    assert captured["a_plus_threshold"] == 90


def test_actual_module_results_passes_itee_direction_hint_to_avandra(monkeypatch):
    import logging
    import core.strategy_blueprint_v2.runtime as v2_runtime

    v2_runtime._MODULE_DICT_CACHE.clear()
    v2_runtime._ITEE_RESULT_CACHE.clear()
    v2_runtime._WALL_RESULT_CACHE.clear()

    captured: dict[str, object] = {}

    monkeypatch.setattr(v2_runtime, "analyze_4h_context", lambda *args, **kwargs: None)
    monkeypatch.setattr(v2_runtime, "compute_sl_package", lambda *args, **kwargs: None)

    def fake_itee(*args, **kwargs):
        return type(
            "ITEEObj",
            (),
            {
                "mtf_bias": type(
                    "MTFObj",
                    (),
                    {
                        "combined_bias": "Bullish_Trend",
                        "entry_reason": "TREND_ALIGNED",
                        "entry_ready": True,
                        "D1": "UP",
                    },
                )(),
                "flags": type(
                    "FlagsObj",
                    (),
                    {
                        "data_error": False,
                        "choppy": False,
                        "uncertain": False,
                        "no_trade": False,
                        "reason": "OK",
                    },
                )(),
                "trend_phase": "Strong",
                "trend_exhaustion_score": 20.0,
            },
        )()

    def fake_avandra(*args, **kwargs):
        captured["direction_hint"] = kwargs.get("direction_hint")
        return None

    monkeypatch.setattr(v2_runtime, "analyze_itee", fake_itee)
    monkeypatch.setattr(v2_runtime, "analyze_avandra", fake_avandra)

    bundle = DataBundle(
        asset="USDJPY",
        timeframes={
            "D1": _mk_candles(10, 1_700_000_000, 86_400, 150.0),
            "H4": _mk_candles(20, 1_700_000_000, 14_400, 150.0),
            "H1": _mk_candles(30, 1_700_000_000, 3_600, 150.0),
            "M15": _mk_candles(40, 1_700_000_000, 900, 150.0),
        },
        meta=DataBundleMeta(tick_size=0.001, pip_size=0.01, exclude_last_unclosed=False),
    )
    cfg = {
        "strategy_blueprint": {"enabled": True, "engine_version": "v2_active"},
        "itee": {"min_candles": 200, "recommended_candles": 500},
        "avandra": {},
        "wall_hunter": {"top_k_liquidity": 10},
    }

    v2_runtime._actual_module_results(bundle, cfg, logger=logging.getLogger(__name__))

    assert captured["direction_hint"] == "BUY"
