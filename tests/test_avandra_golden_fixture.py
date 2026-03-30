from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from core.avandra_v9.engine import analyze_avandra
from core.avandra_v9.models import POIZone
from core.avandra_v9.trap_engine import DisplacementResult, SweepResult


TEHRAN = timezone(timedelta(minutes=210))


def _ts_tehran(y: int, m: int, d: int, hh: int, mm: int) -> int:
    local = datetime(y, m, d, hh, mm, tzinfo=TEHRAN)
    return int(local.astimezone(timezone.utc).timestamp())


def _build_h4_fixture() -> list[dict]:
    # Monotonic range: low=1.0700, high=1.0900 => midpoint=1.0800
    out = []
    base_ts = _ts_tehran(2026, 2, 22, 0, 0)
    for i in range(20):
        low = 1.0700 + (0.0005 * i)
        high = low + 0.0020
        close = low + 0.0012
        if i == 19:
            close = 1.0860
            high = 1.0900
            low = 1.0700
        out.append(
            {
                "timestamp": base_ts + i * 14400,
                "open": low + 0.0006,
                "high": high,
                "low": low,
                "close": close,
                "volume": 100 + i,
                "delta": None,
            }
        )
    return out


def _build_h1_fixture() -> list[dict]:
    out = []
    base_ts = _ts_tehran(2026, 2, 25, 0, 0)
    for i in range(30):
        o = 1.0830 + (0.00003 * i)
        out.append(
            {
                "timestamp": base_ts + i * 3600,
                "open": o,
                "high": o + 0.0005,
                "low": o - 0.0004,
                "close": o + 0.0001,
                "volume": 80 + i,
                "delta": None,
            }
        )
    return out


def _build_m15_fixture() -> list[dict]:
    out = []
    base_ts = _ts_tehran(2026, 2, 26, 3, 30)

    asia_closes = [
        1.08450,
        1.08458,
        1.08498,
        1.08505,
        1.08512,
        1.08520,
        1.085410526,
        1.08560,
    ]

    for i in range(60):
        ts = base_ts + i * 900
        if i < len(asia_closes):
            c = asia_closes[i]
            o = c - 0.00004
            h = c + 0.00009 + (i * 0.00001)
            l = c - 0.00009 - (i * 0.00001)
            v = 100 + i
            d = 100.0 + i
        else:
            c = 1.08510 + ((i % 5) * 0.00003)
            o = c - 0.00002
            h = c + 0.00022 + ((i % 3) * 0.00001)
            l = c - 0.00022 - ((i % 4) * 0.00001)
            v = 105 + (i % 7)
            d = 120.0 + (i % 15)

        # Sweep candle at 16:30 Tehran (index 52)
        if i == 52:
            o = 1.08570
            h = 1.08650
            l = 1.08490
            c = 1.08520
            v = 130.0
            d = 800.0
        # Trigger candle at 16:45 Tehran (index 53)
        if i == 53:
            o = 1.08520
            h = 1.08540
            l = 1.08390
            c = 1.08400
            v = 300.0
            d = -1200.0

        out.append(
            {
                "timestamp": ts,
                "open": o,
                "high": h,
                "low": l,
                "close": c,
                "volume": v,
                "delta": d,
            }
        )
    return out


def test_avandra_golden_fixture_score_and_levels(monkeypatch):
    h4 = _build_h4_fixture()
    h1 = _build_h1_fixture()
    m15 = _build_m15_fixture()

    # Keep fixture deterministic for SCORING target=95.
    def _stub_resolve_poi(*_args, **_kwargs):
        zone = POIZone(top=1.0850, bottom=1.0846, tf="M15", kind="OB_FVG", direction="SELL")
        return {
            "selected": zone,
            "h1_zone": zone,
            "m15_zone": zone,
            "confluence": True,
            "confluence_points": 5.0,
        }

    def _stub_asia_core(*_args, **_kwargs):
        return {
            "ok": True,
            "day_tehran": "2026-02-26",
            "count": 22,
            "core_high": 1.0854,
            "core_low": 1.0846,
            "core_mid": 1.0850,
            "asia_high": 1.0858,
            "asia_low": 1.0842,
        }

    def _stub_sweep(*_args, **_kwargs):
        return SweepResult(
            valid=True,
            side="SELL",
            sweep_index=52,
            liquidity_swept=1.0865,
            sweep_high=1.0865,
            sweep_low=1.0849,
            reference_high=1.0858,
            reference_low=1.0842,
            epsilon=0.00007,
            eqh_bonus_applied=False,
            component_points=20.0,
            reason="SWEEP_ABOVE_RECLAIM_FAIL",
        )

    monkeypatch.setattr("core.avandra_v9.engine.resolve_poi", _stub_resolve_poi)
    monkeypatch.setattr("core.avandra_v9.engine.compute_asia_liquidity_core", _stub_asia_core)
    monkeypatch.setattr("core.avandra_v9.engine.detect_sweep_candidates", lambda *_args, **_kwargs: [_stub_sweep()])

    res = analyze_avandra("EURUSD", h4, h1, m15, exclude_last_candle=False)
    data = res.to_dict()

    assert data["trap_info"]["confidence_score"] == 95
    assert data["execution"]["status"] == "SET-READY"
    assert data["execution"]["side"] == "SELL"
    assert abs(float(data["levels"]["asia_core"]["high"]) - 1.0854) < 1e-9
    assert abs(float(data["levels"]["asia_core"]["low"]) - 1.0846) < 1e-9
    # TP2 must be H4 midpoint.
    assert abs(float(data["execution"]["tp"][1]) - 1.0800) < 1e-9
    # For SELL: SL must stay above sweep high + epsilon.
    sweep_high = 1.08650
    eps = float(data["metrics"]["sweep_eps"])
    assert float(data["execution"]["sl"]) > (sweep_high + eps)


def test_analyze_avandra_accepts_attribute_style_candles(monkeypatch):
    h4 = [SimpleNamespace(ts_utc=row["timestamp"], **{k: v for k, v in row.items() if k != "timestamp"}) for row in _build_h4_fixture()]
    h1 = [SimpleNamespace(ts_utc=row["timestamp"], **{k: v for k, v in row.items() if k != "timestamp"}) for row in _build_h1_fixture()]
    m15 = [SimpleNamespace(ts_utc=row["timestamp"], **{k: v for k, v in row.items() if k != "timestamp"}) for row in _build_m15_fixture()]

    def _stub_resolve_poi(*_args, **_kwargs):
        zone = POIZone(top=1.0850, bottom=1.0846, tf="M15", kind="OB_FVG", direction="SELL")
        return {
            "selected": zone,
            "h1_zone": zone,
            "m15_zone": zone,
            "confluence": True,
            "confluence_points": 5.0,
        }

    def _stub_asia_core(*_args, **_kwargs):
        return {
            "ok": True,
            "day_tehran": "2026-02-26",
            "count": 22,
            "core_high": 1.0854,
            "core_low": 1.0846,
            "core_mid": 1.0850,
            "asia_high": 1.0858,
            "asia_low": 1.0842,
        }

    def _stub_sweep(*_args, **_kwargs):
        return SweepResult(
            valid=True,
            side="SELL",
            sweep_index=52,
            liquidity_swept=1.0865,
            sweep_high=1.0865,
            sweep_low=1.0849,
            reference_high=1.0858,
            reference_low=1.0842,
            epsilon=0.00007,
            eqh_bonus_applied=False,
            component_points=20.0,
            reason="SWEEP_ABOVE_RECLAIM_FAIL",
        )

    monkeypatch.setattr("core.avandra_v9.engine.resolve_poi", _stub_resolve_poi)
    monkeypatch.setattr("core.avandra_v9.engine.compute_asia_liquidity_core", _stub_asia_core)
    monkeypatch.setattr("core.avandra_v9.engine.detect_sweep_candidates", lambda *_args, **_kwargs: [_stub_sweep()])

    res = analyze_avandra("EURUSD", h4, h1, m15, exclude_last_candle=False)

    assert res.execution.status == "SET-READY"
    assert res.execution.side == "SELL"


def test_analyze_avandra_marks_conditional_for_bearish_h4_bullish_h1_conflict(monkeypatch):
    h4 = _build_h4_fixture()
    h1 = _build_h1_fixture()
    m15 = _build_m15_fixture()

    def _stub_h4_zone(*_args, **_kwargs):
        return {
            "zone": "PREMIUM",
            "bias": "BEARISH",
            "range_high": 1.0900,
            "range_low": 1.0700,
            "midpoint": 1.0800,
            "range": 0.0200,
            "trend_label": "BEARISH",
        }

    def _stub_resolve_poi(*_args, **_kwargs):
        zone = POIZone(top=1.0850, bottom=1.0846, tf="M15", kind="OB_FVG", direction="SELL")
        return {
            "selected": zone,
            "h1_zone": zone,
            "m15_zone": zone,
            "confluence": True,
            "confluence_points": 5.0,
        }

    def _stub_asia_core(*_args, **_kwargs):
        return {
            "ok": True,
            "day_tehran": "2026-02-26",
            "count": 22,
            "core_high": 1.0854,
            "core_low": 1.0846,
            "core_mid": 1.0850,
            "asia_high": 1.0858,
            "asia_low": 1.0842,
        }

    def _stub_sweep(*_args, **_kwargs):
        return SweepResult(
            valid=True,
            side="SELL",
            sweep_index=52,
            liquidity_swept=1.0865,
            sweep_high=1.0865,
            sweep_low=1.0849,
            reference_high=1.0858,
            reference_low=1.0842,
            epsilon=0.00007,
            eqh_bonus_applied=False,
            component_points=20.0,
            reason="SWEEP_ABOVE_RECLAIM_FAIL",
        )

    monkeypatch.setattr("core.avandra_v9.engine.classify_h4_zone", _stub_h4_zone)
    monkeypatch.setattr("core.avandra_v9.engine.infer_trend_label", lambda *_args, **_kwargs: "BULLISH")
    monkeypatch.setattr("core.avandra_v9.engine.resolve_poi", _stub_resolve_poi)
    monkeypatch.setattr("core.avandra_v9.engine.compute_asia_liquidity_core", _stub_asia_core)
    monkeypatch.setattr("core.avandra_v9.engine.detect_sweep_candidates", lambda *_args, **_kwargs: [_stub_sweep()])
    monkeypatch.setattr(
        "core.avandra_v9.engine.detect_displacement",
        lambda *_args, **_kwargs: SimpleNamespace(
            valid=True,
            trigger_index=53,
            body_ratio=0.8,
            body_size=0.0012,
            vol_mult=2.2,
            reason="TRIGGER_CONFIRMED",
        ),
    )
    monkeypatch.setattr("core.avandra_v9.engine.detect_delta_flip", lambda *_args, **_kwargs: "NO")

    res = analyze_avandra("EURUSD", h4, h1, m15, exclude_last_candle=False)

    assert res.execution.status == "CONDITIONAL"
    assert res.execution.side == "SELL"


def test_analyze_avandra_prefers_latest_same_side_sweep_with_valid_trigger(monkeypatch):
    h4 = _build_h4_fixture()
    h1 = _build_h1_fixture()
    m15 = _build_m15_fixture()

    def _stub_h4_zone(*_args, **_kwargs):
        return {
            "zone": "PREMIUM",
            "bias": "BULLISH",
            "range_high": 1.0900,
            "range_low": 1.0700,
            "midpoint": 1.0800,
            "range": 0.0200,
            "trend_label": "BULLISH",
        }

    def _stub_h1_trend(*_args, **_kwargs):
        return "BULLISH"

    def _stub_resolve_poi(*_args, **_kwargs):
        zone = POIZone(top=1.0850, bottom=1.0846, tf="M15", kind="OB_FVG", direction="BUY")
        return {
            "selected": zone,
            "h1_zone": zone,
            "m15_zone": zone,
            "confluence": True,
            "confluence_points": 5.0,
        }

    def _stub_asia_core(*_args, **_kwargs):
        return {
            "ok": True,
            "day_tehran": "2026-02-26",
            "count": 22,
            "core_high": 1.0854,
            "core_low": 1.0846,
            "core_mid": 1.0850,
            "asia_high": 1.0858,
            "asia_low": 1.0842,
        }

    late = SweepResult(
        valid=True,
        side="BUY",
        sweep_index=53,
        liquidity_swept=1.0841,
        sweep_high=1.0850,
        sweep_low=1.0841,
        reference_high=1.0858,
        reference_low=1.0842,
        epsilon=0.00007,
        eqh_bonus_applied=False,
        component_points=20.0,
        reason="SWEEP_BELOW_RECLAIM_WIN",
    )
    earlier = SweepResult(
        valid=True,
        side="BUY",
        sweep_index=52,
        liquidity_swept=1.0840,
        sweep_high=1.0849,
        sweep_low=1.0840,
        reference_high=1.0858,
        reference_low=1.0842,
        epsilon=0.00007,
        eqh_bonus_applied=False,
        component_points=20.0,
        reason="SWEEP_BELOW_RECLAIM_WIN",
    )

    def _stub_detect_displacement(_frame, *, start_index, **_kwargs):
        if int(start_index) == 53:
            return DisplacementResult(False, None, 0.0, 0.0, 0.0, reason="NO_TRIGGER")
        return DisplacementResult(True, 55, 0.74, 0.0012, 1.8, reason="TRIGGER_CONFIRMED")

    monkeypatch.setattr("core.avandra_v9.engine.classify_h4_zone", _stub_h4_zone)
    monkeypatch.setattr("core.avandra_v9.engine.infer_trend_label", _stub_h1_trend)
    monkeypatch.setattr("core.avandra_v9.engine.resolve_poi", _stub_resolve_poi)
    monkeypatch.setattr("core.avandra_v9.engine.compute_asia_liquidity_core", _stub_asia_core)
    monkeypatch.setattr("core.avandra_v9.engine.detect_sweep_candidates", lambda *_args, **_kwargs: [late, earlier])
    monkeypatch.setattr("core.avandra_v9.engine.detect_displacement", _stub_detect_displacement)

    res = analyze_avandra("EURUSD", h4, h1, m15, exclude_last_candle=False, direction_hint="BUY")

    assert res.execution.status == "SET-READY"
    assert res.execution.side == "BUY"
    assert res.flags.reason == "OK"


def test_analyze_avandra_marks_conditional_when_side_opposes_aligned_bullish_trend(monkeypatch):
    h4 = _build_h4_fixture()
    h1 = _build_h1_fixture()
    m15 = _build_m15_fixture()

    def _stub_h4_zone(*_args, **_kwargs):
        return {
            "zone": "PREMIUM",
            "bias": "BULLISH",
            "range_high": 1.0900,
            "range_low": 1.0700,
            "midpoint": 1.0800,
            "range": 0.0200,
            "trend_label": "BULLISH",
        }

    def _stub_resolve_poi(*_args, **_kwargs):
        zone = POIZone(top=1.0850, bottom=1.0846, tf="M15", kind="OB_FVG", direction="SELL")
        return {
            "selected": zone,
            "h1_zone": zone,
            "m15_zone": zone,
            "confluence": True,
            "confluence_points": 5.0,
        }

    def _stub_asia_core(*_args, **_kwargs):
        return {
            "ok": True,
            "day_tehran": "2026-02-26",
            "count": 22,
            "core_high": 1.0854,
            "core_low": 1.0846,
            "core_mid": 1.0850,
            "asia_high": 1.0858,
            "asia_low": 1.0842,
        }

    def _stub_sweep(*_args, **_kwargs):
        return SweepResult(
            valid=True,
            side="SELL",
            sweep_index=52,
            liquidity_swept=1.0865,
            sweep_high=1.0865,
            sweep_low=1.0849,
            reference_high=1.0858,
            reference_low=1.0842,
            epsilon=0.00007,
            eqh_bonus_applied=False,
            component_points=20.0,
            reason="SWEEP_ABOVE_RECLAIM_FAIL",
        )

    monkeypatch.setattr("core.avandra_v9.engine.classify_h4_zone", _stub_h4_zone)
    monkeypatch.setattr("core.avandra_v9.engine.infer_trend_label", lambda *_args, **_kwargs: "BULLISH")
    monkeypatch.setattr("core.avandra_v9.engine.resolve_poi", _stub_resolve_poi)
    monkeypatch.setattr("core.avandra_v9.engine.compute_asia_liquidity_core", _stub_asia_core)
    monkeypatch.setattr("core.avandra_v9.engine.detect_sweep_candidates", lambda *_args, **_kwargs: [_stub_sweep()])
    monkeypatch.setattr(
        "core.avandra_v9.engine.detect_displacement",
        lambda *_args, **_kwargs: SimpleNamespace(
            valid=True,
            trigger_index=53,
            body_ratio=0.8,
            body_size=0.0012,
            vol_mult=2.2,
            reason="TRIGGER_CONFIRMED",
        ),
    )
    monkeypatch.setattr("core.avandra_v9.engine.detect_delta_flip", lambda *_args, **_kwargs: "NO")

    res = analyze_avandra("EURUSD", h4, h1, m15, exclude_last_candle=False)

    assert res.execution.status == "CONDITIONAL"
    assert res.execution.side == "SELL"
    assert abs(float(res.execution.size_factor) - 0.5) < 1e-9
    assert res.flags.reason == "MTF_CONFLICT_H4_BULLISH_H1_BULLISH"


def test_analyze_avandra_does_not_promote_no_trigger_to_conditional(monkeypatch):
    h4 = _build_h4_fixture()
    h1 = _build_h1_fixture()
    m15 = _build_m15_fixture()

    def _stub_h4_zone(*_args, **_kwargs):
        return {
            "zone": "DISCOUNT",
            "bias": "BULLISH",
            "range_high": 1.0900,
            "range_low": 1.0700,
            "midpoint": 1.0800,
            "range": 0.0200,
            "trend_label": "BULLISH",
        }

    def _stub_resolve_poi(*_args, **_kwargs):
        zone = POIZone(top=1.0754, bottom=1.0750, tf="M15", kind="OB_FVG", direction="BUY")
        return {
            "selected": zone,
            "h1_zone": zone,
            "m15_zone": zone,
            "confluence": True,
            "confluence_points": 5.0,
        }

    def _stub_asia_core(*_args, **_kwargs):
        return {
            "ok": True,
            "day_tehran": "2026-02-26",
            "count": 22,
            "core_high": 1.0758,
            "core_low": 1.0750,
            "core_mid": 1.0754,
            "asia_high": 1.0761,
            "asia_low": 1.0746,
        }

    def _stub_sweep(*_args, **_kwargs):
        return SweepResult(
            valid=True,
            side="BUY",
            sweep_index=52,
            liquidity_swept=1.0745,
            sweep_high=1.0760,
            sweep_low=1.0745,
            reference_high=1.0761,
            reference_low=1.0746,
            epsilon=0.00007,
            eqh_bonus_applied=False,
            component_points=20.0,
            reason="SWEEP_BELOW_RECLAIM_FAIL",
        )

    monkeypatch.setattr("core.avandra_v9.engine.classify_h4_zone", _stub_h4_zone)
    monkeypatch.setattr("core.avandra_v9.engine.infer_trend_label", lambda *_args, **_kwargs: "BEARISH")
    monkeypatch.setattr("core.avandra_v9.engine.resolve_poi", _stub_resolve_poi)
    monkeypatch.setattr("core.avandra_v9.engine.compute_asia_liquidity_core", _stub_asia_core)
    monkeypatch.setattr("core.avandra_v9.engine.detect_sweep_candidates", lambda *_args, **_kwargs: [_stub_sweep()])
    monkeypatch.setattr(
        "core.avandra_v9.engine.detect_displacement",
        lambda *_args, **_kwargs: SimpleNamespace(
            valid=False,
            trigger_index=None,
            body_ratio=0.0,
            body_size=0.0,
            vol_mult=0.8,
            reason="NO_TRIGGER",
        ),
    )
    monkeypatch.setattr("core.avandra_v9.engine.detect_delta_flip", lambda *_args, **_kwargs: "NO")

    res = analyze_avandra("EURUSD", h4, h1, m15, exclude_last_candle=False)

    assert res.execution.status == "OBSERVATION"
    assert res.execution.side == "BUY"
    assert abs(float(res.execution.size_factor) - 1.0) < 1e-9
    assert res.flags.reason == "NO_TRIGGER"


def test_analyze_avandra_direction_hint_blocks_zone_based_opposite_side(monkeypatch):
    h4 = _build_h4_fixture()
    h1 = _build_h1_fixture()
    m15 = _build_m15_fixture()

    def _stub_h4_zone(*_args, **_kwargs):
        return {
            "zone": "DISCOUNT",
            "bias": "BULLISH",
            "range_high": 1.0900,
            "range_low": 1.0700,
            "midpoint": 1.0800,
            "range": 0.0200,
            "trend_label": "BULLISH",
        }

    def _stub_resolve_poi(*_args, **_kwargs):
        zone = POIZone(top=1.0754, bottom=1.0750, tf="M15", kind="OB_FVG", direction="SELL")
        return {
            "selected": zone,
            "h1_zone": zone,
            "m15_zone": zone,
            "confluence": True,
            "confluence_points": 5.0,
        }

    def _stub_asia_core(*_args, **_kwargs):
        return {
            "ok": True,
            "day_tehran": "2026-02-26",
            "count": 22,
            "core_high": 1.0758,
            "core_low": 1.0750,
            "core_mid": 1.0754,
            "asia_high": 1.0761,
            "asia_low": 1.0746,
        }

    def _stub_sweep(*_args, **_kwargs):
        return SweepResult(
            valid=True,
            side="BUY",
            sweep_index=52,
            liquidity_swept=1.0745,
            sweep_high=1.0760,
            sweep_low=1.0745,
            reference_high=1.0761,
            reference_low=1.0746,
            epsilon=0.00007,
            eqh_bonus_applied=False,
            component_points=20.0,
            reason="SWEEP_BELOW_RECLAIM_WIN",
        )

    monkeypatch.setattr("core.avandra_v9.engine.classify_h4_zone", _stub_h4_zone)
    monkeypatch.setattr("core.avandra_v9.engine.resolve_poi", _stub_resolve_poi)
    monkeypatch.setattr("core.avandra_v9.engine.compute_asia_liquidity_core", _stub_asia_core)
    monkeypatch.setattr("core.avandra_v9.engine.detect_sweep_candidates", lambda *_args, **_kwargs: [_stub_sweep()])
    monkeypatch.setattr(
        "core.avandra_v9.engine.detect_displacement",
        lambda *_args, **_kwargs: SimpleNamespace(
            valid=True,
            trigger_index=53,
            body_ratio=0.8,
            body_size=0.0012,
            vol_mult=2.2,
            reason="TRIGGER_CONFIRMED",
        ),
    )
    monkeypatch.setattr("core.avandra_v9.engine.detect_delta_flip", lambda *_args, **_kwargs: "CONFIRMED")

    res = analyze_avandra("EURUSD", h4, h1, m15, exclude_last_candle=False, direction_hint="SELL")

    assert res.execution.status == "OBSERVATION"
    assert res.execution.side == "NONE"
    assert res.flags.reason == "SWEEP_DIRECTION_CONFLICT_WITH_DIRECTION_HINT"


def test_analyze_avandra_direction_hint_can_override_discount_zone_when_sweep_agrees(monkeypatch):
    h4 = _build_h4_fixture()
    h1 = _build_h1_fixture()
    m15 = _build_m15_fixture()

    def _stub_h4_zone(*_args, **_kwargs):
        return {
            "zone": "DISCOUNT",
            "bias": "BULLISH",
            "range_high": 1.0900,
            "range_low": 1.0700,
            "midpoint": 1.0800,
            "range": 0.0200,
            "trend_label": "BULLISH",
        }

    def _stub_resolve_poi(*_args, **_kwargs):
        zone = POIZone(top=1.0850, bottom=1.0846, tf="M15", kind="OB_FVG", direction="SELL")
        return {
            "selected": zone,
            "h1_zone": zone,
            "m15_zone": zone,
            "confluence": True,
            "confluence_points": 5.0,
        }

    def _stub_asia_core(*_args, **_kwargs):
        return {
            "ok": True,
            "day_tehran": "2026-02-26",
            "count": 22,
            "core_high": 1.0854,
            "core_low": 1.0846,
            "core_mid": 1.0850,
            "asia_high": 1.0858,
            "asia_low": 1.0842,
        }

    def _stub_sweep(*_args, **_kwargs):
        return SweepResult(
            valid=True,
            side="SELL",
            sweep_index=52,
            liquidity_swept=1.0865,
            sweep_high=1.0865,
            sweep_low=1.0849,
            reference_high=1.0858,
            reference_low=1.0842,
            epsilon=0.00007,
            eqh_bonus_applied=False,
            component_points=20.0,
            reason="SWEEP_ABOVE_RECLAIM_FAIL",
        )

    monkeypatch.setattr("core.avandra_v9.engine.classify_h4_zone", _stub_h4_zone)
    monkeypatch.setattr("core.avandra_v9.engine.resolve_poi", _stub_resolve_poi)
    monkeypatch.setattr("core.avandra_v9.engine.compute_asia_liquidity_core", _stub_asia_core)
    monkeypatch.setattr("core.avandra_v9.engine.detect_sweep_candidates", lambda *_args, **_kwargs: [_stub_sweep()])
    monkeypatch.setattr(
        "core.avandra_v9.engine.detect_displacement",
        lambda *_args, **_kwargs: SimpleNamespace(
            valid=True,
            trigger_index=53,
            body_ratio=0.8,
            body_size=0.0012,
            vol_mult=2.2,
            reason="TRIGGER_CONFIRMED",
        ),
    )
    monkeypatch.setattr("core.avandra_v9.engine.detect_delta_flip", lambda *_args, **_kwargs: "CONFIRMED")

    res = analyze_avandra("EURUSD", h4, h1, m15, exclude_last_candle=False, direction_hint="SELL")

    assert res.execution.status == "SET-READY"
    assert res.execution.side == "SELL"


def test_analyze_avandra_prefers_hint_aligned_sweep_candidate_over_latest_opposite(monkeypatch):
    h4 = _build_h4_fixture()
    h1 = _build_h1_fixture()
    m15 = _build_m15_fixture()

    def _stub_h4_zone(*_args, **_kwargs):
        return {
            "zone": "PREMIUM",
            "bias": "BEARISH",
            "range_high": 1.0900,
            "range_low": 1.0700,
            "midpoint": 1.0800,
            "range": 0.0200,
            "trend_label": "BEARISH",
        }

    def _stub_resolve_poi(*_args, **_kwargs):
        zone = POIZone(top=1.0850, bottom=1.0846, tf="M15", kind="OB_FVG", direction="SELL")
        return {
            "selected": zone,
            "h1_zone": zone,
            "m15_zone": zone,
            "confluence": True,
            "confluence_points": 5.0,
        }

    def _stub_asia_core(*_args, **_kwargs):
        return {
            "ok": True,
            "day_tehran": "2026-02-26",
            "count": 22,
            "core_high": 1.0854,
            "core_low": 1.0846,
            "core_mid": 1.0850,
            "asia_high": 1.0858,
            "asia_low": 1.0842,
        }

    latest_opposite = SweepResult(
        valid=True,
        side="BUY",
        sweep_index=53,
        liquidity_swept=1.0840,
        sweep_high=1.0851,
        sweep_low=1.0840,
        reference_high=1.0858,
        reference_low=1.0842,
        epsilon=0.00007,
        eqh_bonus_applied=False,
        component_points=20.0,
        reason="SWEEP_BELOW_RECLAIM_WIN",
    )
    earlier_aligned = SweepResult(
        valid=True,
        side="SELL",
        sweep_index=51,
        liquidity_swept=1.0865,
        sweep_high=1.0865,
        sweep_low=1.0849,
        reference_high=1.0858,
        reference_low=1.0842,
        epsilon=0.00007,
        eqh_bonus_applied=False,
        component_points=20.0,
        reason="SWEEP_ABOVE_RECLAIM_FAIL",
    )

    monkeypatch.setattr("core.avandra_v9.engine.classify_h4_zone", _stub_h4_zone)
    monkeypatch.setattr("core.avandra_v9.engine.resolve_poi", _stub_resolve_poi)
    monkeypatch.setattr("core.avandra_v9.engine.compute_asia_liquidity_core", _stub_asia_core)
    monkeypatch.setattr(
        "core.avandra_v9.engine.detect_sweep_candidates",
        lambda *_args, **_kwargs: [latest_opposite, earlier_aligned],
    )
    monkeypatch.setattr(
        "core.avandra_v9.engine.detect_displacement",
        lambda *_args, **_kwargs: SimpleNamespace(
            valid=True,
            trigger_index=53,
            body_ratio=0.8,
            body_size=0.0012,
            vol_mult=2.2,
            reason="TRIGGER_CONFIRMED",
        ),
    )
    monkeypatch.setattr("core.avandra_v9.engine.detect_delta_flip", lambda *_args, **_kwargs: "CONFIRMED")

    res = analyze_avandra("EURUSD", h4, h1, m15, exclude_last_candle=False, direction_hint="SELL")

    assert res.execution.status == "SET-READY"
    assert res.execution.side == "SELL"
