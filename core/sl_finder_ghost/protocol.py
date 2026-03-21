"""9-Gate Ghost v4.0 protocol orchestrator."""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .anchors import catalog_anchors, select_primary_anchor
from .bias import coherence_pass, derive_bias
from .eq_levels import detect_eqh_eql, select_s2_level, sl_hits_equal_level
from .indicators import latest_atr14
from .models import (
    AnchorCandidate,
    Candle,
    GateEvent,
    GhostSLResult,
    GhostStatusCode,
    GhostTFResult,
)
from .pivots import detect_pivots_n1, nearest_swing_high_above, nearest_swing_low_below
from .telemetry import make_verification_hash


_TF_RULES = {
    "H4": {"slice": 9, "min": 9, "step": 14400},
    "H1": {"slice": 12, "min": 12, "step": 3600},
    "M15": {"slice": 16, "min": 16, "step": 900},
}


def _is_weekly_market_closure_gap(prev_ts: int, cur_ts: int, step: int) -> bool:
    prev_dt = datetime.fromtimestamp(int(prev_ts), tz=timezone.utc)
    cur_dt = datetime.fromtimestamp(int(cur_ts), tz=timezone.utc)
    gap_seconds = int(cur_ts) - int(prev_ts)
    if step <= 0 or gap_seconds <= step:
        return False
    if prev_dt.weekday() != 4 or cur_dt.weekday() != 0:
        return False
    prev_bucket_second = int(prev_dt.hour) * 3600 + int(prev_dt.minute) * 60 + int(prev_dt.second)
    cur_bucket_second = int(cur_dt.hour) * 3600 + int(cur_dt.minute) * 60 + int(cur_dt.second)
    expected_last_friday_bucket = (24 * 3600) - int(step)
    expected_gap_seconds = (48 * 3600) + int(step)
    return prev_bucket_second == expected_last_friday_bucket and cur_bucket_second == 0 and gap_seconds == expected_gap_seconds


def _is_intraday_maintenance_gap(prev_ts: int, cur_ts: int, step: int) -> bool:
    gap_seconds = int(cur_ts) - int(prev_ts)
    if step <= 0 or gap_seconds <= step or gap_seconds % step != 0:
        return False
    missing = int(gap_seconds // step) - 1
    if missing <= 0 or missing > 4 or step > 900:
        return False
    prev_dt = datetime.fromtimestamp(int(prev_ts), tz=timezone.utc)
    for i in range(missing):
        bucket = prev_dt.timestamp() + step * (i + 1)
        bucket_dt = datetime.fromtimestamp(int(bucket), tz=timezone.utc)
        if bucket_dt.hour != 0 or bucket_dt.minute not in (0, 15, 30, 45):
            return False
    return True


def _audit(audit: List[GateEvent], gate: str, passed: bool, reason: str, inputs: Dict[str, Any], outputs: Dict[str, Any]) -> None:
    audit.append(
        GateEvent(
            gate=str(gate),
            passed=bool(passed),
            reason=str(reason),
            inputs=dict(inputs or {}),
            outputs=dict(outputs or {}),
        )
    )


def _is_price_on_tick(price: float, tick_size: float) -> bool:
    if tick_size <= 0:
        return False
    q = float(price) / float(tick_size)
    return abs(q - round(q)) <= 1e-6 * max(1.0, abs(q))


def _fail_all(result: GhostSLResult, status: str, gate_name: str) -> GhostSLResult:
    for tf in ("H4", "H1", "M15"):
        tf_res = getattr(result, tf)
        tf_res.status = str(status)
        tf_res.gate_failed = str(gate_name)
        tf_res.anchor_type = "NONE"
        tf_res.sl_price = None
    result.verification_hash = "NONE"
    result.risk_dist_pct = 0.0
    result.risk_status = "OK"
    return result


def _slice_and_gap_check(candles: Sequence[Candle], tf: str) -> Tuple[List[Candle], Optional[str]]:
    cfg = _TF_RULES[str(tf)]
    need = int(cfg["slice"])
    step = int(cfg["step"])
    if len(candles) < need:
        return [], GhostStatusCode.ERR_INCOMPLETE_DATA
    slc = list(candles[-need:])
    if len(slc) < need:
        return [], GhostStatusCode.ERR_INCOMPLETE_DATA
    for i in range(1, len(slc)):
        dt = int(slc[i].timestamp) - int(slc[i - 1].timestamp)
        if dt <= 0:
            return [], GhostStatusCode.ERR_INCOMPLETE_DATA
        if dt > step and not (
            _is_weekly_market_closure_gap(int(slc[i - 1].timestamp), int(slc[i].timestamp), step)
            or _is_intraday_maintenance_gap(int(slc[i - 1].timestamp), int(slc[i].timestamp), step)
        ):
            return [], GhostStatusCode.ERR_INCOMPLETE_DATA
    return slc, None


def _round_sl(direction: str, sl: float, tick_size: float) -> float:
    q = float(sl) / float(tick_size)
    if str(direction) == "BUY":
        return math.floor(q) * float(tick_size)
    return math.ceil(q) * float(tick_size)


def _calc_tf_sl(
    *,
    tf: str,
    candles: Sequence[Candle],
    full_candles: Sequence[Candle],
    entry: float,
    tick_size: float,
    bias: str,
    selected: AnchorCandidate,
    audit: List[GateEvent],
) -> Tuple[Optional[float], Optional[str], Dict[str, Any]]:
    direction = "BUY" if str(bias) == "Bullish" else "SELL"
    highs, lows = detect_pivots_n1(candles)
    atr = latest_atr14(full_candles)
    if atr is None or atr <= 0:
        atr = latest_atr14(candles)
    if atr is None or atr <= 0:
        _audit(
            audit,
            "G7",
            False,
            GhostStatusCode.ERR_INCOMPLETE_DATA,
            {"tf": tf, "atr": atr},
            {},
        )
        return None, GhostStatusCode.ERR_INCOMPLETE_DATA, {}

    buffer = 0.5 * float(atr)
    meta: Dict[str, Any] = {"atr14": float(atr), "buffer": float(buffer), "direction": direction}

    if direction == "BUY":
        nearest = nearest_swing_low_below(float(entry), lows)
        nearest_price = float(nearest.price) if nearest is not None else float(selected.zone_bottom)
        base = min(float(selected.zone_bottom), float(nearest_price))
        sl = float(base) - float(buffer)
        if sl >= float(selected.zone_bottom):
            _audit(audit, "G6", False, GhostStatusCode.ERR_LOGIC_VIOLATION, {"tf": tf}, {"sl": sl, "anchor_low": float(selected.zone_bottom)})
            return None, GhostStatusCode.ERR_LOGIC_VIOLATION, meta
        _audit(audit, "G6", True, GhostStatusCode.PASS, {"tf": tf, "direction": direction}, {"sl": sl})

        eq = detect_eqh_eql(highs, lows)
        if sl_hits_equal_level(sl, direction=direction, eq_levels=eq, tick_size=tick_size):
            s2 = select_s2_level(direction=direction, reference_level=base, highs=highs, lows=lows)
            if s2 is not None:
                sl = float(s2) - float(buffer)
                meta["s2_relocation"] = float(s2)
                meta["s2_relocated"] = True
            else:
                meta["s2_relocated"] = False

    else:
        nearest = nearest_swing_high_above(float(entry), highs)
        nearest_price = float(nearest.price) if nearest is not None else float(selected.zone_top)
        base = max(float(selected.zone_top), float(nearest_price))
        sl = float(base) + float(buffer)
        if sl <= float(selected.zone_top):
            _audit(audit, "G6", False, GhostStatusCode.ERR_LOGIC_VIOLATION, {"tf": tf}, {"sl": sl, "anchor_high": float(selected.zone_top)})
            return None, GhostStatusCode.ERR_LOGIC_VIOLATION, meta
        _audit(audit, "G6", True, GhostStatusCode.PASS, {"tf": tf, "direction": direction}, {"sl": sl})

        eq = detect_eqh_eql(highs, lows)
        if sl_hits_equal_level(sl, direction=direction, eq_levels=eq, tick_size=tick_size):
            s2 = select_s2_level(direction=direction, reference_level=base, highs=highs, lows=lows)
            if s2 is not None:
                sl = float(s2) + float(buffer)
                meta["s2_relocation"] = float(s2)
                meta["s2_relocated"] = True
            else:
                meta["s2_relocated"] = False

    if not math.isfinite(float(sl)):
        _audit(audit, "G8", False, GhostStatusCode.ERR_MATH_NAN, {"tf": tf}, {"sl": sl})
        return None, GhostStatusCode.ERR_MATH_NAN, meta

    rounded = _round_sl(direction, float(sl), float(tick_size))
    if not math.isfinite(float(rounded)):
        _audit(audit, "G8", False, GhostStatusCode.ERR_MATH_NAN, {"tf": tf}, {"sl": rounded})
        return None, GhostStatusCode.ERR_MATH_NAN, meta

    _audit(
        audit,
        "G7",
        True,
        GhostStatusCode.PASS,
        {
            "tf": tf,
            "anchor": selected.to_dict(),
            "entry": float(entry),
            "atr14": float(atr),
        },
        {"sl_raw": float(sl)},
    )
    _audit(
        audit,
        "G8",
        True,
        GhostStatusCode.PASS,
        {"tf": tf, "tick_size": float(tick_size), "direction": direction},
        {"sl_localized": float(rounded)},
    )
    return float(rounded), None, meta


def run_ghost_protocol(
    *,
    h4: Sequence[Candle],
    h1: Sequence[Candle],
    m15: Sequence[Candle],
    entry: float,
    tick_size: float,
) -> GhostSLResult:
    result = GhostSLResult.empty()
    result.signal_id = str(uuid.uuid4())
    result.timestamp = datetime.now(timezone.utc).isoformat()

    audit: List[GateEvent] = []
    result.audit_log = audit

    # Gate 0: ScaleLock
    if tick_size is None or float(tick_size) <= 0:
        _audit(audit, "G0", False, GhostStatusCode.ERR_SCALELOCK, {"tick_size": tick_size}, {})
        return _fail_all(result, GhostStatusCode.ERR_SCALELOCK, "G0")

    for tf_name, candles in (("H4", h4), ("H1", h1), ("M15", m15)):
        for c in candles:
            hi = float(c.high)
            lo = float(c.low)
            op = float(c.open)
            cl = float(c.close)
            if hi < max(op, cl) or lo > min(op, cl):
                _audit(audit, "G0", False, GhostStatusCode.ERR_SCALELOCK, {"tf": tf_name}, {"candle": c.to_dict()})
                return _fail_all(result, GhostStatusCode.ERR_SCALELOCK, "G0")
            for p in (op, hi, lo, cl):
                if not _is_price_on_tick(float(p), float(tick_size)):
                    _audit(audit, "G0", False, GhostStatusCode.ERR_SCALELOCK, {"tf": tf_name, "tick_size": tick_size}, {"price": p})
                    return _fail_all(result, GhostStatusCode.ERR_SCALELOCK, "G0")
    _audit(audit, "G0", True, GhostStatusCode.PASS, {"tick_size": float(tick_size)}, {})

    # Gate 1: Sandbox + gap check
    slices: Dict[str, List[Candle]] = {}
    for tf_name, candles in (("H4", h4), ("H1", h1), ("M15", m15)):
        slc, err = _slice_and_gap_check(candles, tf_name)
        if err is not None:
            _audit(audit, "G1", False, err, {"tf": tf_name, "len": len(candles)}, {})
            return _fail_all(result, err, "G1")
        slices[tf_name] = slc
    _audit(audit, "G1", True, GhostStatusCode.PASS, {"lens": {k: len(v) for k, v in slices.items()}}, {})

    # Gate 2: Catalog
    contexts: Dict[str, Dict[str, Any]] = {}
    for tf_name in ("H4", "H1", "M15"):
        cands = slices[tf_name]
        cat = catalog_anchors(cands)
        anchors = cat.get("anchors", [])
        if not anchors:
            _audit(audit, "G2", False, GhostStatusCode.FAILED_NO_ANCHOR, {"tf": tf_name}, {})
            return _fail_all(result, GhostStatusCode.FAILED_NO_ANCHOR, "G2")
        contexts[tf_name] = {
            "candles": cands,
            "full_candles": list({"H4": h4, "H1": h1, "M15": m15}[tf_name]),
            "anchors": anchors,
            "atr_series": cat.get("atr14", []),
            "vol_sma20": cat.get("vol_sma20", []),
        }
    _audit(audit, "G2", True, GhostStatusCode.PASS, {}, {"anchor_counts": {k: len(v["anchors"]) for k, v in contexts.items()}})

    # Gate 3: Bias
    for tf_name in ("H4", "H1", "M15"):
        b = derive_bias(contexts[tf_name]["candles"])
        contexts[tf_name]["bias"] = b
        if str(b.bias) == "Neutral":
            _audit(audit, "G3", False, GhostStatusCode.FAILED_NEUTRAL, {"tf": tf_name}, {"reason": b.reason})
            return _fail_all(result, GhostStatusCode.FAILED_NEUTRAL, "G3")
    _audit(
        audit,
        "G3",
        True,
        GhostStatusCode.PASS,
        {},
        {"biases": {k: contexts[k]["bias"].bias for k in ("H4", "H1", "M15")}},
    )

    # Gate 4: Coherence
    ok, coh_reason = coherence_pass(
        contexts["H4"]["bias"].bias,
        contexts["H1"]["bias"].bias,
        contexts["M15"]["bias"].bias,
    )
    if not ok:
        _audit(audit, "G4", False, GhostStatusCode.FAILED_COHERENCE, {"reason": coh_reason}, {})
        return _fail_all(result, GhostStatusCode.FAILED_COHERENCE, "G4")
    _audit(audit, "G4", True, GhostStatusCode.PASS, {"reason": coh_reason}, {})

    # Gate 5: Selection
    for tf_name in ("H4", "H1", "M15"):
        bias = contexts[tf_name]["bias"].bias
        selected = select_primary_anchor(contexts[tf_name]["anchors"], bias=bias, entry=float(entry))
        if selected is None:
            _audit(audit, "G5", False, GhostStatusCode.FAILED_NULL_SELECTION, {"tf": tf_name, "bias": bias}, {})
            return _fail_all(result, GhostStatusCode.FAILED_NULL_SELECTION, "G5")
        contexts[tf_name]["selected"] = selected
    _audit(audit, "G5", True, GhostStatusCode.PASS, {}, {"selected": {k: contexts[k]["selected"].to_dict() for k in ("H4", "H1", "M15")}})

    # Gate 6..8: Side law + calibration + localize
    for tf_name in ("H4", "H1", "M15"):
        c = contexts[tf_name]
        bias = c["bias"].bias
        selected: AnchorCandidate = c["selected"]
        sl, err, _meta = _calc_tf_sl(
            tf=tf_name,
            candles=c["candles"],
            full_candles=c["full_candles"],
            entry=float(entry),
            tick_size=float(tick_size),
            bias=bias,
            selected=selected,
            audit=audit,
        )
        tf_res: GhostTFResult = getattr(result, tf_name)
        if err is not None:
            tf_res.status = str(err)
            tf_res.gate_failed = "G6" if err == GhostStatusCode.ERR_LOGIC_VIOLATION else ("G8" if err == GhostStatusCode.ERR_MATH_NAN else "G7")
            tf_res.anchor_type = f"{selected.anchor_type}_{selected.grade}"
            tf_res.sl_price = None
            return _fail_all(result, err, tf_res.gate_failed or "G7")

        tf_res.sl_price = float(sl)
        tf_res.status = GhostStatusCode.PASS
        tf_res.gate_failed = None
        tf_res.anchor_type = f"{selected.anchor_type}_{selected.grade}"

    # Post risk and hash from M15 (execution TF)
    chosen_tf = "M15"
    chosen_bias = contexts[chosen_tf]["bias"].bias
    chosen_anchor = result.M15.anchor_type
    chosen_sl = result.M15.sl_price

    if chosen_sl is None or not math.isfinite(float(chosen_sl)):
        _audit(audit, "POST", False, GhostStatusCode.ERR_MATH_NAN, {}, {"sl": chosen_sl})
        return _fail_all(result, GhostStatusCode.ERR_MATH_NAN, "POST")

    risk_pct = abs(float(entry) - float(chosen_sl)) / max(1e-12, abs(float(entry))) * 100.0
    result.risk_dist_pct = float(risk_pct)
    result.risk_status = "WARNING_HIGH_EXPOSURE" if float(risk_pct) > 2.0 else "OK"
    result.verification_hash = make_verification_hash(chosen_tf, chosen_bias, chosen_anchor, float(chosen_sl))
    _audit(
        audit,
        "POST",
        True,
        GhostStatusCode.PASS,
        {"entry": float(entry), "sl": float(chosen_sl)},
        {
            "risk_dist_pct": float(result.risk_dist_pct),
            "risk_status": str(result.risk_status),
            "verification_hash": str(result.verification_hash),
        },
    )

    return result
