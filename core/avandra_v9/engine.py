"""Top-level deterministic AVANDRA v9.1 orchestrator."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

from .asia_core import compute_asia_liquidity_core
from .indicators import compute_indicator_frame
from .models import (
    AvandraDataError,
    AvandraResult,
    Candle,
    Execution,
    Flags,
    Levels,
    Metrics,
    TrapInfo,
)
from .poi import resolve_poi
from .pivots import classify_h4_zone, detect_swings_n5, infer_trend_label
from .sessions import classify_killzone
from .timezones import TEHRAN_OFFSET_MINUTES, tehran_iso
from .trap_engine import detect_delta_flip, detect_displacement, detect_sweep_candidates


TF_SECONDS: Dict[str, int] = {
    "H4": 14400,
    "H1": 3600,
    "M15": 900,
}


def _coerce_candles(raw: Sequence[Any]) -> List[Candle]:
    out = [Candle.from_obj(r) for r in raw]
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


def _drop_last(candles: List[Candle], *, exclude_last_candle: bool) -> List[Candle]:
    if not exclude_last_candle:
        return list(candles)
    if len(candles) <= 1:
        return []
    return list(candles[:-1])


def _validate_recent_gap(
    candles: Sequence[Candle],
    *,
    tf: str,
    window_seconds: int = 86400,
    max_gap_intervals: int = 1,
) -> None:
    if len(candles) < 2:
        return
    step = int(TF_SECONDS[str(tf).upper()])
    allowed_dt = max(step, int(step * max(1, int(max_gap_intervals))))
    last_ts = int(candles[-1].timestamp)
    window_start = int(last_ts - int(window_seconds))
    for i in range(1, len(candles)):
        cur_ts = int(candles[i].timestamp)
        prev_ts = int(candles[i - 1].timestamp)
        dt = cur_ts - prev_ts
        if dt <= 0:
            raise AvandraDataError(f"{tf} non-monotonic timestamps")
        # Enforce strict-gap checks only when the full jump occurs inside the analysis window.
        if cur_ts >= window_start and prev_ts >= window_start and dt > allowed_dt:
            raise AvandraDataError(
                f"{tf} gap>{allowed_dt}s detected inside analysis-day window (dt={dt})"
            )


def _observation_result(
    *,
    asset: str,
    ts_utc: int,
    offset_minutes: int,
    bias: str,
    killzone: str,
    reason: str,
    levels: Levels,
    metrics: Metrics,
    data_error: bool = False,
) -> AvandraResult:
    return AvandraResult(
        asset=str(asset),
        timestamp_tehran=tehran_iso(ts_utc, offset_minutes=offset_minutes),
        bias=str(bias),
        killzone=str(killzone),
        trap_info=TrapInfo(type="NONE", confidence_score=0, probability_pct=0.0),
        levels=levels,
        execution=Execution(
            status="NO-TRADE" if data_error else "OBSERVATION",
            side="NONE",
            entry=None,
            sl=None,
            tp=[None, None, None],
            rr=None,
            risk_mode="FULL",
            size_factor=1.0,
        ),
        metrics=metrics,
        flags=Flags(data_error=bool(data_error), reason=str(reason)),
    )


def score_components(
    *,
    killzone: str,
    h4_zone: str,
    side: str,
    displacement_valid: bool,
    displacement_vol_mult: float,
    sweep_points: float,
    delta_flip: str,
    mtf_confluence_points: float,
    direction_hint: str = "NONE",
    h4_trend_label: str = "NEUTRAL",
    h1_trend_label: str = "NEUTRAL",
) -> Dict[str, float | int]:
    setup_family = _infer_setup_family(
        h4_zone=h4_zone,
        side=side,
        direction_hint=direction_hint,
        h4_trend_label=h4_trend_label,
        h1_trend_label=h1_trend_label,
        displacement_valid=displacement_valid,
        displacement_vol_mult=displacement_vol_mult,
    )
    killzone_points = 15.0 if str(killzone) == "PRE_NY" else 0.0
    if setup_family == "ZONE_REVERSAL":
        bias_points = 20.0
    elif setup_family == "EQUILIBRIUM_BREAK":
        bias_points = 20.0
    elif setup_family == "CONTINUATION_STRONG":
        bias_points = 23.0
    elif setup_family == "CONTINUATION_WEAK":
        bias_points = 16.0
    else:
        bias_points = 0.0
    displacement_points = 25.0 if displacement_valid else 0.0
    delta_points = 10.0 if str(delta_flip) == "CONFIRMED" else 0.0
    mtf_points = max(0.0, float(mtf_confluence_points))
    raw = killzone_points + bias_points + float(sweep_points) + displacement_points + delta_points + mtf_points
    score = max(0.0, min(100.0, float(raw)))
    confidence = int(round(score))
    return {
        "killzone_points": float(killzone_points),
        "bias_points": float(bias_points),
        "sweep_points": float(sweep_points),
        "displacement_points": float(displacement_points),
        "delta_points": float(delta_points),
        "mtf_points": float(mtf_points),
        "score_raw": float(raw),
        "score": float(score),
        "confidence": int(confidence),
        "setup_family": str(setup_family),
    }


def _trend_alignment_strength(h4_trend_label: str, h1_trend_label: str, side: str) -> int:
    d = str(side or "").upper()
    if d not in {"BUY", "SELL"}:
        return 0
    target = "BULLISH" if d == "BUY" else "BEARISH"
    score = 0
    if str(h4_trend_label or "").upper() == target:
        score += 1
    if str(h1_trend_label or "").upper() == target:
        score += 1
    return score


def _infer_setup_family(
    *,
    h4_zone: str,
    side: str,
    direction_hint: str,
    h4_trend_label: str,
    h1_trend_label: str,
    displacement_valid: bool,
    displacement_vol_mult: float,
) -> str:
    side_norm = str(side or "").upper()
    if side_norm not in {"BUY", "SELL"}:
        return "NEUTRAL"
    zone = str(h4_zone or "").upper()
    if zone == "PREMIUM" and side_norm == "SELL":
        return "ZONE_REVERSAL"
    if zone == "DISCOUNT" and side_norm == "BUY":
        return "ZONE_REVERSAL"
    if zone == "EQUILIBRIUM" and displacement_valid and float(displacement_vol_mult) >= 2.0:
        return "EQUILIBRIUM_BREAK"
    strength = _trend_alignment_strength(h4_trend_label, h1_trend_label, side_norm)
    hint_match = str(direction_hint or "NONE").upper() == side_norm
    if hint_match and strength >= 2:
        return "CONTINUATION_STRONG"
    if hint_match and strength == 1:
        return "CONTINUATION_WEAK"
    return "NEUTRAL"


def _has_h4_h1_trend_conflict(h4_trend_label: str, h1_trend_label: str, side: str) -> bool:
    if str(side or "").upper() not in {"BUY", "SELL"}:
        return False
    d = str(side or "").upper()
    h4 = str(h4_trend_label or "").upper()
    h1 = str(h1_trend_label or "").upper()
    if h4 not in {"BULLISH", "BEARISH"} or h1 not in {"BULLISH", "BEARISH"}:
        return False
    if h4 != h1:
        return True
    if d == "BUY":
        return h4 == "BEARISH"
    return h4 == "BULLISH"


def _choose_sweep_candidate(
    candidates,
    *,
    direction_hint: str,
    zone_side: str,
):
    hint_side = str(direction_hint or "NONE").upper()
    zone_side_norm = str(zone_side or "NONE").upper()
    if hint_side in {"BUY", "SELL"}:
        for candidate in candidates:
            if str(candidate.side).upper() == hint_side:
                return candidate
    if zone_side_norm in {"BUY", "SELL"}:
        for candidate in candidates:
            if str(candidate.side).upper() == zone_side_norm:
                return candidate
    return candidates[0] if candidates else None


def _choose_triggerable_sweep_candidate(
    candidates,
    frame,
    *,
    atr14: float,
    direction_hint: str,
    zone_side: str,
    h4_trend_label: str,
    h1_trend_label: str,
):
    hint_side = str(direction_hint or "NONE").upper()
    zone_side_norm = str(zone_side or "NONE").upper()
    preferred_side = hint_side if hint_side in {"BUY", "SELL"} else zone_side_norm
    if preferred_side in {"BUY", "SELL"}:
        thresholds = _displacement_thresholds(
            side=preferred_side,
            direction_hint=hint_side,
            h4_trend_label=h4_trend_label,
            h1_trend_label=h1_trend_label,
        )
        for candidate in list(candidates or []):
            if str(candidate.side or "NONE").upper() != preferred_side:
                continue
            sweep_index = int(candidate.sweep_index or 0)
            displacement = detect_displacement(
                frame,
                start_index=sweep_index,
                atr14=atr14,
                expected_side=str(candidate.side or "NONE"),
                min_body_ratio=float(thresholds["min_body_ratio"]),
                min_body_atr_mult=float(thresholds["min_body_atr_mult"]),
                min_vol_mult=float(thresholds["min_vol_mult"]),
            )
            if displacement.valid:
                return candidate, displacement
        for candidate in list(candidates or []):
            if str(candidate.side or "NONE").upper() == preferred_side:
                return candidate, None
    return _choose_sweep_candidate(
        candidates,
        direction_hint=direction_hint,
        zone_side=zone_side,
    ), None


def _displacement_thresholds(
    *,
    side: str,
    direction_hint: str,
    h4_trend_label: str,
    h1_trend_label: str,
) -> Dict[str, float]:
    strength = _trend_alignment_strength(h4_trend_label, h1_trend_label, side)
    hint_match = str(direction_hint or "NONE").upper() == str(side or "NONE").upper()
    if hint_match and strength >= 2:
        return {
            "min_body_ratio": 0.55,
            "min_body_atr_mult": 0.9,
            "min_vol_mult": 1.15,
        }
    if hint_match and strength == 1:
        return {
            "min_body_ratio": 0.58,
            "min_body_atr_mult": 1.0,
            "min_vol_mult": 1.2,
        }
    return {
        "min_body_ratio": 0.60,
        "min_body_atr_mult": 1.2,
        "min_vol_mult": 1.4,
    }


def _effective_ready_floors(
    *,
    set_ready_floor: int,
    a_plus_floor: int,
    side: str,
    direction_hint: str,
    h4_zone: str,
    h4_trend_label: str,
    h1_trend_label: str,
) -> tuple[int, int]:
    strength = _trend_alignment_strength(h4_trend_label, h1_trend_label, side)
    hint_match = str(direction_hint or "NONE").upper() == str(side or "NONE").upper()
    family = _infer_setup_family(
        h4_zone=h4_zone,
        side=side,
        direction_hint=direction_hint,
        h4_trend_label=h4_trend_label,
        h1_trend_label=h1_trend_label,
        displacement_valid=False,
        displacement_vol_mult=0.0,
    )
    ready = int(set_ready_floor)
    plus = int(a_plus_floor)
    if family == "CONTINUATION_STRONG":
        ready = min(ready, 60)
        plus = max(ready, min(plus, 82))
    elif family == "CONTINUATION_WEAK":
        ready = min(ready, 63)
        plus = max(ready, min(plus, 85))
    elif hint_match and strength >= 2:
        ready = min(ready, 65)
        plus = max(ready, min(plus, 85))
    elif hint_match and strength == 1:
        ready = min(ready, 67)
        plus = max(ready, min(plus, 88))
    return ready, plus


def analyze_avandra(
    asset: str,
    h4: Sequence[Any],
    h1: Sequence[Any],
    m15: Sequence[Any],
    *,
    tehran_offset_minutes: int = TEHRAN_OFFSET_MINUTES,
    require_delta: bool = False,
    exclude_last_candle: bool = True,
    max_gap_intervals_h4: int = 1,
    max_gap_intervals_h1: int = 1,
    max_gap_intervals_m15: int = 1,
    set_ready_threshold: int = 70,
    a_plus_threshold: int = 90,
    direction_hint: str = "NONE",
) -> AvandraResult:
    try:
        h4_c = _drop_last(_coerce_candles(h4), exclude_last_candle=exclude_last_candle)
        h1_c = _drop_last(_coerce_candles(h1), exclude_last_candle=exclude_last_candle)
        m15_c = _drop_last(_coerce_candles(m15), exclude_last_candle=exclude_last_candle)
    except Exception as exc:
        raise AvandraDataError(f"INVALID_INPUT_PAYLOAD: {exc}") from exc

    ts_last = int(m15_c[-1].timestamp) if m15_c else 0
    base_levels = Levels()
    base_metrics = Metrics()
    if len(h4_c) < 20 or len(h1_c) < 30 or len(m15_c) < 40:
        return _observation_result(
            asset=asset,
            ts_utc=ts_last,
            offset_minutes=tehran_offset_minutes,
            bias="NEUTRAL",
            killzone="NONE",
            reason="INSUFFICIENT_CANDLES",
            levels=base_levels,
            metrics=base_metrics,
            data_error=True,
        )

    try:
        _validate_recent_gap(h4_c, tf="H4", max_gap_intervals=max_gap_intervals_h4)
        _validate_recent_gap(h1_c, tf="H1", max_gap_intervals=max_gap_intervals_h1)
        _validate_recent_gap(m15_c, tf="M15", max_gap_intervals=max_gap_intervals_m15)
    except AvandraDataError as exc:
        return _observation_result(
            asset=asset,
            ts_utc=ts_last,
            offset_minutes=tehran_offset_minutes,
            bias="NEUTRAL",
            killzone="NONE",
            reason=str(exc),
            levels=base_levels,
            metrics=base_metrics,
            data_error=True,
        )

    ind_m15 = compute_indicator_frame(m15_c)
    atr14 = float(ind_m15["atr14"].iloc[-1]) if not ind_m15.empty else 0.0
    if atr14 <= 0:
        return _observation_result(
            asset=asset,
            ts_utc=ts_last,
            offset_minutes=tehran_offset_minutes,
            bias="NEUTRAL",
            killzone="NONE",
            reason="ATR14_ZERO",
            levels=base_levels,
            metrics=base_metrics,
            data_error=True,
        )

    if bool(require_delta):
        if ind_m15["delta"].isna().any():
            return _observation_result(
                asset=asset,
                ts_utc=ts_last,
                offset_minutes=tehran_offset_minutes,
                bias="NEUTRAL",
                killzone="NONE",
                reason="DELTA_REQUIRED_BUT_MISSING",
                levels=base_levels,
                metrics=Metrics(atr14=atr14),
                data_error=True,
            )

    asia = compute_asia_liquidity_core(m15_c, offset_minutes=tehran_offset_minutes)
    h4_zone_info = classify_h4_zone(h4_c)
    h4_zone = str(h4_zone_info.get("zone", "EQUILIBRIUM"))
    h4_bias = str(h4_zone_info.get("bias", "NEUTRAL"))
    h4_midpoint = float(h4_zone_info.get("midpoint", m15_c[-1].close))
    h4_range_high = float(h4_zone_info.get("range_high", m15_c[-1].high))
    h4_range_low = float(h4_zone_info.get("range_low", m15_c[-1].low))
    h4_trend_label = str(h4_zone_info.get("trend_label", "NEUTRAL"))
    h1_trend_label = infer_trend_label(detect_swings_n5(h1_c))

    if not bool(asia.get("ok")):
        return _observation_result(
            asset=asset,
            ts_utc=ts_last,
            offset_minutes=tehran_offset_minutes,
            bias=h4_bias,
            killzone="NONE",
            reason=str(asia.get("reason", "ASIA_CORE_UNAVAILABLE")),
            levels=base_levels,
            metrics=Metrics(atr14=atr14, h4_zone=h4_zone),
            data_error=False,
        )

    core_high = float(asia.get("core_high"))
    core_low = float(asia.get("core_low"))
    core_mid = float(asia.get("core_mid"))
    asia_high = float(asia.get("asia_high"))
    asia_low = float(asia.get("asia_low"))

    zone_side = "NONE"
    if h4_zone == "PREMIUM":
        zone_side = "SELL"
    elif h4_zone == "DISCOUNT":
        zone_side = "BUY"

    hint_side = str(direction_hint or "NONE").upper()
    preferred_side = hint_side if hint_side in {"BUY", "SELL"} else str(zone_side or "NONE")

    ref_high = max(asia_high, core_high)
    ref_low = min(asia_low, core_low)
    sweep_candidates = detect_sweep_candidates(m15_c, ref_high=ref_high, ref_low=ref_low, atr14=atr14)
    sweep, preselected_displacement = _choose_triggerable_sweep_candidate(
        sweep_candidates,
        ind_m15,
        atr14=atr14,
        direction_hint=preferred_side,
        zone_side=zone_side,
        h4_trend_label=h4_trend_label,
        h1_trend_label=h1_trend_label,
    )

    if sweep is None or not sweep.valid:
        levels = Levels(
            asia_core={"low": core_low, "mid": core_mid, "high": core_high},
            asia_high=asia_high,
            asia_low=asia_low,
            liquidity_swept=None,
            choch_level=None,
            poi_zone=None,
        )
        return _observation_result(
            asset=asset,
            ts_utc=ts_last,
            offset_minutes=tehran_offset_minutes,
            bias=h4_bias,
            killzone="NONE",
            reason="NO_SWEEP",
            levels=levels,
            metrics=Metrics(atr14=atr14, sweep_eps=max(0.0, 0.1 * float(atr14)), h4_zone=h4_zone),
            data_error=False,
        )

    side = str(sweep.side or "NONE")
    if hint_side in {"BUY", "SELL"}:
        side = hint_side
    elif zone_side in {"BUY", "SELL"}:
        side = zone_side

    thresholds = _displacement_thresholds(
        side=side,
        direction_hint=hint_side,
        h4_trend_label=h4_trend_label,
        h1_trend_label=h1_trend_label,
    )
    displacement = preselected_displacement or detect_displacement(
        ind_m15,
        start_index=int(sweep.sweep_index or 0),
        atr14=atr14,
        expected_side=str(sweep.side or "NONE"),
        min_body_ratio=float(thresholds["min_body_ratio"]),
        min_body_atr_mult=float(thresholds["min_body_atr_mult"]),
        min_vol_mult=float(thresholds["min_vol_mult"]),
    )
    trigger_idx = displacement.trigger_index if displacement.valid else sweep.sweep_index
    trigger_idx = int(trigger_idx if trigger_idx is not None else len(m15_c) - 1)
    trigger_ts = int(m15_c[trigger_idx].timestamp)
    killzone = classify_killzone(trigger_ts, offset_minutes=tehran_offset_minutes)
    delta_flip = detect_delta_flip(ind_m15, index=displacement.trigger_index if displacement.valid else None)

    if zone_side == "NONE":
        zone_side = str(sweep.side or "NONE")

    equilibrium_allowed = True
    if h4_zone == "EQUILIBRIUM":
        if not displacement.valid or float(displacement.vol_mult) < 2.0:
            equilibrium_allowed = False

    hint_conflict = (
        hint_side in {"BUY", "SELL"}
        and str(sweep.side or "NONE").upper() in {"BUY", "SELL"}
        and hint_side != str(sweep.side or "NONE").upper()
    )
    sweep_side_conflict = side in {"BUY", "SELL"} and side != str(sweep.side or "NONE")
    if sweep_side_conflict:
        side = "NONE"

    poi_info = resolve_poi(h1_c, m15_c, direction=side if side in {"BUY", "SELL"} else "BUY", atr14_m15=atr14)
    poi_zone = poi_info.get("selected")

    score_ctx = score_components(
        killzone=killzone,
        h4_zone=h4_zone,
        side=side,
        displacement_valid=bool(displacement.valid),
        displacement_vol_mult=float(displacement.vol_mult),
        sweep_points=float(sweep.component_points) if sweep.valid else 0.0,
        delta_flip=delta_flip,
        mtf_confluence_points=float(poi_info.get("confluence_points", 0.0) or 0.0),
        direction_hint=hint_side,
        h4_trend_label=h4_trend_label,
        h1_trend_label=h1_trend_label,
    )
    setup_family = str(score_ctx.get("setup_family", "NEUTRAL") or "NEUTRAL")
    trend_alignment_strength = _trend_alignment_strength(h4_trend_label, h1_trend_label, side)
    direction_hint_match = hint_side in {"BUY", "SELL"} and hint_side == str(side or "NONE").upper()
    confidence_score = int(score_ctx["confidence"])
    probability_pct = float(confidence_score)

    status = "OBSERVATION"
    risk_mode = "FULL"
    set_ready_floor = max(0, min(100, int(set_ready_threshold)))
    a_plus_floor = max(set_ready_floor, min(100, int(a_plus_threshold)))
    set_ready_floor, a_plus_floor = _effective_ready_floors(
        set_ready_floor=set_ready_floor,
        a_plus_floor=a_plus_floor,
        side=side,
        direction_hint=hint_side,
        h4_zone=h4_zone,
        h4_trend_label=h4_trend_label,
        h1_trend_label=h1_trend_label,
    )
    if side in {"BUY", "SELL"} and sweep.valid and displacement.valid and equilibrium_allowed:
        if confidence_score >= a_plus_floor:
            status = "SET-READY"
            risk_mode = "FULL"
        elif confidence_score >= set_ready_floor:
            status = "SET-READY"
            risk_mode = "50%"
        else:
            status = "OBSERVATION"
    elif not equilibrium_allowed:
        status = "OBSERVATION"
    else:
        status = "OBSERVATION"

    trend_conflict = _has_h4_h1_trend_conflict(h4_trend_label, h1_trend_label, side)
    size_factor = 1.0
    # Only downgrade an already executable setup; never promote a failed
    # observation such as NO_TRIGGER into a tradable conditional state.
    if trend_conflict and status == "SET-READY":
        status = "CONDITIONAL"
        size_factor = 0.5

    entry = None
    if side in {"BUY", "SELL"}:
        if poi_zone is not None:
            entry = float(poi_zone.midpoint())
        else:
            entry = float(m15_c[trigger_idx].close)
    sweep_eps = float(sweep.epsilon)
    tick_buffer = max(1e-9, sweep_eps * 0.05)
    sl = None
    if side == "BUY" and sweep.sweep_low is not None:
        sl = float(sweep.sweep_low) - sweep_eps - tick_buffer
    elif side == "SELL" and sweep.sweep_high is not None:
        sl = float(sweep.sweep_high) + sweep_eps + tick_buffer

    tp1 = None
    tp2 = float(h4_midpoint)
    tp3 = None
    if side == "BUY":
        tp1 = float(core_high)
        tp3 = float(h4_range_high)
        if entry is not None and tp1 <= entry:
            tp1 = tp2 if tp2 > entry else None
        if entry is not None and tp2 <= entry:
            tp2 = None
        if entry is not None and tp3 <= entry:
            tp3 = None
    elif side == "SELL":
        tp1 = float(core_low)
        tp3 = float(h4_range_low)
        if entry is not None and tp1 >= entry:
            tp1 = tp2 if tp2 < entry else None
        if entry is not None and tp2 >= entry:
            tp2 = None
        if entry is not None and tp3 >= entry:
            tp3 = None
    else:
        tp2 = None

    rr = None
    if side == "BUY" and entry is not None and sl is not None and tp1 is not None:
        den = float(entry - sl)
        num = float(tp1 - entry)
        if den > 0 and num > 0:
            rr = num / den
    if side == "SELL" and entry is not None and sl is not None and tp1 is not None:
        den = float(sl - entry)
        num = float(entry - tp1)
        if den > 0 and num > 0:
            rr = num / den

    trap_type = f"{side}_TRAP" if side in {"BUY", "SELL"} else "NONE"
    if status in {"OBSERVATION", "NO-TRADE"}:
        trap_type = "NONE"

    levels = Levels(
        asia_core={"low": core_low, "mid": core_mid, "high": core_high},
        asia_high=asia_high,
        asia_low=asia_low,
        liquidity_swept=sweep.liquidity_swept,
        choch_level=float(ref_low if side == "BUY" else ref_high),
        poi_zone=poi_zone if hasattr(poi_zone, "to_dict") else None,
    )
    metrics = Metrics(
        body_ratio=float(displacement.body_ratio),
        body_size=float(displacement.body_size),
        atr14=float(atr14),
        vol_mult=float(displacement.vol_mult),
        delta_flip=str(delta_flip),
        sweep_eps=float(sweep_eps),
        eqh_bonus_applied=bool(sweep.eqh_bonus_applied),
        h4_zone=h4_zone,
        setup_family=str(setup_family),
        trend_alignment_strength=int(trend_alignment_strength),
        direction_hint_match=bool(direction_hint_match),
    )

    reason = "OK"
    if not equilibrium_allowed:
        reason = "EQUILIBRIUM_REQUIRES_2X_VOLUME"
    elif not displacement.valid:
        reason = displacement.reason
    elif hint_conflict:
        reason = "SWEEP_DIRECTION_CONFLICT_WITH_DIRECTION_HINT"
    elif sweep_side_conflict:
        reason = "SWEEP_DIRECTION_CONFLICT_WITH_H4_ZONE"
    elif status == "CONDITIONAL":
        reason = f"MTF_CONFLICT_H4_{str(h4_trend_label).upper()}_H1_{str(h1_trend_label).upper()}"
    elif status == "OBSERVATION":
        reason = "SCORE_BELOW_SET_READY_THRESHOLD"

    return AvandraResult(
        asset=str(asset),
        timestamp_tehran=tehran_iso(trigger_ts, offset_minutes=tehran_offset_minutes),
        bias=h4_bias,
        killzone=killzone,
        trap_info=TrapInfo(
            type=trap_type,
            confidence_score=int(confidence_score),
            probability_pct=float(probability_pct),
        ),
        levels=levels,
        execution=Execution(
            status=status,
            side=side if side in {"BUY", "SELL"} else "NONE",
            entry=entry,
            sl=sl,
            tp=[tp1, tp2, tp3],
            rr=rr,
            risk_mode=risk_mode,
            size_factor=float(size_factor),
        ),
        metrics=metrics,
        flags=Flags(data_error=False, reason=reason),
    )
