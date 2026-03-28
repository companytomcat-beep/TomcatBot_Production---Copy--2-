"""Synthetic scenario pack for blueprint v2 fusion."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Dict, List, Optional

from core.avandra_v9.models import AvandraResult, Execution, Flags, Levels, Metrics, POIZone, TrapInfo
from core.itee.models import ITEEResult, ITEEFlags, IndicatorSnapshot, MTFBiasResult, TFResult
from core.sl_finder_ghost.models import GhostSLResult, GhostTFResult
from core.wall_hunter.models import LiquidityLevel, ProjectedPath, ReactionLogic, WallHunterResult

from .adapters import adapt_avandra, adapt_ghost, adapt_itee, adapt_wall
from .contracts import EntryZone, FusionContext, FusionSetup, GhostContext, GhostStopCandidate
from .fusion import fuse_context


@dataclass(slots=True)
class SyntheticFusionScenario:
    name: str
    description: str
    context: FusionContext
    expected_status: str
    expected_side: str = "NONE"
    expected_sl_source: str = ""
    expected_tp_source: str = ""
    expected_reasons: List[str] = None  # type: ignore[assignment]

    def evaluate(self, *, rr_floor: float = 1.0) -> FusionSetup:
        return fuse_context(self.context, rr_floor=rr_floor)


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


def _itee_result(
    *,
    side: str = "BUY",
    regime_class: str = "trend",
    blocked: bool = False,
    reason: str = "TREND_ALIGNED",
    data_error: bool = False,
) -> ITEEResult:
    side_up = str(side).upper()
    if regime_class == "trend":
        combined = "Bullish_Trend" if side_up == "BUY" else "Bearish_Trend"
    elif regime_class == "pullback":
        combined = "Bullish_Pullback" if side_up == "BUY" else "Bearish_Pullback"
    else:
        combined = "Range_Bullish_Probe" if side_up == "BUY" else "Range_Bearish_Probe"
    return ITEEResult(
        per_tf={
            "D1": _tf("RANGE" if regime_class == "range_probe" else ("UP" if side_up == "BUY" else "DOWN")),
            "H4": _tf("UP" if side_up == "BUY" else "DOWN"),
            "H1": _tf("UP" if side_up == "BUY" else "DOWN"),
        },
        mtf_bias=MTFBiasResult(
            D1="RANGE" if regime_class == "range_probe" else ("UP" if side_up == "BUY" else "DOWN"),
            H4="UP" if side_up == "BUY" else "DOWN",
            H1="UP" if side_up == "BUY" else "DOWN",
            combined_bias=combined,
            entry_ready=not blocked,
            entry_reason=str(reason),
        ),
        trend_exhaustion_score=30.0,
        exhaustion_probability=30.0,
        trend_phase="Range" if regime_class == "range_probe" else "Strong",
        base_engines={},
        base_engine_statuses={},
        reversal_zones=[],
        flags=ITEEFlags(
            data_error=bool(data_error),
            no_trade=bool(blocked and data_error),
            uncertain=bool(blocked and not data_error),
            choppy=False,
            reason="DATA_ERROR" if data_error else ("BLOCKED" if blocked else "OK"),
        ),
    )


def _avandra_result(
    *,
    side: str = "BUY",
    status: str = "SET-READY",
    score: int = 88,
    h4_zone: str = "DISCOUNT",
    killzone: str = "PRE_NY",
    size_factor: float = 1.0,
    reason: str = "OK",
    entry: float = 1.1000,
    sl: float = 1.0980,
    tp1: float = 1.1040,
    executable: bool = True,
) -> AvandraResult:
    side_up = str(side).upper()
    buy = side_up == "BUY"
    return AvandraResult(
        asset="USDJPY",
        timestamp_tehran="2026-02-27T12:00:00+03:30",
        bias="BULLISH" if buy else "BEARISH",
        killzone=str(killzone),
        trap_info=TrapInfo(type=f"{side_up}_TRAP", confidence_score=int(score), probability_pct=float(score)),
        levels=Levels(
            asia_core={"low": 1.0980, "mid": 1.0990, "high": 1.1000},
            asia_high=1.1005,
            asia_low=1.0975,
            liquidity_swept=1.0976 if buy else 1.1024,
            choch_level=1.1002,
            poi_zone=POIZone(
                top=entry + (0.0002 if buy else 0.0000),
                bottom=entry - (0.0002 if buy else 0.0000),
                tf="M15",
                kind="OB_FVG",
                direction=side_up,
            ),
        ),
        execution=Execution(
            status=str(status if executable else "OBSERVATION"),
            side=side_up,
            entry=float(entry),
            sl=float(sl),
            tp=[
                float(tp1),
                float(tp1 + (0.0020 if buy else -0.0020)),
                float(tp1 + (0.0040 if buy else -0.0040)),
            ],
            rr=2.0,
            risk_mode="FULL",
            size_factor=float(size_factor),
        ),
        metrics=Metrics(h4_zone=str(h4_zone)),
        flags=Flags(data_error=False, reason=str(reason)),
    )


def _ghost_result(*, selected_tf: Optional[str] = "M15", hard_error: bool = False, side: str = "BUY") -> GhostSLResult:
    def _tf_result(tf_name: str) -> GhostTFResult:
        if hard_error:
            return GhostTFResult(sl_price=None, status="ERR_INCOMPLETE_DATA", anchor_type="NONE", gate_failed="G1")
        if tf_name == str(selected_tf):
            buy = str(side).upper() == "BUY"
            prices = (
                {"M15": 1.0980, "H1": 1.0978, "H4": 1.0975}
                if buy
                else {"M15": 1.1020, "H1": 1.1022, "H4": 1.1025}
            )
            return GhostTFResult(sl_price=float(prices.get(tf_name, 1.0980)), status="PASS", anchor_type="OB_A", gate_failed=None)
        return GhostTFResult(sl_price=None, status="FAILED_NEUTRAL", anchor_type="NONE", gate_failed="G3")

    return GhostSLResult(
        signal_id="ghost-sim",
        timestamp="2026-02-27T08:30:00+00:00",
        H4=_tf_result("H4"),
        H1=_tf_result("H1"),
        M15=_tf_result("M15"),
        verification_hash="HASH",
        invalidation_criteria="Price close beyond Anchor level",
        execution_mode="Ghost_v4.0",
        risk_dist_pct=0.5,
        risk_status="OK",
        audit_log=[],
    )


def _wall_result(
    *,
    buy: bool = True,
    strong_path: bool = True,
    projected: float = 1.1040,
    with_targets: bool = True,
) -> WallHunterResult:
    target_type = "BSL" if buy else "SSL"
    projected_path = ProjectedPath(
        target_type=target_type,
        target_level=float(projected),
        projected_path=(
            "BULLISH_CONTINUATION_TO_BUY_SIDE_LIQUIDITY"
            if buy and strong_path
            else "BEARISH_CONTINUATION_TO_SELL_SIDE_LIQUIDITY"
            if (not buy and strong_path)
            else "FALLBACK_TO_HIGHEST_SCORE_POOL"
        ),
    )
    sign = 1.0 if buy else -1.0
    pools = []
    if with_targets:
        for idx, offset in enumerate((0.0, 0.0010, 0.0030), start=1):
            pools.append(
                LiquidityLevel(
                    price=float(projected + (sign * offset)),
                    type=target_type,
                    score=float(11 - idx),
                    touches=2 + idx,
                    age_in_candles=10 + idx,
                    pivot_index=idx,
                )
            )
    return WallHunterResult(
        symbol="USDJPY",
        timeframe="H4",
        pip_size=0.0001,
        indicators={},
        pivots=[],
        liquidity_pools=pools,
        structure_events=[],
        order_blocks=[],
        fvg_zones=[],
        sweeps=[],
        projected_path=projected_path,
        reaction_logic=ReactionLogic(reversal_trigger="X", continuation_trigger="Y", conditions={}),
        meta={},
    )


def _fusion_context(
    *,
    itee_side: str = "BUY",
    itee_regime: str = "trend",
    itee_blocked: bool = False,
    itee_reason: str = "TREND_ALIGNED",
    itee_data_error: bool = False,
    av_side: str = "BUY",
    av_status: str = "SET-READY",
    av_score: int = 88,
    av_h4_zone: str = "DISCOUNT",
    av_reason: str = "OK",
    av_killzone: str = "PRE_NY",
    av_entry: float = 1.1000,
    av_sl: float = 1.0980,
    av_tp1: float = 1.1040,
    av_size_factor: float = 1.0,
    av_executable: bool = True,
    ghost_tf: Optional[str] = "M15",
    ghost_hard_error: bool = False,
    wall_buy: bool = True,
    wall_strong: bool = True,
    wall_projected: float = 1.1040,
    wall_with_targets: bool = True,
) -> FusionContext:
    return FusionContext(
        symbol="USDJPY",
        ts_utc=1_700_000_000,
        itee=adapt_itee(
            _itee_result(
                side=itee_side,
                regime_class=itee_regime,
                blocked=itee_blocked,
                reason=itee_reason,
                data_error=itee_data_error,
            )
        ),
        avandra=adapt_avandra(
            _avandra_result(
                side=av_side,
                status=av_status,
                score=av_score,
                h4_zone=av_h4_zone,
                killzone=av_killzone,
                size_factor=av_size_factor,
                reason=av_reason,
                entry=av_entry,
                sl=av_sl,
                tp1=av_tp1,
                executable=av_executable,
            )
        ),
        ghost=adapt_ghost(_ghost_result(selected_tf=ghost_tf, hard_error=ghost_hard_error, side=av_side)),
        wall=adapt_wall(
            _wall_result(
                buy=wall_buy,
                strong_path=wall_strong,
                projected=wall_projected,
                with_targets=wall_with_targets,
            )
        ),
    )


def build_required_scenarios() -> Dict[str, SyntheticFusionScenario]:
    scenarios = {
        "healthy_bullish_trend_buy": SyntheticFusionScenario(
            name="healthy_bullish_trend_buy",
            description="روند صعودی سالم با ورود خرید",
            context=_fusion_context(),
            expected_status="EXECUTE_READY",
            expected_side="BUY",
            expected_sl_source="GHOST_M15",
            expected_tp_source="WALL_PROJECTED_PATH",
            expected_reasons=[],
        ),
        "healthy_bearish_trend_sell": SyntheticFusionScenario(
            name="healthy_bearish_trend_sell",
            description="روند نزولی سالم با ورود فروش",
            context=_fusion_context(
                itee_side="SELL",
                av_side="SELL",
                av_h4_zone="PREMIUM",
                av_entry=1.1000,
                av_sl=1.1020,
                av_tp1=1.0960,
                wall_buy=False,
                wall_projected=1.0960,
            ),
            expected_status="EXECUTE_READY",
            expected_side="SELL",
            expected_sl_source="GHOST_M15",
            expected_tp_source="WALL_PROJECTED_PATH",
            expected_reasons=[],
        ),
        "valid_pullback_entry": SyntheticFusionScenario(
            name="valid_pullback_entry",
            description="پولبک معتبر با کاهش اندازه",
            context=_fusion_context(itee_regime="pullback"),
            expected_status="EXECUTE_READY",
            expected_side="BUY",
            expected_sl_source="GHOST_M15",
            expected_tp_source="WALL_PROJECTED_PATH",
            expected_reasons=[],
        ),
        "range_probe_entry": SyntheticFusionScenario(
            name="range_probe_entry",
            description="پروب محدوده با کاهش اندازه",
            context=_fusion_context(itee_regime="range_probe", itee_reason="D1_RANGE_H4_H1_BULLISH"),
            expected_status="EXECUTE_READY",
            expected_side="BUY",
            expected_sl_source="GHOST_M15",
            expected_tp_source="WALL_PROJECTED_PATH",
            expected_reasons=[],
        ),
        "itee_avandra_direction_conflict": SyntheticFusionScenario(
            name="itee_avandra_direction_conflict",
            description="تعارض جهت بین ایتی و آواندرا",
            context=_fusion_context(itee_side="SELL", av_side="BUY"),
            expected_status="NO_TRADE",
            expected_side="NONE",
            expected_reasons=["ITEE_AVANDRA_SIDE_CONFLICT"],
        ),
        "ghost_primary_m15": SyntheticFusionScenario(
            name="ghost_primary_m15",
            description="حد ضرر از ام۱۵",
            context=_fusion_context(ghost_tf="M15"),
            expected_status="EXECUTE_READY",
            expected_side="BUY",
            expected_sl_source="GHOST_M15",
            expected_tp_source="WALL_PROJECTED_PATH",
            expected_reasons=[],
        ),
        "ghost_fallback_h1": SyntheticFusionScenario(
            name="ghost_fallback_h1",
            description="افت حد ضرر به اچ۱",
            context=_fusion_context(ghost_tf="H1"),
            expected_status="EXECUTE_READY",
            expected_side="BUY",
            expected_sl_source="GHOST_H1",
            expected_tp_source="WALL_PROJECTED_PATH",
            expected_reasons=[],
        ),
        "ghost_fallback_h4": SyntheticFusionScenario(
            name="ghost_fallback_h4",
            description="افت حد ضرر به اچ۴",
            context=_fusion_context(ghost_tf="H4"),
            expected_status="EXECUTE_READY",
            expected_side="BUY",
            expected_sl_source="GHOST_H4",
            expected_tp_source="WALL_PROJECTED_PATH",
            expected_reasons=[],
        ),
        "ghost_data_error_blocks_trade": SyntheticFusionScenario(
            name="ghost_data_error_blocks_trade",
            description="خرابی داده گاست باید معامله را ببندد",
            context=_fusion_context(ghost_tf=None, ghost_hard_error=True),
            expected_status="NO_TRADE",
            expected_side="NONE",
            expected_reasons=["GHOST_DATA_ERROR"],
        ),
        "wall_multi_target_projection": SyntheticFusionScenario(
            name="wall_multi_target_projection",
            description="وال هانتر چند هدف معتبر تولید می‌کند",
            context=_fusion_context(wall_projected=1.1050),
            expected_status="EXECUTE_READY",
            expected_side="BUY",
            expected_sl_source="GHOST_M15",
            expected_tp_source="WALL_PROJECTED_PATH",
            expected_reasons=[],
        ),
        "avandra_sweep_without_displacement": SyntheticFusionScenario(
            name="avandra_sweep_without_displacement",
            description="سویپ بدون جابه‌جایی نباید اجرایی شود",
            context=_fusion_context(av_status="OBSERVATION", av_reason="NO_TRIGGER", av_executable=False),
            expected_status="NO_TRADE",
            expected_side="NONE",
            expected_reasons=["NO_TRIGGER"],
        ),
        "equilibrium_low_volume": SyntheticFusionScenario(
            name="equilibrium_low_volume",
            description="تعادل با حجم ناکافی باید بلوک شود",
            context=_fusion_context(av_h4_zone="EQUILIBRIUM", av_status="OBSERVATION", av_reason="LOW_VOLUME", av_executable=False),
            expected_status="NO_TRADE",
            expected_side="NONE",
            expected_reasons=["LOW_VOLUME"],
        ),
        "equilibrium_healthy_volume": SyntheticFusionScenario(
            name="equilibrium_healthy_volume",
            description="تعادل با حجم کافی و تایید کامل",
            context=_fusion_context(av_h4_zone="EQUILIBRIUM", av_reason="OK", av_executable=True),
            expected_status="EXECUTE_READY",
            expected_side="BUY",
            expected_sl_source="GHOST_M15",
            expected_tp_source="WALL_PROJECTED_PATH",
            expected_reasons=[],
        ),
        "missing_delta_blocks_trade": SyntheticFusionScenario(
            name="missing_delta_blocks_trade",
            description="نبود دلتا باید از آواندرا رد شود",
            context=_fusion_context(av_status="OBSERVATION", av_reason="NO_DELTA", av_executable=False),
            expected_status="NO_TRADE",
            expected_side="NONE",
            expected_reasons=["NO_DELTA"],
        ),
        "weekend_gap_data_guard": SyntheticFusionScenario(
            name="weekend_gap_data_guard",
            description="شکاف آخرهفته و تعطیلی تقویمی در گاست نباید از روی داده خراب عبور کند",
            context=_fusion_context(ghost_tf=None, ghost_hard_error=True),
            expected_status="NO_TRADE",
            expected_side="NONE",
            expected_reasons=["GHOST_DATA_ERROR"],
        ),
    }
    for item in scenarios.values():
        if item.expected_reasons is None:
            item.expected_reasons = []
    return scenarios


def generate_limited_variant(
    scenario: SyntheticFusionScenario,
    *,
    session_shift_hours: int = 0,
    entry_zone_width_scale: float = 1.0,
    stop_distance_scale: float = 1.0,
    volume_factor: float = 1.0,
    delta_sign: float = 1.0,
    sweep_intensity: float = 1.0,
) -> SyntheticFusionScenario:
    ctx = scenario.context
    entry_zone = ctx.avandra.entry_zone
    new_zone = entry_zone
    if entry_zone is not None:
        midpoint = entry_zone.midpoint()
        half_width = abs(float(entry_zone.top) - float(entry_zone.bottom)) * 0.5 * max(0.1, float(entry_zone_width_scale))
        new_zone = EntryZone(
            top=float(midpoint + half_width),
            bottom=float(midpoint - half_width),
            source=str(entry_zone.source),
        )

    new_av_side = str(ctx.avandra.side or "BUY").upper()
    new_entry = float(ctx.avandra.entry if ctx.avandra.entry is not None else (new_zone.midpoint() if new_zone is not None else 0.0))
    base_sl = float(ctx.avandra.sl if ctx.avandra.sl is not None else new_entry)
    risk_dist = abs(new_entry - base_sl) * max(0.1, float(stop_distance_scale))
    if new_av_side == "BUY":
        new_sl = new_entry - risk_dist
    else:
        new_sl = new_entry + risk_dist

    ghost_candidates = list(ctx.ghost.candidates or [])
    selected_sl = ctx.ghost.selected_sl
    if selected_sl is not None:
        selected_sl = float(new_sl if ctx.ghost.selected_tf == "NONE" else new_sl)
    adjusted_candidates: List[GhostStopCandidate] = []
    for candidate in ghost_candidates:
        candidate_dist = abs(new_entry - float(candidate.sl)) * max(0.1, float(stop_distance_scale))
        if new_av_side == "BUY":
            candidate_sl = new_entry - candidate_dist
        else:
            candidate_sl = new_entry + candidate_dist
        adjusted_candidates.append(
            GhostStopCandidate(
                timeframe=str(candidate.timeframe),
                sl=float(candidate_sl),
                anchor_type=str(candidate.anchor_type),
                status=str(candidate.status),
            )
        )

    new_killzone = str(ctx.avandra.killzone)
    if int(session_shift_hours) >= 4:
        new_killzone = "LONDON"
    elif int(session_shift_hours) <= -4:
        new_killzone = "ASIA"

    new_strong_path = bool(ctx.wall.strong_path and float(volume_factor) >= 0.75 and float(sweep_intensity) >= 0.75)
    new_reason = str(ctx.avandra.reason)
    new_executable = bool(ctx.avandra.executable)
    if float(delta_sign) < 0:
        new_reason = "NO_DELTA"
        new_executable = False
    elif float(sweep_intensity) < 0.5:
        new_reason = "NO_TRIGGER"
        new_executable = False

    new_context = FusionContext(
        symbol=str(ctx.symbol),
        ts_utc=int(ctx.ts_utc),
        itee=replace(ctx.itee),
        avandra=replace(
            ctx.avandra,
            executable=bool(new_executable),
            status=str(ctx.avandra.status if new_executable else "OBSERVATION"),
            entry=float(new_entry),
            entry_zone=new_zone,
            sl=float(new_sl),
            score=max(0, int(round(float(ctx.avandra.score) * max(0.25, float(volume_factor))))),
            size_factor=float(ctx.avandra.size_factor) * max(0.25, float(volume_factor)),
            killzone=str(new_killzone),
            reason=str(new_reason),
        ),
        ghost=replace(
            ctx.ghost,
            selected_sl=None if selected_sl is None else float(selected_sl),
            candidates=adjusted_candidates,
        ),
        wall=replace(
            ctx.wall,
            strong_path=bool(new_strong_path),
            projected_target=ctx.wall.projected_target,
        ),
    )

    return SyntheticFusionScenario(
        name=f"{scenario.name}_variant",
        description=f"{scenario.description} / حالت آشفتگی محدود",
        context=new_context,
        expected_status=scenario.expected_status,
        expected_side=scenario.expected_side,
        expected_sl_source=scenario.expected_sl_source,
        expected_tp_source=scenario.expected_tp_source,
        expected_reasons=list(scenario.expected_reasons or []),
    )


__all__ = [
    "SyntheticFusionScenario",
    "build_required_scenarios",
    "generate_limited_variant",
]
