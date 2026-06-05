"""Top-level deterministic ITEE analysis orchestrator."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

from .alignment import normalize_and_align
from .engines_mid import MIDResult, compute_mid
from .engines_mse import MSEResult, compute_mse
from .engines_stem import STEMResult, compute_stem
from .engines_veff import VEFFResult, compute_veff
from .engines_vrsd import VRSDResult, compute_vrsd
from .indicators import compute_indicator_frame
from .models import (
    ITEEDataError,
    ITEEFlags,
    ITEEResult,
    IndicatorSnapshot,
    TFResult,
)
from .mtf import build_mtf_bias, label_from_mse_mid, resolve_direction_side_from_tf_results
from .pivots import detect_major_swings, detect_minor_swings, detect_structure_events, infer_trend_context, last_major_bounds


def _trend_phase(tes: float) -> str:
    v = float(tes)
    if v < 30.0:
        return "Strong"
    if v < 50.0:
        return "Weakening"
    if v <= 70.0:
        return "Near Exhaustion"
    return "Exhausted"


def _blend_tf_tes_component(scores: Dict[str, float]) -> float:
    return (
        float(scores.get("MID", 0.0)) * 0.40
        + float(scores.get("VRSD", 0.0)) * 0.20
        + float(scores.get("VEFF", 0.0)) * 0.20
        + float(scores.get("MSE", 0.0)) * 0.10
        + float(scores.get("STEM", 0.0)) * 0.10
    )


def _compute_tes(d1_scores: Dict[str, float], h4_scores: Dict[str, float], h1_scores: Dict[str, float]) -> float:
    tes = (
        _blend_tf_tes_component(d1_scores) * 0.40
        + _blend_tf_tes_component(h4_scores) * 0.40
        + _blend_tf_tes_component(h1_scores) * 0.20
    )
    return max(0.0, min(100.0, float(tes)))


def _detect_choppy_5(candles: Sequence[Any]) -> bool:
    if len(candles) < 5:
        return False
    tail = candles[-5:]
    choppy_count = 0
    for c in tail:
        body = abs(float(c.close) - float(c.open))
        wick = max(0.0, (float(c.high) - float(c.low)) - body)
        ratio = 1.0 if wick <= 0 else body / (wick + 1e-9)
        if ratio < 0.3:
            choppy_count += 1
    return choppy_count >= 4


def _snapshot_from_frame(frame) -> IndicatorSnapshot:
    if frame.empty:
        return IndicatorSnapshot()
    last = frame.iloc[-1]
    return IndicatorSnapshot(
        ema20=float(last.get("ema20")) if last.get("ema20") is not None else None,
        atr14=float(last.get("atr14")) if last.get("atr14") is not None else None,
        sma_close50=float(last.get("sma_close50")) if last.get("sma_close50") is not None else None,
        sma_atr50=float(last.get("sma_atr50")) if last.get("sma_atr50") is not None else None,
        sma_vol20=float(last.get("sma_vol20")) if last.get("sma_vol20") is not None else None,
        std_vol20=float(last.get("std_vol20")) if last.get("std_vol20") is not None else None,
    )


def _tail_window(candles: Sequence[Any], analysis_window: int) -> List[Any]:
    window = max(1, int(analysis_window))
    seq = list(candles)
    if len(seq) <= window:
        return seq
    return seq[-window:]


def _tf_compute(candles: Sequence[Any]) -> Tuple[TFResult, Dict[str, Any]]:
    frame = compute_indicator_frame(candles)
    major = detect_major_swings(candles)
    minor = detect_minor_swings(candles)
    structure_events = detect_structure_events(candles, major, minor)
    trend_ctx = infer_trend_context(major)

    atr14_last = float(frame["atr14"].iloc[-1]) if not frame.empty else 0.0
    sma_close50_last = float(frame["sma_close50"].iloc[-1]) if not frame.empty else 0.0
    close_last = float(frame["close"].iloc[-1]) if not frame.empty else 0.0
    sma_atr50_last = float(frame["sma_atr50"].iloc[-1]) if not frame.empty else 0.0

    if "synthetic" in frame.columns:
        ema_for_mid = frame.loc[~frame["synthetic"].astype(bool), "ema20"]
    else:
        ema_for_mid = frame["ema20"]
    mid: MIDResult = compute_mid(ema_for_mid, atr14_last, trend_context=trend_ctx)
    veff: VEFFResult = compute_veff(frame["z_vol"], major, trend_context=trend_ctx)
    stem: STEMResult = compute_stem(close_last=close_last, sma_close50_last=sma_close50_last, atr14_last=atr14_last)
    vrsd: VRSDResult = compute_vrsd(atr14_last=atr14_last, sma_atr50_last=sma_atr50_last)
    mse: MSEResult = compute_mse(candles, major, minor, precomputed_events=structure_events)

    label = label_from_mse_mid(mse_score=mse.score, slope_norm=mid.slope_norm)

    tf_result = TFResult(
        label=label,
        indicators=_snapshot_from_frame(frame),
        swings_major=major,
        swings_minor=minor,
        structure_events=structure_events,
        engine_scores={
            "MID": float(mid.score),
            "VEFF": float(veff.score),
            "STEM": float(stem.score),
            "VRSD": float(vrsd.score),
            "MSE": float(mse.score),
        },
        engine_diagnostics={
            "MID": {"status": mid.status, "slope": mid.slope, "slope_norm": mid.slope_norm},
            "VEFF": {"status": veff.status, "divergence": veff.divergence, "z1": veff.z1, "z2": veff.z2},
            "STEM": {"status": stem.status, "extension": stem.extension},
            "VRSD": {"status": vrsd.status, "r_vol": vrsd.r_vol},
            "MSE": {"status": mse.status, "trend_context": mse.trend_context, "last_event_type": mse.last_event_type},
        },
    )
    extras = {
        "mid": mid,
        "veff": veff,
        "stem": stem,
        "vrsd": vrsd,
        "mse": mse,
        "major": major,
        "minor": minor,
        "structure_events": structure_events,
    }
    return tf_result, extras


def _default_result_with_error(reason: str) -> ITEEResult:
    empty_tf = TFResult(label="RANGE", indicators=IndicatorSnapshot())
    from .models import MTFBiasResult

    return ITEEResult(
        per_tf={"D1": empty_tf, "H4": empty_tf, "H1": empty_tf},
        mtf_bias=MTFBiasResult(
            D1="RANGE",
            H4="RANGE",
            H1="RANGE",
            combined_bias="Choppy_Wait",
            entry_ready=False,
            entry_reason="DATA_ERROR",
        ),
        trend_exhaustion_score=100.0,
        exhaustion_probability=100.0,
        trend_phase="Exhausted",
        base_engines={"MID": 100.0, "VRSD": 100.0, "VEFF": 100.0, "MSE": 100.0, "STEM": 100.0},
        base_engine_statuses={},
        reversal_zones=[],
        flags=ITEEFlags(data_error=True, no_trade=True, uncertain=False, choppy=False, reason=reason),
    )


def analyze_itee(
    d1: Sequence[Any],
    h4: Sequence[Any],
    h1: Sequence[Any],
    *,
    min_candles: int = 200,
    exclude_last_candle: bool = True,
    analysis_window: int = 200,
) -> ITEEResult:
    """Analyze D1/H4/H1 candles and produce deterministic ITEE result."""
    try:
        aligned = normalize_and_align(
            d1,
            h4,
            h1,
            min_candles=min_candles,
            exclude_last_candle=exclude_last_candle,
            analysis_window=analysis_window,
        )
    except ITEEDataError as exc:
        return _default_result_with_error(str(exc))
    except Exception as exc:
        return _default_result_with_error(f"UNEXPECTED_ALIGNMENT_ERROR: {exc}")

    d1_tail = _tail_window(aligned.d1, analysis_window)
    h4_tail = _tail_window(aligned.h4, analysis_window)
    h1_tail = _tail_window(aligned.h1, analysis_window)

    d1_result, _ = _tf_compute(d1_tail)
    h4_result, h4_extra = _tf_compute(h4_tail)
    h1_result, _ = _tf_compute(h1_tail)

    d1_scores = d1_result.engine_scores
    h4_scores = h4_result.engine_scores
    h1_scores = h1_result.engine_scores
    tes = _compute_tes(d1_scores, h4_scores, h1_scores)
    uncertain = 50.0 <= tes <= 70.0
    choppy = _detect_choppy_5(h4_tail)
    no_trade = bool(choppy or uncertain)
    reason = "OK"
    if choppy:
        reason = "CHOPPY_H4_5_BODY_WICK"
    elif uncertain:
        reason = "UNCERTAIN_REDUCE_RISK"

    mtf_bias = build_mtf_bias(d1_result.label, h4_result.label, h1_result.label)
    fallback_side, fallback_reason = resolve_direction_side_from_tf_results(
        d1_result,
        h4_result,
        h1_result,
    )
    current_side = str(getattr(mtf_bias, "direction_side", "NONE") or "NONE").upper()
    current_bias = str(getattr(mtf_bias, "combined_bias", "UNKNOWN") or "UNKNOWN").upper()
    is_pullback = current_bias in {"BULLISH_PULLBACK", "BEARISH_PULLBACK"}
    if fallback_side in {"BUY", "SELL"} and not is_pullback:
        if current_side not in {"BUY", "SELL"}:
            mtf_bias.direction_side = str(fallback_side)
            mtf_bias.direction_reason = str(fallback_reason)
    low, high = last_major_bounds(h4_extra["major"])
    reversal_zones: List[Dict[str, Any]] = []
    if high is not None:
        reversal_zones.append({"level": float(high), "type": "last_swing_high_invalidation"})
    if low is not None:
        reversal_zones.append({"level": float(low), "type": "last_swing_low_invalidation"})
    for e in reversed(h4_extra["structure_events"]):
        if str(e.event_type).upper() == "BOS" and e.level_price is not None:
            reversal_zones.append({"level": float(e.level_price), "type": "bos_mitigation_zone"})
            break

    base_statuses = {
        k: str((h4_result.engine_diagnostics.get(k) or {}).get("status", "UNKNOWN"))
        for k in ("MID", "VRSD", "VEFF", "MSE", "STEM")
    }

    return ITEEResult(
        per_tf={"D1": d1_result, "H4": h4_result, "H1": h1_result},
        mtf_bias=mtf_bias,
        trend_exhaustion_score=float(tes),
        exhaustion_probability=float(tes),
        trend_phase=_trend_phase(tes),
        base_engines={
            "MID": float(h4_scores.get("MID", 0.0)),
            "VRSD": float(h4_scores.get("VRSD", 0.0)),
            "VEFF": float(h4_scores.get("VEFF", 0.0)),
            "MSE": float(h4_scores.get("MSE", 0.0)),
            "STEM": float(h4_scores.get("STEM", 0.0)),
        },
        base_engine_statuses=base_statuses,
        reversal_zones=reversal_zones,
        flags=ITEEFlags(
            data_error=False,
            no_trade=bool(no_trade),
            uncertain=bool(uncertain),
            choppy=bool(choppy),
            reason=reason,
        ),
    )
