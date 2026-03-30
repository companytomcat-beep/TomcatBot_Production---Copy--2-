"""Top-level orchestrator for Wall Hunter H4 context analysis."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from .indicators import atr14, sma_volume20
from .liquidity import build_liquidity_levels
from .models import (
    Candle,
    ProjectedPath,
    ReactionLogic,
    WallHunterDataError,
    WallHunterResult,
)
from .ob_fvg import build_ob_fvg_state
from .pivots import detect_pivots_n3
from .structure import detect_structure_events, last_confirmed_direction
from .sweeps import detect_sweeps


def _coerce_candles(raw: Sequence[Any]) -> List[Candle]:
    out = [Candle.from_obj(x) for x in raw]
    out = sorted(out, key=lambda c: int(c.timestamp))
    dedup: List[Candle] = []
    seen = set()
    for c in out:
        ts = int(c.timestamp)
        if ts in seen:
            continue
        seen.add(ts)
        dedup.append(c)
    return dedup


def _to_num_series(vals: Sequence[Optional[float]]) -> List[Optional[float]]:
    out: List[Optional[float]] = []
    for v in vals:
        if v is None:
            out.append(None)
        else:
            out.append(float(v))
    return out


def _resolve_projected_path(
    candles: Sequence[Candle],
    liquidity_levels: Sequence[Any],
    sweeps: Sequence[Any],
    last_dir: str,
    pip_size: float,
    *,
    direction_source: str = "CONFIRMED",
) -> tuple[ProjectedPath, ReactionLogic]:
    if not candles:
        path = ProjectedPath(target_type="NONE", target_level=None, projected_path="UNDEFINED")
        react = ReactionLogic(
            reversal_trigger="NO_DATA",
            continuation_trigger="NO_DATA",
            conditions={},
        )
        return path, react

    last_close = float(candles[-1].close)
    target = None
    target_type = "NONE"
    projected = "UNDEFINED"
    if str(last_dir) == "UP":
        cands = [l for l in liquidity_levels if str(l.type) == "BSL" and float(l.price) >= last_close]
        cands = sorted(cands, key=lambda l: float(l.price))
        if cands:
            target = float(cands[0].price)
            target_type = "BSL"
            projected = (
                "WEAK_BULLISH_PRESSURE_TO_BUY_SIDE_LIQUIDITY"
                if str(direction_source).upper() == "RECENT_PRESSURE"
                else "BULLISH_CONTINUATION_TO_BUY_SIDE_LIQUIDITY"
            )
    elif str(last_dir) == "DOWN":
        cands = [l for l in liquidity_levels if str(l.type) == "SSL" and float(l.price) <= last_close]
        cands = sorted(cands, key=lambda l: float(l.price), reverse=True)
        if cands:
            target = float(cands[0].price)
            target_type = "SSL"
            projected = (
                "WEAK_BEARISH_PRESSURE_TO_SELL_SIDE_LIQUIDITY"
                if str(direction_source).upper() == "RECENT_PRESSURE"
                else "BEARISH_CONTINUATION_TO_SELL_SIDE_LIQUIDITY"
            )

    if target is None and liquidity_levels:
        top = sorted(liquidity_levels, key=lambda l: float(l.score), reverse=True)[0]
        target = float(top.price)
        target_type = str(top.type)
        projected = "FALLBACK_TO_HIGHEST_SCORE_POOL"

    near_target_sweep = False
    if target is not None:
        for sw in sweeps:
            if abs(float(sw.pivot_price) - float(target)) <= max(float(pip_size), float(pip_size) * 3.0):
                near_target_sweep = True
                break

    reversal_trigger = "SWEEP_AT_TARGET_AND_RECLAIM"
    continuation_trigger = "CLOSE_BEYOND_TARGET_PLUS_BUFFER_WITH_VOLUME"
    conditions: Dict[str, Any] = {
        "target_type": target_type,
        "target_level": target,
        "near_target_sweep": near_target_sweep,
        "continuation_requires_volume_gate": True,
    }
    return (
        ProjectedPath(target_type=target_type, target_level=target, projected_path=projected),
        ReactionLogic(
            reversal_trigger=reversal_trigger,
            continuation_trigger=continuation_trigger,
            conditions=conditions,
        ),
    )


def _infer_recent_pressure_direction(
    events: Sequence[Any],
    current_index: int,
    *,
    lookback_bars: int = 36,
) -> tuple[str, Dict[str, Any]]:
    recent_events = [
        ev
        for ev in list(events)
        if (int(current_index) - int(getattr(ev, "index", current_index))) <= int(lookback_bars)
    ]
    bull_score = 0.0
    bear_score = 0.0
    bull_count = 0
    bear_count = 0
    bull_confirmed_count = 0
    bear_confirmed_count = 0
    for ev in recent_events:
        direction = str(getattr(ev, "direction", "")).upper()
        base = 1.25 if str(getattr(ev, "type", "")).upper() == "CHOCH" else 1.0
        confirmed = bool(getattr(ev, "institutional_confirmed", False))
        if confirmed:
            base += 0.5
        if direction == "BULL":
            bull_score += float(base)
            bull_count += 1
            if confirmed:
                bull_confirmed_count += 1
        elif direction == "BEAR":
            bear_score += float(base)
            bear_count += 1
            if confirmed:
                bear_confirmed_count += 1
    score_gap = abs(float(bull_score) - float(bear_score))
    if bull_score <= 0.0 and bear_score <= 0.0:
        direction = "UNKNOWN"
    elif score_gap < 0.75:
        direction = "UNKNOWN"
    else:
        direction = "UP" if bull_score > bear_score else "DOWN"
    return direction, {
        "recent_pressure_direction": str(direction),
        "recent_pressure_bull_score": float(bull_score),
        "recent_pressure_bear_score": float(bear_score),
        "recent_pressure_score_gap": float(score_gap),
        "recent_pressure_bull_count": int(bull_count),
        "recent_pressure_bear_count": int(bear_count),
        "recent_pressure_bull_confirmed_count": int(bull_confirmed_count),
        "recent_pressure_bear_confirmed_count": int(bear_confirmed_count),
        "recent_pressure_lookback_bars": int(lookback_bars),
    }


def _effective_last_confirmed_direction(
    events: Sequence[Any],
    current_index: int,
    *,
    max_confirmed_age_bars: int = 24,
    recent_opposite_lookback_bars: int = 36,
    min_recent_opposite_events: int = 1,
) -> tuple[str, Dict[str, Any]]:
    last_confirmed = None
    for ev in reversed(list(events)):
        if bool(getattr(ev, "institutional_confirmed", False)):
            last_confirmed = ev
            break

    if last_confirmed is None:
        return "UNKNOWN", {
            "last_confirmed_direction_raw": "UNKNOWN",
            "last_confirmed_direction_effective": "UNKNOWN",
            "last_confirmed_direction_age_bars": None,
            "recent_opposite_events_after_last_confirmed": 0,
            "direction_stale": False,
        }

    raw_direction = "UP" if str(getattr(last_confirmed, "direction", "")).upper() == "BULL" else "DOWN"
    age_bars = max(0, int(current_index) - int(getattr(last_confirmed, "index", current_index)))
    recent_opposite = [
        ev
        for ev in list(events)
        if int(getattr(ev, "index", -1)) > int(getattr(last_confirmed, "index", -1))
        and str(getattr(ev, "direction", "")).upper() != str(getattr(last_confirmed, "direction", "")).upper()
        and (int(current_index) - int(getattr(ev, "index", current_index))) <= int(recent_opposite_lookback_bars)
    ]
    is_stale = bool(
        age_bars >= int(max_confirmed_age_bars)
        and len(recent_opposite) >= int(min_recent_opposite_events)
    )
    recent_pressure_direction, pressure_meta = _infer_recent_pressure_direction(
        events,
        current_index,
        lookback_bars=max(int(recent_opposite_lookback_bars), int(max_confirmed_age_bars)),
    )
    recent_pressure_confirmed_count = 0
    recent_pressure_event_count = 0
    if str(recent_pressure_direction).upper() == "UP":
        recent_pressure_confirmed_count = int(pressure_meta.get("recent_pressure_bull_confirmed_count", 0) or 0)
        recent_pressure_event_count = int(pressure_meta.get("recent_pressure_bull_count", 0) or 0)
    elif str(recent_pressure_direction).upper() == "DOWN":
        recent_pressure_confirmed_count = int(pressure_meta.get("recent_pressure_bear_confirmed_count", 0) or 0)
        recent_pressure_event_count = int(pressure_meta.get("recent_pressure_bear_count", 0) or 0)
    recent_pressure_score_gap = float(pressure_meta.get("recent_pressure_score_gap", 0.0) or 0.0)
    stale_conflict_without_confirmation = bool(
        age_bars >= int(max_confirmed_age_bars) * 4
        and str(recent_pressure_direction).upper() in {"UP", "DOWN"}
        and str(recent_pressure_direction).upper() != str(raw_direction).upper()
        and recent_pressure_event_count >= 2
        and recent_pressure_score_gap >= 1.5
    )
    stale_conflict_soft = bool(
        age_bars >= int(max_confirmed_age_bars) * 4
        and str(recent_pressure_direction).upper() in {"UP", "DOWN"}
        and str(recent_pressure_direction).upper() != str(raw_direction).upper()
        and recent_pressure_event_count >= 3
        and recent_pressure_score_gap >= 2.0
    )
    if (
        is_stale
        and str(recent_pressure_direction).upper() in {"UP", "DOWN"}
        and str(recent_pressure_direction).upper() != str(raw_direction).upper()
        and (recent_pressure_confirmed_count > 0 or stale_conflict_without_confirmation)
    ):
        effective_direction = str(recent_pressure_direction).upper()
        effective_source = "RECENT_PRESSURE"
    elif is_stale and stale_conflict_soft:
        effective_direction = "UNKNOWN"
        effective_source = "STALE_PRESSURE_CONFLICT"
    elif is_stale and str(raw_direction).upper() in {"UP", "DOWN"}:
        effective_direction = str(raw_direction).upper()
        effective_source = "STALE_CONFIRMED"
    elif is_stale:
        effective_direction = "UNKNOWN"
        effective_source = "UNKNOWN"
    else:
        effective_direction = raw_direction
        effective_source = "CONFIRMED"
    return effective_direction, {
        "last_confirmed_direction_raw": str(raw_direction),
        "last_confirmed_direction_effective": str(effective_direction),
        "effective_direction_source": str(effective_source),
        "last_confirmed_direction_age_bars": int(age_bars),
        "recent_opposite_events_after_last_confirmed": int(len(recent_opposite)),
        "direction_stale": bool(is_stale),
        **pressure_meta,
    }


def analyze_4h_context(
    candles: Sequence[Any],
    *,
    symbol: Optional[str] = None,
    pip_size: float,
    atr_mode: str = "TR",
    top_k_liquidity: int = 10,
    # Tunables (default Gem values)
    pivot_range_min: float = 0.5,
    bos_buffer: float = 0.1,
    fvg_merge_gap: float = 0.2,
    displacement_body_sum_lookahead: int = 3,
    displacement_body_sum_min: float = 2.0,
    ob_body_ratio_min: float = 0.25,
    volume_gate_mult: float = 1.5,
    allow_equal_sweep: bool = False,
    max_confirmed_direction_age_bars: int = 24,
    recent_opposite_lookback_bars: int = 36,
    min_recent_opposite_events: int = 1,
) -> WallHunterResult:
    if pip_size is None or float(pip_size) <= 0:
        raise WallHunterDataError("pip_size must be provided and > 0")

    c = _coerce_candles(candles)
    if not c:
        raise WallHunterDataError("No candle data provided")
    if len(c) > 300:
        c = c[-300:]

    atr_vals = atr14(c, mode=str(atr_mode), period=14)
    vol_sma = sma_volume20(c, period=20)

    pivots = detect_pivots_n3(
        c,
        atr14_values=atr_vals,
        pip_size=float(pip_size),
        pivot_range_min_mult=float(pivot_range_min),
    )
    pools = build_liquidity_levels(
        c,
        pivots,
        pip_size=float(pip_size),
        current_index=len(c) - 1,
    )
    if int(top_k_liquidity) > 0:
        pools = list(pools[: int(top_k_liquidity)])

    structure_events, trend_state = detect_structure_events(
        c,
        pivots,
        atr_vals,
        vol_sma,
        bos_buffer_mult=float(bos_buffer),
        volume_gate_mult=float(volume_gate_mult),
    )
    order_blocks, fvg_zones = build_ob_fvg_state(
        c,
        structure_events,
        atr_vals,
        bos_buffer_mult=float(bos_buffer),
        ob_body_ratio_min=float(ob_body_ratio_min),
        displacement_body_sum_lookahead=int(displacement_body_sum_lookahead),
        displacement_body_sum_min=float(displacement_body_sum_min),
        fvg_merge_gap=float(fvg_merge_gap),
    )
    sweeps = detect_sweeps(
        c,
        pivots,
        pools,
        atr_vals,
        pip_size=float(pip_size),
        bos_buffer_mult=float(bos_buffer),
        allow_equal_sweep=bool(allow_equal_sweep),
    )
    raw_last_dir = last_confirmed_direction(structure_events)
    effective_last_dir, direction_meta = _effective_last_confirmed_direction(
        structure_events,
        len(c) - 1,
        max_confirmed_age_bars=int(max_confirmed_direction_age_bars),
        recent_opposite_lookback_bars=int(recent_opposite_lookback_bars),
        min_recent_opposite_events=int(min_recent_opposite_events),
    )
    projected_path, reaction_logic = _resolve_projected_path(
        c,
        pools,
        sweeps,
        effective_last_dir,
        float(pip_size),
        direction_source=str(direction_meta.get("effective_direction_source", "CONFIRMED")),
    )
    meta = {
        "trend_state": str(trend_state),
        "last_confirmed_direction": str(effective_last_dir),
        "last_confirmed_direction_raw": str(raw_last_dir),
        "candles_used": int(len(c)),
        "atr_mode": str(atr_mode).upper(),
        "top_k_liquidity": int(top_k_liquidity),
    }
    meta.update(direction_meta)
    return WallHunterResult(
        symbol=symbol,
        timeframe="H4",
        pip_size=float(pip_size),
        indicators={
            "atr14": _to_num_series(atr_vals),
            "sma_vol20": _to_num_series(vol_sma),
        },
        pivots=pivots,
        liquidity_pools=pools,
        structure_events=structure_events,
        order_blocks=order_blocks,
        fvg_zones=fvg_zones,
        sweeps=sweeps,
        projected_path=projected_path,
        reaction_logic=reaction_logic,
        meta=meta,
    )
