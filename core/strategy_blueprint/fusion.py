"""Fusion rules for blueprint v2."""

from __future__ import annotations

from typing import List, Optional, Tuple

from .fusion_contracts import EntryZone, FusionContext, FusionSetup, WallTarget


def _compute_rr(side: str, entry: float, sl: float, tp1: float) -> Optional[float]:
    d = str(side or "").upper()
    if d == "BUY":
        denom = float(entry) - float(sl)
        num = float(tp1) - float(entry)
        if denom <= 0 or num <= 0:
            return None
        return num / denom
    if d == "SELL":
        denom = float(sl) - float(entry)
        num = float(entry) - float(tp1)
        if denom <= 0 or num <= 0:
            return None
        return num / denom
    return None


def _pick_entry(entry_zone: Optional[EntryZone], explicit_entry: Optional[float]) -> Tuple[Optional[float], Optional[EntryZone], str]:
    if entry_zone is not None:
        return float(entry_zone.midpoint()), entry_zone, str(entry_zone.source)
    if explicit_entry is not None:
        zone = EntryZone(top=float(explicit_entry), bottom=float(explicit_entry), source="AVANDRA_ENTRY")
        return float(explicit_entry), zone, "AVANDRA_ENTRY"
    return None, None, "NONE"


def _stop_is_valid_for_side(side: str, entry: float, sl: float) -> bool:
    side_norm = str(side or "").upper()
    if side_norm == "BUY":
        return float(sl) < float(entry)
    if side_norm == "SELL":
        return float(sl) > float(entry)
    return False


def _ordered_ghost_candidates(ctx: FusionContext, *, side: str) -> List:
    candidates = list(ctx.ghost.candidates or [])
    regime_class = str(ctx.itee.regime_class or "")
    setup_family = str(ctx.avandra.setup_family or "").upper()
    projected_path = str(ctx.wall.projected_path or "").upper()
    side_norm = str(side or "").upper()
    if (
        regime_class == "range_probe"
        and setup_family == "CONTINUATION_WEAK"
        and projected_path.startswith("WEAK_")
        and side_norm in {"BUY", "SELL"}
    ):
        priority = {"H1": 0, "M15": 1, "H4": 2}
        return sorted(candidates, key=lambda item: priority.get(str(getattr(item, "timeframe", "")).upper(), 99))
    return candidates


def _pick_stop(ctx: FusionContext, *, side: str, entry: float) -> Tuple[Optional[float], str, List[str]]:
    reasons: List[str] = []
    if ctx.ghost.data_error:
        reasons.append("GHOST_DATA_ERROR")
        if ctx.ghost.blocking_reason and str(ctx.ghost.blocking_reason).upper() != "GHOST_DATA_ERROR":
            reasons.append(str(ctx.ghost.blocking_reason))
        return None, "NONE", reasons
    for candidate in _ordered_ghost_candidates(ctx, side=side):
        candidate_sl = float(candidate.sl)
        if _stop_is_valid_for_side(side, entry, candidate_sl):
            return candidate_sl, f"GHOST_{candidate.timeframe}", reasons
    if list(ctx.ghost.candidates or []):
        reasons.append("GHOST_SL_INVALID_FOR_SIDE")
    if ctx.avandra.sl is not None and _stop_is_valid_for_side(side, entry, float(ctx.avandra.sl)):
        reasons.append("SL_FALLBACK_TO_AVANDRA")
        return float(ctx.avandra.sl), "AVANDRA_FALLBACK", reasons
    reasons.append("NO_VALID_SL")
    return None, "NONE", reasons


def _valid_target(side: str, entry: float, price: float) -> bool:
    if str(side).upper() == "BUY":
        return float(price) > float(entry)
    if str(side).upper() == "SELL":
        return float(price) < float(entry)
    return False


def _target_semantically_matches_side(side: str, target: WallTarget) -> bool:
    side_norm = str(side or "").upper()
    target_type = str(getattr(target, "target_type", "NONE") or "NONE").upper()
    if side_norm == "BUY":
        return target_type == "BSL"
    if side_norm == "SELL":
        return target_type == "SSL"
    return False


def _wall_path_conflicts_with_side(side: str, projected_path: str, *, strong_path: bool) -> bool:
    if not bool(strong_path):
        return False
    text = str(projected_path or "").strip().upper()
    if not text or text in {"NONE", "UNDEFINED", "FALLBACK_TO_HIGHEST_SCORE_POOL"}:
        return False
    if str(side).upper() == "BUY":
        return ("BEARISH" in text) or ("SELL_SIDE" in text)
    if str(side).upper() == "SELL":
        return ("BULLISH" in text) or ("BUY_SIDE" in text)
    return False


def _is_d1_range_context(ctx: FusionContext) -> bool:
    return (
        str(ctx.itee.regime_class or "") == "range_probe"
        and str(ctx.itee.entry_reason or "").upper().startswith("D1_RANGE")
    )


def _range_probe_wall_pool_supported(ctx: FusionContext, side: str) -> bool:
    for target in list(ctx.wall.targets or []):
        if _target_semantically_matches_side(side, target):
            return True
    return False


def _can_override_wall_conflict(ctx: FusionContext, side: str, regime_class: str) -> bool:
    if regime_class not in {"range_probe", "pullback"}:
        return False
    if not _range_probe_wall_pool_supported(ctx, side):
        return False
    if str(ctx.avandra.status or "").upper() not in {"SET-READY", "CONDITIONAL"}:
        return False
    if int(ctx.avandra.score or 0) < 65:
        return False
    return True


def _conditional_score_floor(ctx: FusionContext) -> int:
    setup_family = str(ctx.avandra.setup_family or "NEUTRAL").upper()
    if setup_family == "CONTINUATION_STRONG":
        return 68
    if setup_family == "CONTINUATION_WEAK":
        return 65
    if setup_family == "ZONE_REVERSAL":
        return 69
    if setup_family == "EQUILIBRIUM_BREAK":
        return 67
    return 75


def _pick_rr_promoted_index(
    side: str,
    entry: float,
    sl: float,
    rr_floor: float,
    prices: List[float],
) -> Optional[int]:
    promoted: Optional[int] = None
    for idx, price in enumerate(prices):
        rr = _compute_rr(side, entry, sl, price)
        if rr is not None and float(rr) >= float(rr_floor):
            promoted = idx
            break
    return promoted


def _wall_target_priority(target: WallTarget) -> tuple[int, float]:
    source = str(getattr(target, "source", "NONE") or "NONE").upper()
    if source.startswith("WALL_POOL_"):
        return (0, 0.0)
    if source == "WALL_PROJECTED_PATH":
        return (1, 0.0)
    return (2, 0.0)


def _pick_targets(
    ctx: FusionContext,
    side: str,
    entry: float,
    *,
    sl: float,
    rr_floor: float,
) -> Tuple[List[Optional[float]], List[str], List[str]]:
    reasons: List[str] = []
    chosen: List[Optional[float]] = []
    chosen_sources: List[str] = []
    wall_candidates: List[WallTarget] = []
    for target in list(ctx.wall.targets or []):
        if _valid_target(side, entry, float(target.price)) and _target_semantically_matches_side(side, target):
            wall_candidates.append(target)
    wall_candidates = sorted(
        wall_candidates,
        key=lambda item: (_wall_target_priority(item), abs(float(item.price) - float(entry))),
    )
    if wall_candidates:
        wall_prices = [float(item.price) for item in wall_candidates]
        promoted_idx = _pick_rr_promoted_index(side, entry, sl, rr_floor, wall_prices)
        if promoted_idx not in (None, 0):
            promoted = wall_candidates.pop(promoted_idx)
            wall_candidates.insert(0, promoted)
            reasons.append("TP_PROMOTED_FOR_RR")
    for item in wall_candidates:
        if len(chosen) >= 3:
            break
        if any(prev is not None and abs(float(prev) - float(item.price)) <= 1e-9 for prev in chosen):
            continue
        chosen.append(float(item.price))
        chosen_sources.append(str(item.source))
    if not chosen:
        reasons.append("TP_FALLBACK_TO_AVANDRA")
        fallback_candidates: List[Tuple[float, str]] = []
        for idx, val in enumerate(list(ctx.avandra.tp or [])):
            if val is None or not _valid_target(side, entry, float(val)):
                continue
            fallback_candidates.append((float(val), f"AVANDRA_TP{idx + 1}"))
        if fallback_candidates:
            promoted_idx = _pick_rr_promoted_index(
                side,
                entry,
                sl,
                rr_floor,
                [price for price, _src in fallback_candidates],
            )
            if promoted_idx not in (None, 0):
                promoted = fallback_candidates.pop(promoted_idx)
                fallback_candidates.insert(0, promoted)
                reasons.append("TP_FALLBACK_PROMOTED_FOR_RR")
        for val, source in fallback_candidates:
            chosen.append(float(val))
            chosen_sources.append(str(source))
            if len(chosen) >= 3:
                break
    while len(chosen) < 3:
        chosen.append(None)
        chosen_sources.append("NONE")
    return chosen[:3], chosen_sources[:3], reasons


def _resolve_itee_gate(ctx: FusionContext) -> Tuple[bool, str, str, Optional[str], List[str]]:
    regime_class = str(ctx.itee.regime_class or "blocked")
    itee_side = str(ctx.itee.allowed_side or "NONE").upper()
    reasons: List[str] = []
    permission_state = str(getattr(ctx.itee, "permission_state", "BLOCKED") or "BLOCKED").strip().upper()
    if permission_state == "ALLOWED":
        return True, itee_side, regime_class, None, reasons
    if permission_state == "CONDITIONAL" and itee_side in {"BUY", "SELL"}:
        reasons.append(str(ctx.itee.blocking_reason or "ITEE_CONDITIONAL").upper())
        return True, itee_side, regime_class, "ITEE_CONDITIONAL", reasons
    reasons.append(str(ctx.itee.blocking_reason or "ITEE_BLOCKED").upper())
    return False, itee_side, regime_class, None, reasons


def _allow_conditional_execute(
    ctx: FusionContext,
    *,
    side: str,
    rr: Optional[float],
    rr_floor: float,
    sl_source: str,
    tp_sources: List[str],
) -> bool:
    permission_reason = str(ctx.itee.blocking_reason or "").upper()
    if permission_reason == "ITEE_CHOPPY":
        return False
    if str(ctx.avandra.status or "").upper() != "SET-READY":
        return False
    score_floor = _conditional_score_floor(ctx)
    setup_family = str(ctx.avandra.setup_family or "NEUTRAL").upper()
    if int(ctx.avandra.score or 0) < int(score_floor):
        return False
    if str(sl_source) == "AVANDRA_FALLBACK":
        return False
    if str(tp_sources[0]).upper().startswith("AVANDRA_"):
        return False
    if rr is None or float(rr) < float(rr_floor):
        return False
    if str(ctx.itee.allowed_side or "NONE").upper() != str(side or "NONE").upper():
        return False
    if _wall_path_conflicts_with_side(side, ctx.wall.projected_path, strong_path=bool(ctx.wall.strong_path)) and not _can_override_wall_conflict(ctx, side, str(ctx.itee.regime_class or "")):
        return False

    range_wall_supported = _range_probe_wall_pool_supported(ctx, side)
    if permission_reason == "D1_RANGE":
        if not _is_d1_range_context(ctx):
            return False
        if not bool(ctx.wall.strong_path) and not range_wall_supported:
            return False
        if float(ctx.itee.tes or 100.0) > 60.0:
            return False
        return True

    if permission_reason in {"WAIT_H4_RANGE", "WAIT_H1_BULLISH_FLIP", "WAIT_H1_BEARISH_FLIP"}:
        if setup_family not in {"CONTINUATION_STRONG", "CONTINUATION_WEAK", "ZONE_REVERSAL"}:
            return False
        if int(ctx.avandra.trend_alignment_strength or 0) < 1:
            return False
        if not bool(ctx.wall.strong_path) and not range_wall_supported:
            return False
        return True

    if permission_reason == "ITEE_UNCERTAIN":
        if float(ctx.itee.tes or 100.0) > 58.0:
            return False
        if setup_family not in {"CONTINUATION_STRONG", "CONTINUATION_WEAK"}:
            return False
        if int(ctx.avandra.trend_alignment_strength or 0) < 1:
            return False
        if not bool(ctx.wall.strong_path) and not range_wall_supported:
            return False
        return True

    return False


def _no_trade(ctx: FusionContext, reasons: List[str], *, side: str = "NONE", entry: Optional[float] = None, entry_zone: Optional[EntryZone] = None) -> FusionSetup:
    return FusionSetup(
        status="NO_TRADE",
        symbol=ctx.symbol,
        ts_utc=ctx.ts_utc,
        side=str(side),
        regime_class=str(ctx.itee.regime_class),
        entry=None if entry is None else float(entry),
        entry_zone=entry_zone,
        sl=None,
        sl_source="NONE",
        tp=[None, None, None],
        tp_sources=["NONE", "NONE", "NONE"],
        rr=None,
        size_factor=0.0,
        reasons=list(reasons or []),
        metadata={},
    )


def fuse_context(ctx: FusionContext, *, rr_floor: float = 1.0) -> FusionSetup:
    reasons: List[str] = []
    itee_ok, effective_itee_side, regime_class, itee_override, itee_reasons = _resolve_itee_gate(ctx)
    reasons.extend(list(itee_reasons or []))
    if not itee_ok:
        return _no_trade(ctx, reasons)
    if ctx.avandra.data_error or not ctx.avandra.executable:
        reasons.append(ctx.avandra.reason or "AVANDRA_NOT_EXECUTABLE")
        return _no_trade(ctx, reasons)

    side = str(ctx.avandra.side or "NONE").upper()
    if side != str(effective_itee_side or "NONE").upper():
        reasons.append("ITEE_AVANDRA_SIDE_CONFLICT")
        return _no_trade(ctx, reasons, side=side, entry_zone=ctx.avandra.entry_zone)
    wall_conflict = _wall_path_conflicts_with_side(side, ctx.wall.projected_path, strong_path=ctx.wall.strong_path)
    wall_conflict_overridden = wall_conflict and _can_override_wall_conflict(ctx, side, regime_class)
    if wall_conflict and not wall_conflict_overridden:
        reasons.append("WALL_PATH_SIDE_CONFLICT")
        return _no_trade(ctx, reasons, side=side, entry_zone=ctx.avandra.entry_zone)
    if wall_conflict_overridden:
        reasons.append("WALL_CONFLICT_LOCAL_POOL_CONFIRMED")

    entry, entry_zone, entry_source = _pick_entry(ctx.avandra.entry_zone, ctx.avandra.entry)
    if entry is None or entry_zone is None:
        reasons.append("AVANDRA_ENTRY_MISSING")
        setup = _no_trade(ctx, reasons, side=side)
        setup.metadata["entry_source"] = entry_source
        return setup
    if not entry_zone.contains(float(entry)):
        reasons.append("ENTRY_OUTSIDE_ZONE")
        setup = _no_trade(ctx, reasons, side=side, entry=float(entry), entry_zone=entry_zone)
        setup.metadata["entry_source"] = entry_source
        return setup

    sl, sl_source, sl_reasons = _pick_stop(ctx, side=side, entry=float(entry))
    reasons.extend(sl_reasons)
    if sl is None:
        setup = _no_trade(ctx, reasons, side=side, entry=float(entry), entry_zone=entry_zone)
        setup.metadata["entry_source"] = entry_source
        return setup

    tp_values, tp_sources, tp_reasons = _pick_targets(
        ctx,
        side,
        float(entry),
        sl=float(sl),
        rr_floor=float(rr_floor),
    )
    reasons.extend(tp_reasons)
    if tp_values[0] is None:
        reasons.append("NO_VALID_TARGETS")
        setup = _no_trade(ctx, reasons, side=side, entry=float(entry), entry_zone=entry_zone)
        setup.sl = float(sl)
        setup.sl_source = str(sl_source)
        setup.metadata["entry_source"] = entry_source
        return setup

    rr = _compute_rr(side, float(entry), float(sl), float(tp_values[0]))
    status = "EXECUTE_READY"
    if rr is None or float(rr) < float(rr_floor):
        status = "SETUP_READY"
        reasons.append("RR_BELOW_FLOOR")
    if str(itee_override or "").strip():
        permission_reason = str(ctx.itee.blocking_reason or "").upper()
        if _allow_conditional_execute(
            ctx,
            side=side,
            rr=rr,
            rr_floor=float(rr_floor),
            sl_source=str(sl_source),
            tp_sources=tp_sources,
        ):
            if permission_reason == "D1_RANGE":
                reasons.append("D1_RANGE_STRONG_STACK_CONFIRMED")
            else:
                reasons.append("ITEE_CONDITIONAL_STACK_CONFIRMED")
        else:
            status = "SETUP_READY"
            reasons.append("ITEE_CONDITIONAL_PERMISSION")
    range_probe_wall_supported = _is_d1_range_context(ctx) and _range_probe_wall_pool_supported(ctx, side)
    if not bool(ctx.wall.strong_path) and not range_probe_wall_supported:
        status = "SETUP_READY"
        reasons.append("WALL_WEAK_PATH_ONLY")
    elif range_probe_wall_supported and not bool(ctx.wall.strong_path):
        reasons.append("RANGE_PROBE_WALL_POOL_CONFIRMED")
    if str(sl_source) == "AVANDRA_FALLBACK":
        status = "SETUP_READY"
        reasons.append("SL_MODULE_FALLBACK_ONLY")
    if str(tp_sources[0]).upper().startswith("AVANDRA_"):
        status = "SETUP_READY"
        reasons.append("TP_MODULE_FALLBACK_ONLY")

    size_factor = float(ctx.avandra.size_factor or 1.0)
    if regime_class in {"pullback", "range_probe"}:
        size_factor *= 0.75
    if str(sl_source) == "AVANDRA_FALLBACK":
        size_factor *= 0.5
    if not bool(ctx.wall.strong_path):
        size_factor *= 0.75

    return FusionSetup(
        status=status,
        symbol=ctx.symbol,
        ts_utc=ctx.ts_utc,
        side=side,
        regime_class=regime_class,
        entry=float(entry),
        entry_zone=entry_zone,
        sl=float(sl),
        sl_source=str(sl_source),
        tp=tp_values,
        tp_sources=tp_sources,
        rr=None if rr is None else float(rr),
        size_factor=float(size_factor),
        reasons=reasons,
        metadata={
            "entry_source": entry_source,
            "wall_strong_path": bool(ctx.wall.strong_path),
            "wall_projected_path": str(ctx.wall.projected_path),
            "itee_bias": str(ctx.itee.combined_bias),
            "itee_override": str(itee_override or ""),
            "avandra_score": int(ctx.avandra.score),
            "avandra_setup_family": str(ctx.avandra.setup_family),
        },
    )
