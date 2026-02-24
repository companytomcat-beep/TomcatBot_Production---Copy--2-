"""Scoring V2 utilities: quality + confidence + rank diagnostics (no gating side-effects)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple
import math
import logging

import pandas as pd

from core.order_validation import resolve_max_spread_points, spread_price_to_points


QUALITY_FACTOR_BASE_SWEEP = "base_sweep"
QUALITY_FACTOR_VOLUME_CONFIRMATION = "volume_confirmation"
QUALITY_FACTOR_DISPLACEMENT_VELOCITY = "displacement_velocity"
QUALITY_FACTOR_FVG_OVERLAP = "fvg_overlap"
QUALITY_FACTOR_DIVERGENCE = "divergence"
QUALITY_FACTOR_INDUCEMENT_SWEEP = "inducement_swept"

DEFAULT_QUALITY_WEIGHTS: Dict[str, float] = {
    QUALITY_FACTOR_BASE_SWEEP: 0.20,
    QUALITY_FACTOR_VOLUME_CONFIRMATION: 0.20,
    QUALITY_FACTOR_DISPLACEMENT_VELOCITY: 0.20,
    QUALITY_FACTOR_FVG_OVERLAP: 0.15,
    QUALITY_FACTOR_DIVERGENCE: 0.10,
    QUALITY_FACTOR_INDUCEMENT_SWEEP: 0.15,
}

V2_DROP_MIN_QUALITY = "V2_DROP_MIN_QUALITY"
V2_DROP_MIN_CONFIDENCE = "V2_DROP_MIN_CONFIDENCE"
V2_DROP_MIN_RANK = "V2_DROP_MIN_RANK"
V2_DROP_LOW_RANK = "V2_DROP_LOW_RANK"
V2_DROP_INSUFFICIENT_MARGIN = "V2_DROP_INSUFFICIENT_MARGIN"
V2_DROP_STICKY_WINNER_ACTIVE = "V2_DROP_STICKY_WINNER_ACTIVE"
V2_DROP_WINDOW_LIMIT = "V2_DROP_WINDOW_LIMIT"
V2_DROP_WINDOW_FIXED = "V2_DROP_WINDOW_FIXED"


@dataclass
class ScoreComponent:
    name: str
    raw_value: Any
    normalized_0_1: float
    weight: float
    points_0_100: float
    note: str = ""


@dataclass
class ConfidenceFactor:
    name: str
    value_0_1: float
    note: str = ""


@dataclass
class ScoringV2Breakdown:
    quality_score_0_100: float
    confidence_0_1: float
    final_rank_score_0_100: float
    components: List[ScoreComponent] = field(default_factory=list)
    confidence_factors: List[ConfidenceFactor] = field(default_factory=list)
    reason_codes: List[str] = field(default_factory=list)
    rank_position: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "quality_score_0_100": float(self.quality_score_0_100),
            "confidence_0_1": float(self.confidence_0_1),
            "final_rank_score_0_100": float(self.final_rank_score_0_100),
            "components": [asdict(c) for c in self.components],
            "confidence_factors": [asdict(c) for c in self.confidence_factors],
            "reason_codes": list(self.reason_codes),
            "rank_position": int(self.rank_position) if self.rank_position is not None else None,
        }


def _clamp(value: float, lo: float, hi: float) -> float:
    return float(max(lo, min(hi, value)))


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        out = float(value)
        if not math.isfinite(out):
            return float(default)
        return float(out)
    except Exception:
        return float(default)


def _normalize_bool(value: Any) -> float:
    return 1.0 if bool(value) else 0.0


def _normalize_base_sweep(raw_score: Any) -> float:
    raw = _safe_float(raw_score, default=0.0)
    return _clamp(raw / 40.0, 0.0, 1.0)


def _normalize_displacement_ratio(ratio: Any) -> float:
    raw = _safe_float(ratio, default=0.0)
    return _clamp(raw / 1.5, 0.0, 1.0)


def _normalize_divergence_score(score: Any) -> float:
    raw = _safe_float(score, default=0.0)
    return _clamp(raw / 0.75, 0.0, 1.0)


def _extract_quality_weights(cfg: Optional[Dict[str, Any]]) -> Tuple[Dict[str, float], bool]:
    strategy_cfg = (cfg or {}).get("strategy", {}) if isinstance(cfg, dict) else {}
    raw_weights = strategy_cfg.get("scoring_v2_quality_weights", {})
    weights: Dict[str, float] = dict(DEFAULT_QUALITY_WEIGHTS)

    if isinstance(raw_weights, dict):
        for key, val in raw_weights.items():
            k = str(key or "").strip()
            if not k:
                continue
            f = _safe_float(val, default=0.0)
            if f < 0:
                f = 0.0
            weights[k] = float(f)

    total = float(sum(weights.values()))
    renormalized = False
    if total <= 0:
        n = float(len(DEFAULT_QUALITY_WEIGHTS))
        weights = {k: (1.0 / n) for k in DEFAULT_QUALITY_WEIGHTS.keys()}
        renormalized = True
    else:
        if abs(total - 1.0) > 1e-9:
            renormalized = True
        weights = {k: float(v) / total for k, v in weights.items()}
    return weights, renormalized


def _compute_data_completeness(df_entry: Optional[pd.DataFrame], idx: Optional[int]) -> Tuple[float, str]:
    if df_entry is None or not isinstance(df_entry, pd.DataFrame) or df_entry.empty:
        return 0.0, "empty_dataframe"
    if idx is None:
        idx = len(df_entry) - 1
    idx_i = max(0, min(int(idx), len(df_entry) - 1))
    start = max(0, idx_i - 99)
    window = df_entry.iloc[start : idx_i + 1]
    if window.empty:
        return 0.0, "empty_window"

    required_cols = ["open", "high", "low", "close"]
    vol_cols = ["volume", "tick_volume"]
    present = 0
    notna_scores: List[float] = []
    for col in required_cols:
        if col in window.columns:
            present += 1
            try:
                notna_scores.append(float(window[col].notna().mean()))
            except Exception:
                notna_scores.append(0.0)
    vol_present = any(c in window.columns for c in vol_cols)
    if vol_present:
        present += 1
        vc = "volume" if "volume" in window.columns else "tick_volume"
        try:
            notna_scores.append(float(window[vc].notna().mean()))
        except Exception:
            notna_scores.append(0.0)

    presence_score = float(present) / 5.0
    non_na_score = float(sum(notna_scores) / len(notna_scores)) if notna_scores else 0.0
    score = _clamp((0.5 * presence_score) + (0.5 * non_na_score), 0.0, 1.0)
    if score >= 0.95:
        return score, "complete"
    if score >= 0.80:
        return score, "minor_gaps"
    return score, "incomplete"


def _row_float(df_entry: Optional[pd.DataFrame], idx: Optional[int], col: str) -> Optional[float]:
    if df_entry is None or not isinstance(df_entry, pd.DataFrame) or df_entry.empty:
        return None
    if idx is None:
        idx = len(df_entry) - 1
    idx_i = max(0, min(int(idx), len(df_entry) - 1))
    if col not in df_entry.columns:
        return None
    try:
        val = float(df_entry[col].iat[idx_i])
        if math.isfinite(val):
            return float(val)
    except Exception:
        return None
    return None


def _compute_spread_stability(
    *,
    symbol: str,
    df_entry: Optional[pd.DataFrame],
    idx: Optional[int],
    cfg: Optional[Dict[str, Any]],
) -> Tuple[float, str]:
    risk_cfg = (cfg or {}).get("risk", {}) if isinstance(cfg, dict) else {}
    spread_points = _row_float(df_entry, idx, "spread_points")
    if spread_points is None:
        spread_price = _row_float(df_entry, idx, "spread")
        point = _row_float(df_entry, idx, "point")
        tick_size = _row_float(df_entry, idx, "tick_size")
        spread_points = spread_price_to_points(spread_price, point=point, tick_size=tick_size)
    max_points = resolve_max_spread_points(
        symbol=symbol,
        risk_cfg=risk_cfg,
        point=_row_float(df_entry, idx, "point"),
        tick_size=_row_float(df_entry, idx, "tick_size"),
    )

    if spread_points is None:
        return 0.8, "spread_data_missing"
    if max_points is None or max_points <= 0:
        return 1.0, "spread_limit_unknown"

    ratio = float(spread_points) / float(max_points)
    stability = _clamp(1.0 - ratio, 0.0, 1.0)
    if ratio >= 1.0:
        return stability, "spread_over_limit"
    if ratio >= 0.8:
        return stability, "spread_near_limit"
    return stability, "stable"


def _normalize_state(raw: Any) -> str:
    txt = str(raw or "").strip().upper()
    if txt in ("BULLISH", "BEARISH", "NEUTRAL"):
        return txt
    if txt in ("BULL", "UP"):
        return "BULLISH"
    if txt in ("BEAR", "DOWN"):
        return "BEARISH"
    return "NEUTRAL"


def _compute_signal_clarity(feature_inputs: Dict[str, Any]) -> Tuple[float, str]:
    checks = [
        bool(feature_inputs.get("volume_confirmed", False)),
        bool(feature_inputs.get("displacement", False)),
        bool(feature_inputs.get("fvg_overlap", False)),
        bool(feature_inputs.get("divergence", False)),
        bool(feature_inputs.get("inducement_swept", False)),
    ]
    score = _clamp(float(sum(1 for x in checks if x)) / float(len(checks)), 0.0, 1.0)
    if score >= 0.8:
        return score, "clear"
    if score >= 0.5:
        return score, "medium"
    return score, "low"


def _compute_conflict_penalty(direction: str, feature_inputs: Dict[str, Any]) -> Tuple[float, str, List[str]]:
    dir_key = str(direction or "").strip().upper()
    if dir_key.startswith("B"):
        dir_key = "BUY"
    elif dir_key.startswith("S"):
        dir_key = "SELL"
    else:
        dir_key = "UNKNOWN"

    conflicts: List[str] = []
    trend_state = _normalize_state(feature_inputs.get("trend_state"))
    confirm_state = _normalize_state(feature_inputs.get("confirm_state"))
    structure_state = _normalize_state(feature_inputs.get("structure_state"))

    if dir_key == "BUY":
        if trend_state == "BEARISH":
            conflicts.append("trend_mismatch")
        if confirm_state == "BEARISH":
            conflicts.append("confirm_mismatch")
        if structure_state == "BEARISH":
            conflicts.append("structure_mismatch")
    elif dir_key == "SELL":
        if trend_state == "BULLISH":
            conflicts.append("trend_mismatch")
        if confirm_state == "BULLISH":
            conflicts.append("confirm_mismatch")
        if structure_state == "BULLISH":
            conflicts.append("structure_mismatch")

    if trend_state in ("BULLISH", "BEARISH") and confirm_state in ("BULLISH", "BEARISH") and trend_state != confirm_state:
        conflicts.append("trend_confirm_conflict")

    unique_count = len(set(conflicts))
    if unique_count == 0:
        return 1.0, "no_conflict", []
    if unique_count == 1:
        return 0.5, "single_conflict", sorted(set(conflicts))
    return 0.0, "multi_conflict", sorted(set(conflicts))


def build_scoring_v2_breakdown(
    *,
    symbol: str,
    direction: str,
    feature_inputs: Optional[Dict[str, Any]] = None,
    df_entry: Optional[pd.DataFrame] = None,
    decision_idx: Optional[int] = None,
    cfg: Optional[Dict[str, Any]] = None,
) -> ScoringV2Breakdown:
    inputs = dict(feature_inputs or {})
    reason_codes: List[str] = ["SCORING_V2_COMPUTED"]

    weights, weights_renormalized = _extract_quality_weights(cfg)
    if weights_renormalized:
        reason_codes.append("WEIGHTS_RENORMALIZED")

    comp_values: Dict[str, Tuple[Any, float, str]] = {
        QUALITY_FACTOR_BASE_SWEEP: (
            inputs.get("base_sweep_score", 40.0),
            _normalize_base_sweep(inputs.get("base_sweep_score", 40.0)),
            "normalized vs base 40",
        ),
        QUALITY_FACTOR_VOLUME_CONFIRMATION: (
            bool(inputs.get("volume_confirmed", False)),
            _normalize_bool(inputs.get("volume_confirmed", False)),
            "volume confirmation flag",
        ),
        QUALITY_FACTOR_DISPLACEMENT_VELOCITY: (
            _safe_float(inputs.get("displacement_ratio", 0.0), default=0.0),
            _normalize_displacement_ratio(inputs.get("displacement_ratio", 0.0)),
            "ratio / 1.5 threshold",
        ),
        QUALITY_FACTOR_FVG_OVERLAP: (
            bool(inputs.get("fvg_overlap", False)),
            _normalize_bool(inputs.get("fvg_overlap", False)),
            "directional FVG overlap flag",
        ),
        QUALITY_FACTOR_DIVERGENCE: (
            _safe_float(inputs.get("divergence_score", 0.0), default=0.0),
            _normalize_divergence_score(inputs.get("divergence_score", 0.0)),
            "divergence score / 0.75 threshold",
        ),
        QUALITY_FACTOR_INDUCEMENT_SWEEP: (
            bool(inputs.get("inducement_swept", False)),
            _normalize_bool(inputs.get("inducement_swept", False)),
            "inducement sweep confirmation",
        ),
    }

    components: List[ScoreComponent] = []
    quality_sum = 0.0
    for name, (raw_val, norm_val, note) in comp_values.items():
        w = float(weights.get(name, 0.0))
        norm = _clamp(float(norm_val), 0.0, 1.0)
        pts = float(100.0 * w * norm)
        quality_sum += pts
        components.append(
            ScoreComponent(
                name=name,
                raw_value=raw_val,
                normalized_0_1=norm,
                weight=w,
                points_0_100=pts,
                note=note,
            )
        )

    quality = _clamp(float(quality_sum), 0.0, 100.0)

    data_completeness, data_note = _compute_data_completeness(df_entry, decision_idx)
    spread_stability, spread_note = _compute_spread_stability(
        symbol=symbol,
        df_entry=df_entry,
        idx=decision_idx,
        cfg=cfg,
    )
    signal_clarity, clarity_note = _compute_signal_clarity(inputs)
    conflict_penalty, conflict_note, conflict_list = _compute_conflict_penalty(direction, inputs)

    confidence_factors = [
        ConfidenceFactor(name="data_completeness", value_0_1=data_completeness, note=data_note),
        ConfidenceFactor(name="spread_stability", value_0_1=spread_stability, note=spread_note),
        ConfidenceFactor(name="signal_clarity", value_0_1=signal_clarity, note=clarity_note),
        ConfidenceFactor(name="conflict_penalty", value_0_1=conflict_penalty, note=conflict_note),
    ]

    confidence = _clamp(
        float(sum(f.value_0_1 for f in confidence_factors) / max(1, len(confidence_factors))),
        0.0,
        1.0,
    )
    final_rank = _clamp(float(quality * confidence), 0.0, 100.0)

    if data_completeness < 0.8:
        reason_codes.append("DATA_INCOMPLETE")
    if spread_note == "spread_data_missing":
        reason_codes.append("SPREAD_DATA_MISSING")
    elif spread_note == "spread_near_limit":
        reason_codes.append("SPREAD_NEAR_LIMIT")
    elif spread_note == "spread_over_limit":
        reason_codes.append("SPREAD_OVER_LIMIT")
    if signal_clarity < 0.5:
        reason_codes.append("LOW_SIGNAL_CLARITY")
    if conflict_list:
        reason_codes.append("SIGNAL_CONFLICT")
        reason_codes.extend([f"CONFLICT_{code.upper()}" for code in conflict_list])

    return ScoringV2Breakdown(
        quality_score_0_100=quality,
        confidence_0_1=confidence,
        final_rank_score_0_100=final_rank,
        components=components,
        confidence_factors=confidence_factors,
        reason_codes=reason_codes,
    )


def assign_rank_positions(signals: List[Any]) -> None:
    """Assign rank positions by descending scoring_v2.final_rank_score_0_100."""
    ranked: List[Tuple[int, float]] = []
    for idx, sig in enumerate(signals or []):
        breakdown = getattr(sig, "scoring_v2", None)
        score = None
        if isinstance(breakdown, ScoringV2Breakdown):
            score = breakdown.final_rank_score_0_100
        elif isinstance(breakdown, dict):
            score = _safe_float(breakdown.get("final_rank_score_0_100"), default=0.0)
        if score is None:
            continue
        ranked.append((idx, float(score)))

    ranked.sort(key=lambda x: x[1], reverse=True)
    for rank_pos, (sig_idx, _score) in enumerate(ranked, start=1):
        sig = signals[sig_idx]
        breakdown = getattr(sig, "scoring_v2", None)
        if isinstance(breakdown, ScoringV2Breakdown):
            breakdown.rank_position = int(rank_pos)
        elif isinstance(breakdown, dict):
            breakdown["rank_position"] = int(rank_pos)
        try:
            setattr(sig, "rank_position", int(rank_pos))
        except Exception:
            continue


def _extract_selection_cfg(cfg: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    strategy_cfg = (cfg or {}).get("strategy", {}) if isinstance(cfg, dict) else {}
    try:
        top_n = int(strategy_cfg.get("scoring_v2_top_n_per_cycle", 1))
    except Exception:
        top_n = 1
    top_n = max(1, top_n)
    tiebreaker = str(strategy_cfg.get("scoring_v2_tiebreaker", "QUALITY")).strip().upper()
    if tiebreaker not in ("QUALITY", "CONFIDENCE"):
        tiebreaker = "QUALITY"
    scope = str(strategy_cfg.get("scoring_v2_selection_scope", "PER_SYMBOL")).strip().upper()
    if scope not in ("PER_SYMBOL", "GLOBAL"):
        scope = "PER_SYMBOL"
    window_mode = str(strategy_cfg.get("scoring_v2_window_mode", "NONE")).strip().upper()
    if window_mode not in ("NONE", "FIXED"):
        window_mode = "NONE"
    try:
        window_bars = int(strategy_cfg.get("scoring_v2_window_bars", 1))
    except Exception:
        window_bars = 1
    window_bars = max(1, window_bars)
    try:
        sticky_winner_bars = int(strategy_cfg.get("scoring_v2_sticky_winner_bars", 2))
    except Exception:
        sticky_winner_bars = 2
    sticky_winner_bars = max(1, sticky_winner_bars)
    try:
        max_sel_per_window = int(strategy_cfg.get("scoring_v2_max_selected_per_symbol_per_window", 1))
    except Exception:
        max_sel_per_window = 1
    max_sel_per_window = max(1, max_sel_per_window)
    return {
        "enabled": bool(strategy_cfg.get("scoring_v2_selection_enabled", False)),
        "top_n": top_n,
        "min_quality": _safe_float(strategy_cfg.get("scoring_v2_min_quality", 0.0), default=0.0),
        "min_confidence": _safe_float(strategy_cfg.get("scoring_v2_min_confidence", 0.0), default=0.0),
        "min_rank": _safe_float(strategy_cfg.get("scoring_v2_min_rank_score", 0.0), default=0.0),
        "min_rank_margin": _safe_float(strategy_cfg.get("scoring_v2_min_rank_margin", 0.0), default=0.0),
        "tiebreaker": tiebreaker,
        "scope": scope,
        "window_mode": window_mode,
        "window_bars": window_bars,
        "sticky_winner_enabled": bool(strategy_cfg.get("scoring_v2_sticky_winner_enabled", False)),
        "sticky_winner_bars": sticky_winner_bars,
        "max_selected_per_symbol_per_window": max_sel_per_window,
    }


def _get_breakdown(sig: Any) -> Optional[ScoringV2Breakdown]:
    b = getattr(sig, "scoring_v2", None)
    if isinstance(b, ScoringV2Breakdown):
        return b
    if isinstance(b, dict):
        try:
            rebuilt = ScoringV2Breakdown(
                quality_score_0_100=_safe_float(b.get("quality_score_0_100"), 0.0),
                confidence_0_1=_safe_float(b.get("confidence_0_1"), 0.0),
                final_rank_score_0_100=_safe_float(b.get("final_rank_score_0_100"), 0.0),
                components=[],
                confidence_factors=[],
                reason_codes=[str(x) for x in (b.get("reason_codes") or []) if str(x).strip()],
                rank_position=(int(b["rank_position"]) if b.get("rank_position") is not None else None),
            )
            setattr(sig, "scoring_v2", rebuilt)
            return rebuilt
        except Exception:
            return None
    return None


def _sort_key(sig: Any, tiebreaker: str) -> Tuple[float, float]:
    b = _get_breakdown(sig)
    if b is None:
        return (0.0, 0.0)
    primary = float(b.final_rank_score_0_100)
    secondary = float(b.quality_score_0_100 if tiebreaker == "QUALITY" else b.confidence_0_1)
    return (primary, secondary)


def _timeframe_minutes(tf: str) -> int:
    key = str(tf or "").strip().upper()
    mapping = {
        "M1": 1,
        "M5": 5,
        "M15": 15,
        "M30": 30,
        "H1": 60,
        "H4": 240,
        "D1": 1440,
    }
    return int(mapping.get(key, 15))


def _resolve_window_key(
    *,
    cfg: Optional[Dict[str, Any]],
    mode: str,
    window_bars: int,
    current_bar_index: Optional[int],
    current_time: Optional[Any],
) -> Optional[str]:
    if mode != "FIXED":
        return None
    if current_bar_index is not None:
        try:
            bi = int(current_bar_index)
            return f"BAR:{bi // max(1, int(window_bars))}"
        except Exception:
            pass
    if current_time is not None:
        try:
            ts = pd.to_datetime(current_time, utc=True, errors="coerce")
            if pd.notna(ts):
                strategy_cfg = (cfg or {}).get("strategy", {}) if isinstance(cfg, dict) else {}
                tf = str(strategy_cfg.get("entry_tf", "M15"))
                bucket_min = _timeframe_minutes(tf) * max(1, int(window_bars))
                epoch_min = int(ts.timestamp() // 60)
                return f"TIME:{epoch_min // max(1, bucket_min)}"
        except Exception:
            pass
    return "WINDOW:0"


def _signal_identity(sig: Any) -> str:
    symbol = str(getattr(sig, "symbol", "") or "").upper()
    direction = str(getattr(sig, "direction", "") or "").upper()
    setup_type = str(getattr(sig, "setup_type", "GENERIC") or "GENERIC").upper()
    try:
        setup_level = float(getattr(sig, "setup_level", getattr(sig, "entry_price", 0.0)) or 0.0)
    except Exception:
        setup_level = 0.0
    return f"{symbol}|{direction}|{setup_type}|{setup_level:.6f}"


def _human_reason(code: str, *, selected: bool) -> str:
    if selected:
        if code == V2_DROP_STICKY_WINNER_ACTIVE:
            return "Selected: sticky winner"
        if code == V2_DROP_WINDOW_FIXED:
            return "Selected: window fixed winner"
        return "Top1 selected"
    if code == V2_DROP_LOW_RANK:
        return "Dropped: low rank"
    if code == V2_DROP_MIN_QUALITY:
        return "Dropped: min quality not met"
    if code == V2_DROP_MIN_CONFIDENCE:
        return "Dropped: min confidence not met"
    if code == V2_DROP_MIN_RANK:
        return "Dropped: min rank score not met"
    if code == V2_DROP_INSUFFICIENT_MARGIN:
        return "Dropped: min margin not met"
    if code == V2_DROP_STICKY_WINNER_ACTIVE:
        return "Dropped: sticky winner active"
    if code == V2_DROP_WINDOW_LIMIT:
        return "Dropped: window symbol limit reached"
    if code == V2_DROP_WINDOW_FIXED:
        return "Dropped: window fixed winner"
    return "Dropped"


def select_signals_v2(
    signals: List[Any],
    cfg: Optional[Dict[str, Any]] = None,
    *,
    symbol: Optional[str] = None,
    current_bar_index: Optional[int] = None,
    current_time: Optional[Any] = None,
    state: Optional[Dict[str, Any]] = None,
) -> Tuple[List[Any], List[Dict[str, Any]], Dict[str, Any]]:
    """Optional rank-based selector for already-accepted signals.

    Returns:
      - selected signals
      - dropped records: {"signal": sig, "reason_code": "..."}
      - summary dict for diagnostics
    """
    original = list(signals or [])
    sel_cfg = _extract_selection_cfg(cfg)
    state_obj: Dict[str, Any] = state if isinstance(state, dict) else {}
    if not sel_cfg["enabled"]:
        return original, [], {
            "enabled": False,
            "scope": sel_cfg["scope"],
            "top_n": sel_cfg["top_n"],
            "candidate_count": len(original),
            "post_min_filter_count": len(original),
            "selected_count": len(original),
        }

    min_quality = float(sel_cfg["min_quality"])
    min_conf = float(sel_cfg["min_confidence"])
    min_rank = float(sel_cfg["min_rank"])
    tiebreaker = str(sel_cfg["tiebreaker"])
    scope = str(sel_cfg["scope"])
    top_n = int(sel_cfg["top_n"])
    min_rank_margin = float(sel_cfg["min_rank_margin"])
    window_mode = str(sel_cfg["window_mode"])
    window_bars = int(sel_cfg["window_bars"])
    sticky_enabled = bool(sel_cfg["sticky_winner_enabled"])
    sticky_winner_bars = int(sel_cfg["sticky_winner_bars"])
    max_sel_per_window = int(sel_cfg["max_selected_per_symbol_per_window"])
    window_key = _resolve_window_key(
        cfg=cfg,
        mode=window_mode,
        window_bars=window_bars,
        current_bar_index=current_bar_index,
        current_time=current_time,
    )

    survivors: List[Any] = []
    dropped: List[Dict[str, Any]] = []
    for sig in original:
        b = _get_breakdown(sig)
        if b is None:
            survivors.append(sig)
            continue
        if float(b.quality_score_0_100) < min_quality:
            b.reason_codes.append(V2_DROP_MIN_QUALITY)
            dropped.append({"signal": sig, "reason_code": V2_DROP_MIN_QUALITY})
            continue
        if float(b.confidence_0_1) < min_conf:
            b.reason_codes.append(V2_DROP_MIN_CONFIDENCE)
            dropped.append({"signal": sig, "reason_code": V2_DROP_MIN_CONFIDENCE})
            continue
        if float(b.final_rank_score_0_100) < min_rank:
            b.reason_codes.append(V2_DROP_MIN_RANK)
            dropped.append({"signal": sig, "reason_code": V2_DROP_MIN_RANK})
            continue
        survivors.append(sig)

    # Rank among post-threshold survivors so every candidate has deterministic rank_position.
    ordered = sorted(survivors, key=lambda s: _sort_key(s, tiebreaker), reverse=True)
    assign_rank_positions(ordered)

    decision_reason_by_id: Dict[int, str] = {}
    reason_code_by_id: Dict[int, str] = {}

    def _mark_drop(sig: Any, code: str) -> None:
        b = _get_breakdown(sig)
        if b is not None:
            b.reason_codes.append(code)
        dropped.append({"signal": sig, "reason_code": code})
        reason_code_by_id[id(sig)] = code
        decision_reason_by_id[id(sig)] = _human_reason(code, selected=False)

    selected: List[Any] = []
    groups: Dict[str, List[Any]] = {}
    if scope == "GLOBAL":
        groups["__GLOBAL__"] = list(ordered)
    else:
        for sig in ordered:
            sym = str(getattr(sig, "symbol", symbol or "") or "").upper()
            groups.setdefault(sym, []).append(sig)

    for group_key, group_items in groups.items():
        if not group_items:
            continue
        gstate = state_obj.setdefault(group_key, {})
        if window_mode == "FIXED":
            prev_window_key = gstate.get("window_key")
            if prev_window_key != window_key:
                gstate["window_selected_count"] = 0
                gstate["window_winner_identity"] = None
                gstate["window_key"] = window_key

        chosen: Optional[Any] = None
        chosen_reason_code: Optional[str] = None
        top_candidate = group_items[0]

        # Window lock: keep same winner inside fixed window when candidate still exists.
        if window_mode == "FIXED":
            locked_identity = str(gstate.get("window_winner_identity") or "")
            if locked_identity:
                for c in group_items:
                    if _signal_identity(c) == locked_identity:
                        chosen = c
                        chosen_reason_code = V2_DROP_WINDOW_FIXED
                        break

        # Sticky winner: hold winner for N bars unless challenger beats by min_rank_margin.
        sticky_active_kept = False
        if chosen is None and sticky_enabled:
            sticky_until = gstate.get("sticky_until_bar")
            try:
                sticky_until_i = int(sticky_until) if sticky_until is not None else None
            except Exception:
                sticky_until_i = None
            sticky_identity = str(gstate.get("sticky_winner_identity") or "")
            sticky_score = _safe_float(gstate.get("sticky_winner_score"), 0.0)
            bar_i = int(current_bar_index) if current_bar_index is not None else None
            sticky_still_active = (
                sticky_until_i is not None
                and bar_i is not None
                and bar_i <= sticky_until_i
                and bool(sticky_identity)
            )
            if sticky_still_active:
                sticky_candidate = None
                for c in group_items:
                    if _signal_identity(c) == sticky_identity:
                        sticky_candidate = c
                        break
                if sticky_candidate is not None:
                    top_score = _sort_key(top_candidate, tiebreaker)[0]
                    improvement = float(top_score - sticky_score)
                    if (top_candidate is sticky_candidate) or (improvement < min_rank_margin):
                        chosen = sticky_candidate
                        chosen_reason_code = V2_DROP_STICKY_WINNER_ACTIVE
                        sticky_active_kept = True

        if chosen is None:
            chosen = top_candidate

        # Optional margin gate (disabled when sticky kept previous winner).
        if (not sticky_active_kept) and (min_rank_margin > 0.0) and (len(group_items) >= 2):
            chosen_score = _sort_key(chosen, tiebreaker)[0]
            competitor_score = None
            for c in group_items:
                if c is not chosen:
                    competitor_score = _sort_key(c, tiebreaker)[0]
                    break
            if competitor_score is not None and (chosen_score - competitor_score) < min_rank_margin:
                _mark_drop(chosen, V2_DROP_INSUFFICIENT_MARGIN)
                for c in group_items:
                    if c is chosen:
                        continue
                    _mark_drop(c, V2_DROP_LOW_RANK)
                continue

        # Enforce per-window max selections.
        if window_mode == "FIXED":
            used = int(gstate.get("window_selected_count", 0) or 0)
            if used >= max_sel_per_window:
                for c in group_items:
                    _mark_drop(c, V2_DROP_WINDOW_LIMIT)
                continue

        # Final top_n selection within group (chosen first, then best others).
        ordered_group = [chosen] + [c for c in group_items if c is not chosen]
        picked = ordered_group[:top_n]
        selected.extend(picked)
        for c in picked:
            code = chosen_reason_code if c is chosen and chosen_reason_code is not None else ""
            if code:
                reason_code_by_id[id(c)] = code
                decision_reason_by_id[id(c)] = _human_reason(code, selected=True)
            else:
                decision_reason_by_id[id(c)] = _human_reason("", selected=True)
        picked_ids = {id(c) for c in picked}
        for c in group_items:
            if id(c) in picked_ids:
                continue
            # If chosen was sticky/window-fixed, dropped neighbors get explicit reason.
            if chosen_reason_code == V2_DROP_STICKY_WINNER_ACTIVE:
                _mark_drop(c, V2_DROP_STICKY_WINNER_ACTIVE)
            elif chosen_reason_code == V2_DROP_WINDOW_FIXED:
                _mark_drop(c, V2_DROP_WINDOW_FIXED)
            else:
                _mark_drop(c, V2_DROP_LOW_RANK)

        # Persist group state.
        if window_mode == "FIXED":
            gstate["window_winner_identity"] = _signal_identity(chosen)
            gstate["window_selected_count"] = int(gstate.get("window_selected_count", 0) or 0) + len(picked)
            gstate["window_key"] = window_key
        if sticky_enabled:
            bar_i = int(current_bar_index) if current_bar_index is not None else 0
            gstate["sticky_winner_identity"] = _signal_identity(chosen)
            gstate["sticky_winner_score"] = float(_sort_key(chosen, tiebreaker)[0])
            gstate["sticky_until_bar"] = int(bar_i + max(1, sticky_winner_bars) - 1)

    return selected, dropped, {
        "enabled": True,
        "scope": scope,
        "top_n": top_n,
        "window_mode": window_mode,
        "window_bars": window_bars,
        "window_key": window_key,
        "sticky_winner_enabled": sticky_enabled,
        "sticky_winner_bars": sticky_winner_bars,
        "min_rank_margin": min_rank_margin,
        "candidate_count": len(original),
        "post_min_filter_count": len(survivors),
        "selected_count": len(selected),
        "decision_reason_by_signal_id": decision_reason_by_id,
        "reason_code_by_signal_id": reason_code_by_id,
    }


def _extract_production_cfg(cfg: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    strategy_cfg = (cfg or {}).get("strategy", {}) if isinstance(cfg, dict) else {}
    try:
        kill_limit = int(strategy_cfg.get("scoring_v2_kill_switch_error_limit", 3))
    except Exception:
        kill_limit = 3
    return {
        "selection_enabled": bool(strategy_cfg.get("scoring_v2_selection_enabled", False)),
        "production_enabled": bool(strategy_cfg.get("scoring_v2_production_enabled", False)),
        "shadow_mode": bool(strategy_cfg.get("scoring_v2_shadow_mode", False)),
        "fallback_on_error": bool(strategy_cfg.get("scoring_v2_fallback_on_error", True)),
        "kill_switch_enabled": bool(strategy_cfg.get("scoring_v2_kill_switch_enabled", True)),
        "kill_switch_error_limit": max(1, kill_limit),
        "monitoring_enabled": bool(strategy_cfg.get("scoring_v2_monitoring_enabled", True)),
        "rollout_guard_enabled": bool(strategy_cfg.get("scoring_v2_rollout_guard_enabled", False)),
        "rollout_shadow_min_cycles": max(
            1,
            int(strategy_cfg.get("scoring_v2_rollout_shadow_min_cycles", 200) or 200),
        ),
        "rollout_min_v2_selected": max(
            0,
            int(strategy_cfg.get("scoring_v2_rollout_min_v2_selected", 20) or 20),
        ),
        "rollout_max_fallback_rate": max(
            0.0,
            min(1.0, float(strategy_cfg.get("scoring_v2_rollout_max_fallback_rate", 0.05) or 0.05)),
        ),
        "rollout_require_zero_kill_switch": bool(
            strategy_cfg.get("scoring_v2_rollout_require_zero_kill_switch", True)
        ),
    }


def safe_process_scoring_v2(
    signals: List[Any],
    cfg: Optional[Dict[str, Any]],
    runtime_state: Optional[Dict[str, Any]],
) -> Tuple[List[Any], Dict[str, Any]]:
    """Safe production wrapper for scoring-v2 selection.

    Never raises. In case of error, either falls back to legacy signals
    (default) or returns empty selection when fallback_on_error=false.
    """
    legacy_signals = list(signals or [])
    state = runtime_state if isinstance(runtime_state, dict) else {}
    prod_cfg = _extract_production_cfg(cfg)

    if "error_count" not in state:
        state["error_count"] = 0
    if "production_enabled_effective" not in state:
        state["production_enabled_effective"] = bool(prod_cfg["production_enabled"])
    if bool(state.get("v2_disabled_runtime", False)):
        state["production_enabled_effective"] = False
    if not bool(prod_cfg["production_enabled"]):
        state["production_enabled_effective"] = False

    production_effective = bool(state.get("production_enabled_effective", False))
    shadow_mode = bool(prod_cfg["shadow_mode"])
    selection_enabled = bool(prod_cfg["selection_enabled"])
    rollout_guard_enabled = bool(prod_cfg.get("rollout_guard_enabled", False))
    rollout_forced_shadow = False
    rollout_guard_reason = "OFF"
    if rollout_guard_enabled and bool(prod_cfg.get("production_enabled", False)):
        rollout_cycles = int(state.get("rollout_cycles", 0) or 0)
        rollout_selected = int(state.get("rollout_v2_selected", 0) or 0)
        rollout_fallback = int(state.get("rollout_fallback_count", 0) or 0)
        fallback_rate = (float(rollout_fallback) / float(rollout_cycles)) if rollout_cycles > 0 else 0.0
        min_cycles = int(prod_cfg.get("rollout_shadow_min_cycles", 200) or 200)
        min_selected = int(prod_cfg.get("rollout_min_v2_selected", 20) or 20)
        max_fallback_rate = float(prod_cfg.get("rollout_max_fallback_rate", 0.05) or 0.05)
        require_zero_kill = bool(prod_cfg.get("rollout_require_zero_kill_switch", True))
        kill_triggered = bool(state.get("v2_disabled_runtime", False))
        ready = True
        if rollout_cycles < min_cycles:
            ready = False
            rollout_guard_reason = "ROLLOUT_MIN_CYCLES_NOT_MET"
        elif rollout_selected < min_selected:
            ready = False
            rollout_guard_reason = "ROLLOUT_MIN_SELECTED_NOT_MET"
        elif fallback_rate > max_fallback_rate:
            ready = False
            rollout_guard_reason = "ROLLOUT_FALLBACK_RATE_TOO_HIGH"
        elif require_zero_kill and kill_triggered:
            ready = False
            rollout_guard_reason = "ROLLOUT_KILL_SWITCH_PREVIOUSLY_TRIGGERED"
        else:
            rollout_guard_reason = "ROLLOUT_READY"
        if not ready:
            production_effective = False
            rollout_forced_shadow = True
    should_run_v2 = bool(selection_enabled and (production_effective or shadow_mode or rollout_forced_shadow))
    effective_shadow_mode = bool(shadow_mode or rollout_forced_shadow)

    meta: Dict[str, Any] = {
        "shadow_mode": effective_shadow_mode,
        "production_enabled_effective": production_effective,
        "fallback_triggered": False,
        "v2_error_count": int(state.get("error_count", 0) or 0),
        "legacy_accept_count": len(legacy_signals),
        "total_candidates": len(legacy_signals),
        "v2_selected_count": len(legacy_signals),
        "monitoring_enabled": bool(prod_cfg["monitoring_enabled"]),
        "rollout_guard_enabled": rollout_guard_enabled,
        "rollout_guard_forced_shadow": bool(rollout_forced_shadow),
        "rollout_guard_reason": str(rollout_guard_reason),
        "rollout_cycles": int(state.get("rollout_cycles", 0) or 0),
        "rollout_v2_selected": int(state.get("rollout_v2_selected", 0) or 0),
        "rollout_fallback_count": int(state.get("rollout_fallback_count", 0) or 0),
        "shadow_selected_ids": set(),
        "selection_summary": {
            "enabled": False,
            "scope": "PER_SYMBOL",
            "top_n": 1,
            "candidate_count": len(legacy_signals),
            "post_min_filter_count": len(legacy_signals),
            "selected_count": len(legacy_signals),
            "decision_reason_by_signal_id": {},
            "reason_code_by_signal_id": {},
        },
        "dropped_signals": [],
    }

    if not should_run_v2:
        return legacy_signals, meta

    state["rollout_cycles"] = int(state.get("rollout_cycles", 0) or 0) + 1

    try:
        selected_signals, dropped_signals, selection_summary = select_signals_v2(
            signals=legacy_signals,
            cfg=cfg if isinstance(cfg, dict) else {},
            symbol=state.get("symbol"),
            current_bar_index=state.get("current_bar_index"),
            current_time=state.get("current_time"),
            state=state.setdefault("selection_state", {}),
        )
        meta["selection_summary"] = dict(selection_summary or {})
        meta["dropped_signals"] = list(dropped_signals or [])
        meta["total_candidates"] = int(meta["selection_summary"].get("candidate_count", len(legacy_signals)))
        meta["v2_selected_count"] = int(meta["selection_summary"].get("selected_count", len(selected_signals)))
        state["rollout_v2_selected"] = int(state.get("rollout_v2_selected", 0) or 0) + int(
            meta["v2_selected_count"]
        )
        meta["shadow_selected_ids"] = {id(s) for s in (selected_signals or [])}
        meta["rollout_cycles"] = int(state.get("rollout_cycles", 0) or 0)
        meta["rollout_v2_selected"] = int(state.get("rollout_v2_selected", 0) or 0)
        meta["rollout_fallback_count"] = int(state.get("rollout_fallback_count", 0) or 0)

        if effective_shadow_mode:
            # Compute-only mode: do not affect execution path.
            return legacy_signals, meta
        return list(selected_signals or []), meta
    except Exception as exc:
        state["error_count"] = int(state.get("error_count", 0) or 0) + 1
        state["rollout_fallback_count"] = int(state.get("rollout_fallback_count", 0) or 0) + 1
        err_count = int(state["error_count"])
        meta["v2_error_count"] = err_count
        meta["fallback_triggered"] = True

        kill_enabled = bool(prod_cfg["kill_switch_enabled"])
        kill_limit = int(prod_cfg["kill_switch_error_limit"])
        if kill_enabled and err_count >= kill_limit:
            state["production_enabled_effective"] = False
            state["v2_disabled_runtime"] = True
            logging.warning(
                "[SCORING_V2] Kill switch triggered after %d errors; disabling V2 runtime.",
                err_count,
            )

        logging.exception(
            "[SCORING_V2] safe_process_scoring_v2 failed (symbol=%s bar=%s time=%s): %s",
            str(state.get("symbol") or ""),
            str(state.get("current_bar_index")),
            str(state.get("current_time")),
            str(exc),
        )

        meta["production_enabled_effective"] = bool(state.get("production_enabled_effective", False))
        meta["rollout_cycles"] = int(state.get("rollout_cycles", 0) or 0)
        meta["rollout_v2_selected"] = int(state.get("rollout_v2_selected", 0) or 0)
        meta["rollout_fallback_count"] = int(state.get("rollout_fallback_count", 0) or 0)
        if bool(prod_cfg["fallback_on_error"]):
            return legacy_signals, meta
        return [], meta
