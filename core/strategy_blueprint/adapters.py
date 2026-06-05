"""Adapters from raw module outputs to blueprint v2 contracts."""

from __future__ import annotations

from typing import Any, List, Optional

from core.avandra_v9.models import AvandraResult, POIZone
from core.itee.models import ITEEResult
from core.sl_finder_ghost.models import GhostSLResult
from core.wall_hunter.models import WallHunterResult

from .fusion_contracts import (
    AvandraContext,
    EntryZone,
    GhostContext,
    GhostStopCandidate,
    ITEEContext,
    WallContext,
    WallTarget,
)


def _safe_float(raw: Any) -> Optional[float]:
    try:
        if raw is None:
            return None
        return float(raw)
    except (TypeError, ValueError):
        return None


def _side_from_text(*values: Any) -> str:
    for raw in values:
        text = str(raw or "").strip().upper()
        if "BULLISH" in text:
            return "BUY"
        if "BEARISH" in text:
            return "SELL"
    return "NONE"


def adapt_itee(result: Optional[ITEEResult]) -> ITEEContext:
    if result is None:
        return ITEEContext(
            data_error=True,
            blocked=True,
            permission_state="BLOCKED",
            blocking_reason="ITEE_MISSING",
            regime_class="blocked",
            allowed_side="NONE",
            combined_bias="NONE",
            entry_reason="ITEE_MISSING",
            trend_phase="UNKNOWN",
            tes=100.0,
            reversal_zones=[],
            raw=None,
        )
    flags = getattr(result, "flags", None)
    mtf_bias = getattr(result, "mtf_bias", None)
    combined_bias = str(getattr(mtf_bias, "combined_bias", "NONE") or "NONE").strip().upper()
    entry_reason = str(getattr(mtf_bias, "entry_reason", "WAIT") or "WAIT").strip().upper()
    entry_ready = bool(getattr(mtf_bias, "entry_ready", False))
    explicit_side = str(getattr(mtf_bias, "direction_side", "NONE") or "NONE").strip().upper()
    side = explicit_side if explicit_side in {"BUY", "SELL"} else _side_from_text(combined_bias, entry_reason)
    specific_wait_reasons = {
        "WAIT_H4_RANGE",
        "WAIT_H1_BULLISH_FLIP",
        "WAIT_H1_BEARISH_FLIP",
        "D1_RANGE",
    }
    regime_class = "trend"
    if "PULLBACK" in combined_bias:
        regime_class = "pullback"
    elif "PROBE" in combined_bias or str(getattr(mtf_bias, "D1", "") or "").strip().upper() == "RANGE":
        regime_class = "range_probe"
    bias_side = _side_from_text(combined_bias, entry_reason)
    if regime_class == "trend" and bias_side in {"BUY", "SELL"} and side in {"BUY", "SELL"} and bias_side != side:
        regime_class = "pullback"
    blocked_reason = "OK"
    blocked = False
    permission_state = "ALLOWED"
    data_error = bool(getattr(flags, "data_error", False))
    if data_error:
        blocked = True
        permission_state = "BLOCKED"
        blocked_reason = str(getattr(flags, "reason", "ITEE_DATA_ERROR") or "ITEE_DATA_ERROR")
    elif side == "NONE":
        blocked = True
        permission_state = "BLOCKED"
        blocked_reason = "ITEE_SIDE_UNRESOLVED"
    elif bool(getattr(flags, "choppy", False)):
        blocked = True
        permission_state = "BLOCKED"
        blocked_reason = "ITEE_CHOPPY"
    elif bool(getattr(flags, "uncertain", False)):
        blocked = False
        permission_state = "CONDITIONAL"
        blocked_reason = entry_reason if entry_reason in specific_wait_reasons else "ITEE_UNCERTAIN"
    elif bool(getattr(flags, "no_trade", False)):
        blocked = False
        permission_state = "CONDITIONAL"
        blocked_reason = str(getattr(flags, "reason", "ITEE_NO_TRADE") or "ITEE_NO_TRADE")
    elif not entry_ready and side != "NONE":
        blocked = False
        permission_state = "CONDITIONAL"
        blocked_reason = entry_reason or "ITEE_WAIT"
    elif not entry_ready:
        blocked = True
        permission_state = "BLOCKED"
        blocked_reason = entry_reason or "ITEE_WAIT"
    reversal_zones = list(getattr(result, "reversal_zones", None) or [])
    return ITEEContext(
        data_error=data_error,
        blocked=bool(blocked),
        permission_state=str(permission_state),
        blocking_reason=str(blocked_reason),
        regime_class=str(regime_class),
        allowed_side=str(side),
        combined_bias=str(combined_bias),
        entry_reason=str(entry_reason),
        trend_phase=str(getattr(result, "trend_phase", "UNKNOWN") or "UNKNOWN"),
        tes=float(getattr(result, "trend_exhaustion_score", 100.0) or 100.0),
        reversal_zones=reversal_zones,
        raw=result,
    )


def _zone_from_poi(poi: Optional[POIZone], *, fallback_entry: Optional[float]) -> Optional[EntryZone]:
    if poi is not None:
        return EntryZone(
            top=float(poi.top),
            bottom=float(poi.bottom),
            source=f"AVANDRA_{str(poi.tf).upper()}_{str(poi.kind).upper()}",
        )
    if fallback_entry is None:
        return None
    return EntryZone(top=float(fallback_entry), bottom=float(fallback_entry), source="AVANDRA_ENTRY")


def adapt_avandra(result: Optional[AvandraResult]) -> AvandraContext:
    if result is None:
        return AvandraContext(
            data_error=True,
            executable=False,
            status="NO-TRADE",
            side="NONE",
            entry=None,
            entry_zone=None,
            sl=None,
            tp=[None, None, None],
            killzone="NONE",
            h4_zone="UNKNOWN",
            score=0,
            setup_family="NEUTRAL",
            trend_alignment_strength=0,
            size_factor=1.0,
            reason="AVANDRA_MISSING",
            raw=None,
        )
    execution = getattr(result, "execution", None)
    levels = getattr(result, "levels", None)
    metrics = getattr(result, "metrics", None)
    flags = getattr(result, "flags", None)
    entry = _safe_float(getattr(execution, "entry", None))
    zone = _zone_from_poi(getattr(levels, "poi_zone", None), fallback_entry=entry)
    tp_raw = list(getattr(execution, "tp", []) or [])
    while len(tp_raw) < 3:
        tp_raw.append(None)
    return AvandraContext(
        data_error=bool(getattr(flags, "data_error", False)),
        executable=str(getattr(execution, "status", "") or "").strip().upper() in {"SET-READY", "CONDITIONAL"},
        status=str(getattr(execution, "status", "NO-TRADE") or "NO-TRADE").strip().upper(),
        side=str(getattr(execution, "side", "NONE") or "NONE").strip().upper(),
        entry=entry,
        entry_zone=zone,
        sl=_safe_float(getattr(execution, "sl", None)),
        tp=[_safe_float(x) for x in tp_raw[:3]],
        killzone=str(getattr(result, "killzone", "NONE") or "NONE").strip().upper(),
        h4_zone=str(getattr(metrics, "h4_zone", "UNKNOWN") or "UNKNOWN").strip().upper(),
        score=int(getattr(getattr(result, "trap_info", None), "confidence_score", 0) or 0),
        setup_family=str(getattr(metrics, "setup_family", "NEUTRAL") or "NEUTRAL").strip().upper(),
        trend_alignment_strength=int(getattr(metrics, "trend_alignment_strength", 0) or 0),
        size_factor=float(getattr(execution, "size_factor", 1.0) or 1.0),
        reason=str(getattr(flags, "reason", "OK") or "OK"),
        raw=result,
    )


def adapt_ghost(result: Optional[GhostSLResult]) -> GhostContext:
    if result is None:
        return GhostContext(
            data_error=True,
            hard_fail=True,
            blocking_reason="GHOST_MISSING",
            selected_sl=None,
            selected_tf="NONE",
            candidates=[],
            raw=None,
        )
    candidates: List[GhostStopCandidate] = []
    hard_error = False
    blocking_reason = "NO_PASSING_GHOST_STOP"
    selected_sl = None
    selected_tf = "NONE"
    for tf_name in ("M15", "H1", "H4"):
        tf_res = getattr(result, tf_name, None)
        status = str(getattr(tf_res, "status", "") or "").strip().upper()
        sl_val = _safe_float(getattr(tf_res, "sl_price", None))
        if status.startswith("ERR_"):
            hard_error = True
            blocking_reason = status
        if status == "PASS" and sl_val is not None:
            candidates.append(
                GhostStopCandidate(
                    timeframe=str(tf_name),
                    sl=float(sl_val),
                    anchor_type=str(getattr(tf_res, "anchor_type", "NONE") or "NONE"),
                    status=status,
                )
            )
            if selected_sl is None:
                selected_sl = float(sl_val)
                selected_tf = str(tf_name)
    return GhostContext(
        data_error=bool(hard_error),
        hard_fail=bool(hard_error),
        blocking_reason=str(blocking_reason if hard_error or not candidates else "OK"),
        selected_sl=None if selected_sl is None else float(selected_sl),
        selected_tf=str(selected_tf),
        candidates=candidates,
        raw=result,
    )


def _append_unique_target(targets: List[WallTarget], price: Optional[float], source: str, *, target_type: str) -> None:
    if price is None:
        return
    val = float(price)
    for item in targets:
        if abs(float(item.price) - val) <= 1e-9:
            return
    targets.append(WallTarget(price=val, source=str(source), target_type=str(target_type or "NONE").upper()))


def adapt_wall(result: Optional[WallHunterResult]) -> WallContext:
    if result is None:
        return WallContext(
            data_error=True,
            strong_path=False,
            blocking_reason="WALL_MISSING",
            projected_target=None,
            projected_path="NONE",
            targets=[],
            raw=None,
        )
    projected = getattr(result, "projected_path", None)
    projected_target = _safe_float(getattr(projected, "target_level", None))
    projected_path = str(getattr(projected, "projected_path", "UNDEFINED") or "UNDEFINED")
    projected_target_type = str(getattr(projected, "target_type", "NONE") or "NONE").upper()
    targets: List[WallTarget] = []
    for pool in list(getattr(result, "liquidity_pools", []) or []):
        price = _safe_float(getattr(pool, "price", None))
        pool_type = str(getattr(pool, "type", "NONE") or "NONE").upper()
        _append_unique_target(
            targets,
            price,
            f"WALL_POOL_{pool_type}",
            target_type=pool_type,
        )
    # Concrete liquidity pools must come first; projected path is a structural
    # thesis and should not overshadow an actual mapped pool at the same level.
    _append_unique_target(
        targets,
        projected_target,
        "WALL_PROJECTED_PATH",
        target_type=projected_target_type,
    )
    strong_path = projected_target is not None and projected_path not in {
        "UNDEFINED",
        "FALLBACK_TO_HIGHEST_SCORE_POOL",
    } and not projected_path.startswith("WEAK_")
    return WallContext(
        data_error=False,
        strong_path=bool(strong_path),
        blocking_reason="OK" if targets else "WALL_NO_TARGET",
        projected_target=projected_target,
        projected_path=projected_path,
        targets=targets,
        raw=result,
    )
