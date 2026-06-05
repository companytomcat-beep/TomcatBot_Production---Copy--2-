from __future__ import annotations

from core.avandra_v9.models import AvandraResult, Execution, Flags, Levels, Metrics, POIZone, TrapInfo
from core.itee.models import ITEEResult, ITEEFlags, IndicatorSnapshot, MTFBiasResult, TFResult
from core.sl_finder_ghost.models import GhostSLResult, GhostTFResult
from core.strategy_blueprint.adapters import adapt_avandra, adapt_ghost, adapt_itee, adapt_wall
from core.strategy_blueprint.fusion_contracts import FusionContext
from core.strategy_blueprint.fusion import fuse_context
from core.wall_hunter.models import LiquidityLevel, ProjectedPath, ReactionLogic, WallHunterResult


def _tf(label: str) -> TFResult:
    return TFResult(
        label=label,
        indicators=IndicatorSnapshot(),
        swings_major=[],
        swings_minor=[],
        structure_events=[],
        engine_scores={},
        engine_diagnostics={},
    )


def _itee(*, side: str = "BUY", regime: str = "trend", entry_ready: bool = True) -> ITEEResult:
    if side == "BUY":
        combined = "Bullish_Trend" if regime == "trend" else ("Bullish_Pullback" if regime == "pullback" else "Range_Bullish_Probe")
        reason = "TREND_ALIGNED" if regime == "trend" else ("H1_FLIP_CONFIRMED" if regime == "pullback" else "D1_RANGE_H4_H1_BULLISH")
    else:
        combined = "Bearish_Trend" if regime == "trend" else ("Bearish_Pullback" if regime == "pullback" else "Range_Bearish_Probe")
        reason = "TREND_ALIGNED" if regime == "trend" else ("H1_FLIP_CONFIRMED" if regime == "pullback" else "D1_RANGE_H4_H1_BEARISH")
    return ITEEResult(
        per_tf={"D1": _tf("UP"), "H4": _tf("UP"), "H1": _tf("UP")},
        mtf_bias=MTFBiasResult(
            D1="RANGE" if regime == "range_probe" else ("UP" if side == "BUY" else "DOWN"),
            H4="UP" if side == "BUY" else "DOWN",
            H1="UP" if side == "BUY" else "DOWN",
            combined_bias=combined,
            entry_ready=entry_ready,
            entry_reason=reason if entry_ready else "WAIT",
            direction_side=side,
            direction_reason="TEST",
        ),
        trend_exhaustion_score=35.0,
        exhaustion_probability=35.0,
        trend_phase="Strong",
        base_engines={},
        base_engine_statuses={},
        reversal_zones=[],
        flags=ITEEFlags(data_error=False, no_trade=False, uncertain=False, choppy=False, reason="OK"),
    )


def _itee_d1_range_blocked(*, h4: str = "UP", h1: str = "DOWN", phase: str = "Weakening", tes: float = 49.0) -> ITEEResult:
    return ITEEResult(
        per_tf={"D1": _tf("RANGE"), "H4": _tf(h4), "H1": _tf(h1)},
        mtf_bias=MTFBiasResult(
            D1="RANGE",
            H4=h4,
            H1=h1,
            combined_bias="Choppy_Wait",
            entry_ready=False,
            entry_reason="D1_RANGE",
            direction_side="BUY" if h1 == "UP" else ("SELL" if h1 == "DOWN" else ("BUY" if h4 == "UP" else "SELL" if h4 == "DOWN" else "NONE")),
            direction_reason="TEST",
        ),
        trend_exhaustion_score=tes,
        exhaustion_probability=tes,
        trend_phase=phase,
        base_engines={},
        base_engine_statuses={},
        reversal_zones=[],
        flags=ITEEFlags(data_error=False, no_trade=False, uncertain=False, choppy=False, reason="OK"),
    )


def _itee_conditional(*, side: str = "BUY", reason: str = "ITEE_UNCERTAIN", regime: str = "trend") -> ITEEResult:
    out = _itee(side=side, regime=regime, entry_ready=True)
    out.flags = ITEEFlags(
        data_error=False,
        no_trade=False,
        uncertain=(reason == "ITEE_UNCERTAIN"),
        choppy=(reason == "ITEE_CHOPPY"),
        reason="OK",
    )
    return out


def _itee_wait_conditional(*, side: str = "BUY", reason: str = "WAIT_H4_RANGE", regime: str = "trend", tes: float = 48.0) -> ITEEResult:
    if reason == "WAIT_H1_BULLISH_FLIP":
        d1, h4, h1 = "UP", "DOWN", "RANGE"
        combined = "Bullish_Pullback"
    elif reason == "WAIT_H1_BEARISH_FLIP":
        d1, h4, h1 = "DOWN", "UP", "RANGE"
        combined = "Bearish_Pullback"
    else:
        d1, h4, h1 = ("DOWN", "RANGE", "UP") if side == "BUY" else ("UP", "RANGE", "DOWN")
        combined = "Conflict"
    return ITEEResult(
        per_tf={"D1": _tf(d1), "H4": _tf(h4), "H1": _tf(h1)},
        mtf_bias=MTFBiasResult(
            D1=d1,
            H4=h4,
            H1=h1,
            combined_bias=combined,
            entry_ready=False,
            entry_reason=reason,
            direction_side=side,
            direction_reason="TEST",
        ),
        trend_exhaustion_score=tes,
        exhaustion_probability=tes,
        trend_phase="Weakening",
        base_engines={},
        base_engine_statuses={},
        reversal_zones=[],
        flags=ITEEFlags(data_error=False, no_trade=False, uncertain=(reason == "ITEE_UNCERTAIN"), choppy=False, reason="OK"),
    )


def test_adapt_itee_prefers_explicit_direction_side_over_bias_text():
    raw = ITEEResult(
        per_tf={"D1": _tf("DOWN"), "H4": _tf("DOWN"), "H1": _tf("UP")},
        mtf_bias=MTFBiasResult(
            D1="DOWN",
            H4="DOWN",
            H1="UP",
            combined_bias="Bearish_Trend",
            entry_ready=True,
            entry_reason="TREND_ALIGNED",
            direction_side="BUY",
            direction_reason="H1_COUNTER_HIGHER_TF_UP",
        ),
        trend_exhaustion_score=42.0,
        exhaustion_probability=42.0,
        trend_phase="Weakening",
        base_engines={},
        base_engine_statuses={},
        reversal_zones=[],
        flags=ITEEFlags(data_error=False, no_trade=False, uncertain=False, choppy=False, reason="OK"),
    )
    ctx = adapt_itee(raw)
    assert ctx.allowed_side == "BUY"
    assert ctx.regime_class == "pullback"


def test_adapt_itee_blocks_choppy_market():
    raw = _itee_conditional(side="BUY", reason="ITEE_CHOPPY", regime="range_probe")
    ctx = adapt_itee(raw)
    assert ctx.permission_state == "BLOCKED"
    assert ctx.blocking_reason == "ITEE_CHOPPY"
    assert ctx.blocked is True


def test_adapt_itee_keeps_specific_wait_reason_even_when_uncertain():
    raw = ITEEResult(
        per_tf={"D1": _tf("DOWN"), "H4": _tf("UP"), "H1": _tf("RANGE")},
        mtf_bias=MTFBiasResult(
            D1="DOWN",
            H4="UP",
            H1="RANGE",
            combined_bias="Bearish_Pullback",
            entry_ready=False,
            entry_reason="WAIT_H1_BULLISH_FLIP",
            direction_side="BUY",
            direction_reason="TEST",
        ),
        trend_exhaustion_score=56.0,
        exhaustion_probability=56.0,
        trend_phase="Near Exhaustion",
        base_engines={},
        base_engine_statuses={},
        reversal_zones=[],
        flags=ITEEFlags(data_error=False, no_trade=False, uncertain=True, choppy=False, reason="OK"),
    )

    ctx = adapt_itee(raw)

    assert ctx.permission_state == "CONDITIONAL"
    assert ctx.blocking_reason == "WAIT_H1_BULLISH_FLIP"


def _avandra(
    *,
    side: str = "BUY",
    score: int = 88,
    sl: float = 1.0980,
    tp1: float = 1.1040,
    status: str = "SET-READY",
    zone: str | None = None,
    setup_family: str = "NEUTRAL",
    trend_alignment_strength: int = 0,
) -> AvandraResult:
    return AvandraResult(
        asset="USDJPY",
        timestamp_tehran="2026-02-27T12:00:00+03:30",
        bias="BULLISH" if side == "BUY" else "BEARISH",
        killzone="PRE_NY",
        trap_info=TrapInfo(type=f"{side}_TRAP", confidence_score=score, probability_pct=float(score)),
        levels=Levels(
            asia_core={"low": 1.0980, "mid": 1.0990, "high": 1.1000},
            asia_high=1.1005,
            asia_low=1.0975,
            liquidity_swept=1.0976,
            choch_level=1.1002,
            poi_zone=POIZone(top=1.1002, bottom=1.0998, tf="M15", kind="OB_FVG", direction=side),
        ),
        execution=Execution(
            status=status,
            side=side,
            entry=1.1000,
            sl=sl,
            tp=[tp1, 1.1060 if side == "BUY" else 1.0940, 1.1080 if side == "BUY" else 1.0920],
            rr=2.0,
            risk_mode="FULL",
            size_factor=1.0,
        ),
        metrics=Metrics(
            h4_zone=zone or ("DISCOUNT" if side == "BUY" else "PREMIUM"),
            setup_family=setup_family,
            trend_alignment_strength=trend_alignment_strength,
        ),
        flags=Flags(data_error=False, reason="OK"),
    )


def _ghost(*, pass_tf: str = "M15", hard_error: bool = False) -> GhostSLResult:
    def _tf_res(tf: str) -> GhostTFResult:
        if hard_error:
            return GhostTFResult(sl_price=None, status="ERR_INCOMPLETE_DATA", anchor_type="NONE", gate_failed="G1")
        if tf == pass_tf:
            return GhostTFResult(sl_price=1.0980 if tf == "M15" else (1.0978 if tf == "H1" else 1.0975), status="PASS", anchor_type="OB_A", gate_failed=None)
        return GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3")

    return GhostSLResult(
        signal_id="x",
        timestamp="2026-02-27T08:30:00+00:00",
        H4=_tf_res("H4"),
        H1=_tf_res("H1"),
        M15=_tf_res("M15"),
        verification_hash="HASH",
        invalidation_criteria="Price close beyond Anchor level",
        execution_mode="Ghost_v4.0",
        risk_dist_pct=0.5,
        risk_status="OK",
        audit_log=[],
    )


def _wall(
    *,
    projected: float = 1.1040,
    strong_path: bool = True,
    path_name: str | None = None,
    target_type: str = "BSL",
    pool_specs: list[tuple[float, str]] | None = None,
) -> WallHunterResult:
    default_path = (
        "BULLISH_CONTINUATION_TO_BUY_SIDE_LIQUIDITY"
        if strong_path and str(target_type).upper() == "BSL"
        else "BEARISH_CONTINUATION_TO_SELL_SIDE_LIQUIDITY"
        if strong_path and str(target_type).upper() == "SSL"
        else "FALLBACK_TO_HIGHEST_SCORE_POOL"
    )
    projected_path = ProjectedPath(
        target_type=target_type,
        target_level=projected,
        projected_path=path_name or default_path,
    )
    specs = pool_specs or [
        (projected, target_type),
        (1.1050, target_type),
        (1.1070, target_type),
    ]
    return WallHunterResult(
        symbol="USDJPY",
        timeframe="H4",
        pip_size=0.0001,
        indicators={},
        pivots=[],
        liquidity_pools=[
            LiquidityLevel(price=price, type=kind, score=10.0 - idx, touches=3, age_in_candles=10 + idx, pivot_index=idx + 1)
            for idx, (price, kind) in enumerate(specs)
        ],
        structure_events=[],
        order_blocks=[],
        fvg_zones=[],
        sweeps=[],
        projected_path=projected_path,
        reaction_logic=ReactionLogic(reversal_trigger="X", continuation_trigger="Y", conditions={}),
        meta={},
    )


def _ctx(*, itee_side: str = "BUY", av_side: str = "BUY", regime: str = "trend", ghost_pass_tf: str = "M15", ghost_hard_error: bool = False, wall_strong: bool = True, wall_projected: float = 1.1040) -> FusionContext:
    return FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee(side=itee_side, regime=regime)),
        avandra=adapt_avandra(_avandra(side=av_side)),
        ghost=adapt_ghost(_ghost(pass_tf=ghost_pass_tf, hard_error=ghost_hard_error)),
        wall=adapt_wall(
            _wall(
                projected=wall_projected,
                strong_path=wall_strong,
                target_type="BSL" if av_side == "BUY" else "SSL",
            )
        ),
    )


def test_v2_fusion_executes_with_ghost_stop_and_wall_targets():
    setup = fuse_context(_ctx(), rr_floor=1.0)
    assert setup.status == "EXECUTE_READY"
    assert setup.side == "BUY"
    assert setup.sl_source == "GHOST_M15"
    assert setup.tp_sources[0] == "WALL_POOL_BSL"
    assert setup.rr is not None and setup.rr >= 1.0


def test_v2_fusion_uses_avandra_stop_fallback_when_ghost_has_no_pass():
    setup = fuse_context(_ctx(ghost_pass_tf="NONE"), rr_floor=1.0)
    assert setup.status == "SETUP_READY"
    assert setup.sl_source == "AVANDRA_FALLBACK"
    assert abs(setup.size_factor - 0.5) < 1e-9
    assert "SL_FALLBACK_TO_AVANDRA" in setup.reasons
    assert "SL_MODULE_FALLBACK_ONLY" in setup.reasons


def test_v2_fusion_blocks_side_conflict():
    setup = fuse_context(_ctx(itee_side="SELL", av_side="BUY"), rr_floor=1.0)
    assert setup.status == "NO_TRADE"
    assert "ITEE_AVANDRA_SIDE_CONFLICT" in setup.reasons


def test_v2_fusion_marks_rr_below_floor_as_setup_ready():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee(side="BUY", regime="trend")),
        avandra=adapt_avandra(_avandra(side="BUY", status="SET-READY", zone="DISCOUNT", sl=1.0980, tp1=1.1002)),
        ghost=adapt_ghost(_ghost(pass_tf="M15")),
        wall=adapt_wall(
            _wall(
                projected=1.1002,
                strong_path=False,
                target_type="BSL",
                pool_specs=[(1.1002, "BSL")],
            )
        ),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "SETUP_READY"
    assert "RR_BELOW_FLOOR" in setup.reasons


def test_v2_fusion_promotes_farther_wall_target_when_nearest_breaks_rr_floor():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee(side="SELL", regime="trend")),
        avandra=adapt_avandra(_avandra(side="SELL", status="SET-READY", zone="PREMIUM", sl=1.1025, tp1=1.0940)),
        ghost=adapt_ghost(
            GhostSLResult(
                signal_id="x",
                timestamp="2026-02-27T08:30:00+00:00",
                H4=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
                H1=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
                M15=GhostTFResult(sl_price=1.1025, status="PASS", anchor_type="OB_A", gate_failed=None),
                verification_hash="HASH",
                invalidation_criteria="Price close beyond Anchor level",
                execution_mode="Ghost_v4.0",
                risk_dist_pct=0.5,
                risk_status="OK",
                audit_log=[],
            )
        ),
        wall=adapt_wall(
            _wall(
                projected=1.0998,
                strong_path=False,
                path_name="FALLBACK_TO_HIGHEST_SCORE_POOL",
                target_type="SSL",
                pool_specs=[(1.0998, "SSL"), (1.0970, "SSL"), (1.0950, "SSL")],
            )
        ),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "SETUP_READY"
    assert abs(float(setup.tp[0]) - 1.0970) < 1e-9
    assert setup.tp_sources[0] == "WALL_POOL_SSL"
    assert "TP_PROMOTED_FOR_RR" in setup.reasons
    assert "WALL_WEAK_PATH_ONLY" in setup.reasons
    assert setup.rr is not None and setup.rr >= 1.0


def test_v2_fusion_prefers_concrete_wall_pool_before_projected_path_when_both_are_valid():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee(side="BUY", regime="trend")),
        avandra=adapt_avandra(_avandra(side="BUY", status="SET-READY", zone="DISCOUNT", sl=1.0980, tp1=1.1040)),
        ghost=adapt_ghost(_ghost(pass_tf="M15")),
        wall=adapt_wall(
            _wall(
                projected=1.1020,
                strong_path=True,
                target_type="BSL",
                pool_specs=[(1.1040, "BSL"), (1.1060, "BSL"), (1.1010, "SSL")],
            )
        ),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "EXECUTE_READY"
    assert abs(float(setup.tp[0]) - 1.1040) < 1e-9
    assert setup.tp_sources[0] == "WALL_POOL_BSL"


def test_v2_fusion_prefers_h1_stop_for_weak_range_probe_continuation():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee(side="BUY", regime="range_probe")),
        avandra=adapt_avandra(
            _avandra(
                side="BUY",
                status="SET-READY",
                zone="DISCOUNT",
                sl=1.0975,
                tp1=1.1040,
                setup_family="CONTINUATION_WEAK",
                trend_alignment_strength=1,
            )
        ),
        ghost=adapt_ghost(
            GhostSLResult(
                signal_id="x",
                timestamp="2026-02-27T08:30:00+00:00",
                H4=GhostTFResult(sl_price=1.0950, status="PASS", anchor_type="OB_A", gate_failed=None),
                H1=GhostTFResult(sl_price=1.0970, status="PASS", anchor_type="OB_A", gate_failed=None),
                M15=GhostTFResult(sl_price=1.0985, status="PASS", anchor_type="OB_A", gate_failed=None),
                verification_hash="HASH",
                invalidation_criteria="Price close beyond Anchor level",
                execution_mode="Ghost_v4.0",
                risk_dist_pct=0.5,
                risk_status="OK",
                audit_log=[],
            )
        ),
        wall=adapt_wall(
            _wall(
                projected=1.1020,
                strong_path=False,
                path_name="WEAK_BULLISH_PRESSURE_TO_BUY_SIDE_LIQUIDITY",
                target_type="BSL",
                pool_specs=[(1.1040, "BSL"), (1.1060, "BSL")],
            )
        ),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.sl_source == "GHOST_H1"


def test_v2_fusion_keeps_d1_range_blocked_even_if_avandra_is_set_ready():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee_d1_range_blocked()),
        avandra=adapt_avandra(_avandra(side="BUY", status="SET-READY", zone="DISCOUNT")),
        ghost=adapt_ghost(_ghost(pass_tf="M15")),
        wall=adapt_wall(_wall(projected=1.1040, strong_path=True)),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "NO_TRADE"
    assert "D1_RANGE" in setup.reasons
    assert "ITEE_AVANDRA_SIDE_CONFLICT" in setup.reasons


def test_v2_fusion_keeps_d1_range_blocked_when_avandra_is_not_set_ready():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee_d1_range_blocked()),
        avandra=adapt_avandra(_avandra(side="BUY", status="CONDITIONAL", zone="DISCOUNT")),
        ghost=adapt_ghost(_ghost(pass_tf="M15")),
        wall=adapt_wall(_wall(projected=1.1040, strong_path=True)),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "NO_TRADE"
    assert "D1_RANGE" in setup.reasons
    assert "ITEE_AVANDRA_SIDE_CONFLICT" in setup.reasons


def test_v2_fusion_keeps_d1_range_blocked_when_zone_conflicts_with_avandra_side():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee_d1_range_blocked()),
        avandra=adapt_avandra(_avandra(side="BUY", status="SET-READY", zone="PREMIUM")),
        ghost=adapt_ghost(_ghost(pass_tf="M15")),
        wall=adapt_wall(_wall(projected=1.1040, strong_path=True)),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "NO_TRADE"
    assert "D1_RANGE" in setup.reasons
    assert "ITEE_AVANDRA_SIDE_CONFLICT" in setup.reasons


def test_v2_fusion_keeps_d1_range_blocked_when_trend_phase_is_exhausted():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee_d1_range_blocked(h4="RANGE", h1="DOWN", phase="Exhausted", tes=73.57)),
        avandra=adapt_avandra(_avandra(side="SELL", status="SET-READY", zone="PREMIUM", score=79)),
        ghost=adapt_ghost(_ghost(pass_tf="M15")),
        wall=adapt_wall(_wall(projected=1.0940, strong_path=True)),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "NO_TRADE"
    assert "D1_RANGE" in setup.reasons


def test_v2_fusion_allows_d1_range_only_with_strong_full_stack():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee_d1_range_blocked(h4="DOWN", h1="DOWN", phase="Weakening", tes=48.0)),
        avandra=adapt_avandra(_avandra(side="SELL", status="SET-READY", zone="PREMIUM", score=82, sl=1.1020, tp1=1.0940)),
        ghost=adapt_ghost(
            GhostSLResult(
                signal_id="x",
                timestamp="2026-02-27T08:30:00+00:00",
                H4=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
                H1=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
                M15=GhostTFResult(sl_price=1.1025, status="PASS", anchor_type="OB_A", gate_failed=None),
                verification_hash="HASH",
                invalidation_criteria="Price close beyond Anchor level",
                execution_mode="Ghost_v4.0",
                risk_dist_pct=0.5,
                risk_status="OK",
                audit_log=[],
            )
        ),
        wall=adapt_wall(_wall(projected=1.0940, strong_path=True, target_type="SSL")),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "EXECUTE_READY"
    assert setup.side == "SELL"
    assert "D1_RANGE_STRONG_STACK_CONFIRMED" in setup.reasons
    assert "ITEE_CONDITIONAL_PERMISSION" not in setup.reasons


def test_v2_fusion_allows_range_probe_with_aligned_wall_pool_even_when_wall_path_is_not_strong():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee_d1_range_blocked(h4="DOWN", h1="DOWN", phase="Weakening", tes=48.0)),
        avandra=adapt_avandra(_avandra(side="SELL", status="SET-READY", zone="PREMIUM", score=82, sl=1.1020, tp1=1.0940)),
        ghost=adapt_ghost(
            GhostSLResult(
                signal_id="x",
                timestamp="2026-02-27T08:30:00+00:00",
                H4=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
                H1=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
                M15=GhostTFResult(sl_price=1.1025, status="PASS", anchor_type="OB_A", gate_failed=None),
                verification_hash="HASH",
                invalidation_criteria="Price close beyond Anchor level",
                execution_mode="Ghost_v4.0",
                risk_dist_pct=0.5,
                risk_status="OK",
                audit_log=[],
            )
        ),
        wall=adapt_wall(
            _wall(
                projected=1.0940,
                strong_path=False,
                path_name="FALLBACK_TO_HIGHEST_SCORE_POOL",
                target_type="SSL",
                pool_specs=[(1.0940, "SSL"), (1.0955, "SSL"), (1.1040, "BSL")],
            )
        ),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "EXECUTE_READY"
    assert "RANGE_PROBE_WALL_POOL_CONFIRMED" in setup.reasons
    assert "WALL_WEAK_PATH_ONLY" not in setup.reasons


def test_v2_fusion_degrades_conditional_itee_permission_to_setup_ready():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee_conditional(side="BUY", reason="ITEE_UNCERTAIN")),
        avandra=adapt_avandra(_avandra(side="BUY", status="SET-READY", zone="DISCOUNT")),
        ghost=adapt_ghost(_ghost(pass_tf="M15")),
        wall=adapt_wall(_wall(projected=1.1040, strong_path=True)),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "SETUP_READY"
    assert setup.side == "BUY"
    assert "ITEE_UNCERTAIN" in setup.reasons
    assert "ITEE_CONDITIONAL_PERMISSION" in setup.reasons


def test_v2_fusion_allows_wait_h4_range_when_stack_is_strong_and_aligned():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee_wait_conditional(side="SELL", reason="WAIT_H4_RANGE")),
        avandra=adapt_avandra(
            _avandra(
                side="SELL",
                status="SET-READY",
                zone="PREMIUM",
                score=72,
                sl=1.1025,
                tp1=1.0940,
                setup_family="CONTINUATION_STRONG",
                trend_alignment_strength=2,
            )
        ),
        ghost=adapt_ghost(
            GhostSLResult(
                signal_id="x",
                timestamp="2026-02-27T08:30:00+00:00",
                H4=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
                H1=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
                M15=GhostTFResult(sl_price=1.1025, status="PASS", anchor_type="OB_A", gate_failed=None),
                verification_hash="HASH",
                invalidation_criteria="Price close beyond Anchor level",
                execution_mode="Ghost_v4.0",
                risk_dist_pct=0.5,
                risk_status="OK",
                audit_log=[],
            )
        ),
        wall=adapt_wall(_wall(projected=1.0940, strong_path=True, target_type="SSL")),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "EXECUTE_READY"
    assert "ITEE_CONDITIONAL_STACK_CONFIRMED" in setup.reasons
    assert "ITEE_CONDITIONAL_PERMISSION" not in setup.reasons


def test_v2_fusion_blocks_when_conditional_itee_side_and_avandra_side_conflict():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee_conditional(side="SELL", reason="ITEE_UNCERTAIN")),
        avandra=adapt_avandra(_avandra(side="BUY", status="SET-READY", zone="DISCOUNT")),
        ghost=adapt_ghost(_ghost(pass_tf="M15")),
        wall=adapt_wall(_wall(projected=1.1040, strong_path=True)),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "NO_TRADE"
    assert "ITEE_AVANDRA_SIDE_CONFLICT" in setup.reasons


def test_v2_fusion_ignores_ghost_stop_if_invalid_for_buy_and_falls_back_to_valid_avandra_stop():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee(side="BUY", regime="trend")),
        avandra=adapt_avandra(_avandra(side="BUY", sl=1.0975, tp1=1.1040, status="SET-READY", zone="DISCOUNT")),
        ghost=adapt_ghost(
            GhostSLResult(
                signal_id="x",
                timestamp="2026-02-27T08:30:00+00:00",
                H4=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
                H1=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
                M15=GhostTFResult(sl_price=1.1015, status="PASS", anchor_type="OB_A", gate_failed=None),
                verification_hash="HASH",
                invalidation_criteria="Price close beyond Anchor level",
                execution_mode="Ghost_v4.0",
                risk_dist_pct=0.5,
                risk_status="OK",
                audit_log=[],
            )
        ),
        wall=adapt_wall(_wall(projected=1.1040, strong_path=True)),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "SETUP_READY"
    assert setup.sl_source == "AVANDRA_FALLBACK"
    assert abs(float(setup.sl) - 1.0975) < 1e-9
    assert "GHOST_SL_INVALID_FOR_SIDE" in setup.reasons
    assert "SL_FALLBACK_TO_AVANDRA" in setup.reasons
    assert "SL_MODULE_FALLBACK_ONLY" in setup.reasons


def test_v2_fusion_blocks_when_no_stop_is_valid_for_side():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee(side="BUY", regime="trend")),
        avandra=adapt_avandra(_avandra(side="BUY", sl=1.1010, tp1=1.1040, status="SET-READY", zone="DISCOUNT")),
        ghost=adapt_ghost(
            GhostSLResult(
                signal_id="x",
                timestamp="2026-02-27T08:30:00+00:00",
                H4=GhostTFResult(sl_price=1.1025, status="PASS", anchor_type="OB_C", gate_failed=None),
                H1=GhostTFResult(sl_price=1.1020, status="PASS", anchor_type="OB_B", gate_failed=None),
                M15=GhostTFResult(sl_price=1.1015, status="PASS", anchor_type="OB_A", gate_failed=None),
                verification_hash="HASH",
                invalidation_criteria="Price close beyond Anchor level",
                execution_mode="Ghost_v4.0",
                risk_dist_pct=0.5,
                risk_status="OK",
                audit_log=[],
            )
        ),
        wall=adapt_wall(_wall(projected=1.1040, strong_path=True)),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "NO_TRADE"
    assert setup.sl is None
    assert "GHOST_SL_INVALID_FOR_SIDE" in setup.reasons
    assert "NO_VALID_SL" in setup.reasons


def test_v2_fusion_blocks_when_wall_path_is_strong_and_opposite_to_trade_side():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee(side="BUY", regime="trend")),
        avandra=adapt_avandra(_avandra(side="BUY", status="SET-READY", zone="DISCOUNT")),
        ghost=adapt_ghost(_ghost(pass_tf="NONE")),
        wall=adapt_wall(_wall(projected=1.1040, strong_path=True, path_name="BEARISH_CONTINUATION_TO_SELL_SIDE_LIQUIDITY")),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "NO_TRADE"
    assert "WALL_PATH_SIDE_CONFLICT" in setup.reasons


def test_v2_fusion_does_not_block_when_wall_path_is_fallback_only():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee(side="BUY", regime="trend")),
        avandra=adapt_avandra(_avandra(side="BUY", status="SET-READY", zone="DISCOUNT")),
        ghost=adapt_ghost(_ghost(pass_tf="NONE")),
        wall=adapt_wall(_wall(projected=1.1040, strong_path=False, path_name="FALLBACK_TO_HIGHEST_SCORE_POOL")),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "SETUP_READY"
    assert "WALL_PATH_SIDE_CONFLICT" not in setup.reasons
    assert "WALL_WEAK_PATH_ONLY" in setup.reasons
    assert "SL_MODULE_FALLBACK_ONLY" in setup.reasons


def test_v2_fusion_allows_pullback_when_wall_path_conflicts_but_local_pool_supports_side():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee(side="BUY", regime="pullback")),
        avandra=adapt_avandra(
            _avandra(
                side="BUY",
                status="SET-READY",
                zone="DISCOUNT",
                score=72,
                setup_family="CONTINUATION_STRONG",
                trend_alignment_strength=2,
            )
        ),
        ghost=adapt_ghost(_ghost(pass_tf="M15")),
        wall=adapt_wall(
            _wall(
                projected=1.0940,
                strong_path=True,
                path_name="BEARISH_CONTINUATION_TO_SELL_SIDE_LIQUIDITY",
                target_type="SSL",
                pool_specs=[(1.1040, "BSL"), (1.1050, "BSL"), (1.0940, "SSL")],
            )
        ),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "EXECUTE_READY"
    assert "WALL_CONFLICT_LOCAL_POOL_CONFIRMED" in setup.reasons
    assert "WALL_PATH_SIDE_CONFLICT" not in setup.reasons
    assert setup.tp_sources[0] == "WALL_POOL_BSL"


def test_v2_fusion_blocks_when_itee_is_choppy():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee_conditional(side="BUY", reason="ITEE_CHOPPY", regime="range_probe")),
        avandra=adapt_avandra(_avandra(side="BUY", status="SET-READY", zone="DISCOUNT")),
        ghost=adapt_ghost(_ghost(pass_tf="M15")),
        wall=adapt_wall(_wall(projected=1.1040, strong_path=True)),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "NO_TRADE"
    assert "ITEE_BLOCKED" in setup.reasons or "ITEE_CHOPPY" in setup.reasons


def test_v2_fusion_degrades_even_valid_setup_when_wall_path_is_weak():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee(side="BUY", regime="trend")),
        avandra=adapt_avandra(_avandra(side="BUY", status="SET-READY", zone="DISCOUNT")),
        ghost=adapt_ghost(_ghost(pass_tf="M15")),
        wall=adapt_wall(
            _wall(
                projected=1.1040,
                strong_path=False,
                path_name="WEAK_BULLISH_PRESSURE_TO_BUY_SIDE_LIQUIDITY",
                target_type="BSL",
                pool_specs=[(1.1040, "BSL"), (1.1050, "BSL"), (1.1070, "BSL")],
            )
        ),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "SETUP_READY"
    assert setup.sl_source == "GHOST_M15"
    assert setup.tp_sources[0] == "WALL_POOL_BSL"
    assert "WALL_WEAK_PATH_ONLY" in setup.reasons


def test_v2_fusion_degrades_tp_fallback_only_setups_to_setup_ready():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee(side="SELL", regime="trend")),
        avandra=adapt_avandra(_avandra(side="SELL", status="SET-READY", zone="PREMIUM", sl=1.1025, tp1=1.0940)),
        ghost=adapt_ghost(
            GhostSLResult(
                signal_id="x",
                timestamp="2026-02-27T08:30:00+00:00",
                H4=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
                H1=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
                M15=GhostTFResult(sl_price=1.1025, status="PASS", anchor_type="OB_A", gate_failed=None),
                verification_hash="HASH",
                invalidation_criteria="Price close beyond Anchor level",
                execution_mode="Ghost_v4.0",
                risk_dist_pct=0.5,
                risk_status="OK",
                audit_log=[],
            )
        ),
        wall=adapt_wall(_wall(projected=1.1055, strong_path=False, path_name="FALLBACK_TO_HIGHEST_SCORE_POOL")),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "SETUP_READY"
    assert setup.sl_source == "GHOST_M15"
    assert setup.tp_sources[0] == "AVANDRA_TP1"
    assert "TP_MODULE_FALLBACK_ONLY" in setup.reasons


def test_v2_fusion_ignores_semantically_wrong_wall_targets_for_sell():
    ctx = FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(_itee(side="SELL", regime="trend")),
        avandra=adapt_avandra(_avandra(side="SELL", status="SET-READY", zone="PREMIUM", sl=1.1025, tp1=1.0940)),
        ghost=adapt_ghost(
            GhostSLResult(
                signal_id="x",
                timestamp="2026-02-27T08:30:00+00:00",
                H4=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
                H1=GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3"),
                M15=GhostTFResult(sl_price=1.1025, status="PASS", anchor_type="OB_A", gate_failed=None),
                verification_hash="HASH",
                invalidation_criteria="Price close beyond Anchor level",
                execution_mode="Ghost_v4.0",
                risk_dist_pct=0.5,
                risk_status="OK",
                audit_log=[],
            )
        ),
        wall=adapt_wall(
            _wall(
                projected=1.0990,
                strong_path=False,
                path_name="FALLBACK_TO_HIGHEST_SCORE_POOL",
                target_type="BSL",
                pool_specs=[(1.0990, "BSL"), (1.0970, "BSL"), (1.0950, "BSL")],
            )
        ),
    )
    setup = fuse_context(ctx, rr_floor=1.0)
    assert setup.status == "SETUP_READY"
    assert setup.tp_sources[0] == "AVANDRA_TP1"
    assert "TP_MODULE_FALLBACK_ONLY" in setup.reasons
