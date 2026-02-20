from typing import Dict, Any, Optional
import logging
from ai_engine.context_processor import compute_dxy_context_adjustment
from core.config_loader import config
from core.exception_hygiene import record_exception


def _weighted_technical_score(
    fallback_score: float,
    factor_scores: Optional[Dict[str, float]],
    regime: str,
    weighting_policy: Optional[Dict[str, Any]] = None,
) -> float:
    """Compute dynamic weighted technical score from trend/volume/liquidity factors."""
    if not isinstance(factor_scores, dict):
        return float(fallback_score)

    weights = {'trend': 0.4, 'volume': 0.25, 'liquidity': 0.35}
    if regime == 'QUIET':
        weights = {'trend': 0.5, 'volume': 0.2, 'liquidity': 0.3}
    elif regime == 'VOLATILE':
        weights = {'trend': 0.3, 'volume': 0.35, 'liquidity': 0.35}

    try:
        trend = float(factor_scores.get('trend', fallback_score))
        volume = float(factor_scores.get('volume', fallback_score))
        liquidity = float(factor_scores.get('liquidity', fallback_score))
    except (TypeError, ValueError):
        return float(fallback_score)

    score = (
        (trend * weights['trend']) +
        (volume * weights['volume']) +
        (liquidity * weights['liquidity'])
    )
    policy = weighting_policy if isinstance(weighting_policy, dict) else {}
    mode = str(policy.get("mode", "BLEND")).strip().upper()
    blend_alpha = _safe_float(policy.get("blend_alpha", 0.8), 0.8)
    blend_alpha = max(0.0, min(1.0, blend_alpha))
    penalty_floor_mult = _safe_float(policy.get("penalty_floor_mult", 0.65), 0.65)
    penalty_floor_mult = max(0.0, min(1.0, penalty_floor_mult))

    base = float(fallback_score)
    weighted = float(score)
    if mode == "LEGACY_BOOST_ONLY":
        out = max(base, weighted)
    elif mode == "WEIGHTED_ONLY":
        out = weighted
    else:
        # BLEND (default): allow penalties, but keep a configurable floor to avoid over-shrinking score.
        out = (blend_alpha * weighted) + ((1.0 - blend_alpha) * base)
        if weighted < base:
            out = max(out, base * penalty_floor_mult)
    return float(max(0.0, min(100.0, out)))


def _safe_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _load_runtime_cfg() -> Dict[str, Any]:
    try:
        cfg = config.load() or {}
        return cfg if isinstance(cfg, dict) else {}
    except Exception as exc:
        record_exception(
            "ai_engine.scoring_matrix._load_runtime_cfg",
            operation="config.load",
            logger=logging.getLogger(__name__),
            recoverable=True,
            exc=exc,
        )
        return {}


def _resolve_weighting_policy(cfg: Dict[str, Any]) -> Dict[str, Any]:
    ai_cfg = cfg.get("ai", {}) if isinstance(cfg, dict) else {}
    mode = str(ai_cfg.get("technical_score_mode", "BLEND")).strip().upper()
    if mode not in ("LEGACY_BOOST_ONLY", "WEIGHTED_ONLY", "BLEND"):
        mode = "BLEND"
    return {
        "mode": mode,
        "blend_alpha": _safe_float(ai_cfg.get("technical_score_blend_alpha", 0.8), 0.8),
        "penalty_floor_mult": _safe_float(ai_cfg.get("technical_penalty_floor_mult", 0.65), 0.65),
    }


def _resolve_context_gate(regime: str, cfg: Dict[str, Any]) -> Dict[str, float]:

    strategy_cfg = cfg.get("strategy", {}) if isinstance(cfg, dict) else {}
    ai_cfg = cfg.get("ai", {}) if isinstance(cfg, dict) else {}

    # By default align contextual gate base with strategy.score_threshold to avoid
    # hidden double-threshold mismatch. If strategy threshold is absent, keep legacy 75.
    base_default = _safe_float(strategy_cfg.get("score_threshold", 75.0), 75.0)
    required_base = _safe_float(ai_cfg.get("required_score_base", base_default), base_default)
    required_quiet = _safe_float(ai_cfg.get("required_score_quiet", max(0.0, required_base - 5.0)), max(0.0, required_base - 5.0))
    required_volatile = _safe_float(ai_cfg.get("required_score_volatile", min(100.0, required_base + 5.0)), min(100.0, required_base + 5.0))
    required_extreme = _safe_float(ai_cfg.get("required_score_extreme", required_volatile), required_volatile)

    sl_base = _safe_float(ai_cfg.get("sl_buffer_multiplier_normal", 1.0), 1.0)
    sl_quiet = _safe_float(ai_cfg.get("sl_buffer_multiplier_quiet", 0.8), 0.8)
    sl_volatile = _safe_float(ai_cfg.get("sl_buffer_multiplier_volatile", 1.5), 1.5)
    sl_extreme = _safe_float(ai_cfg.get("sl_buffer_multiplier_extreme", sl_volatile), sl_volatile)

    regime_norm = str(regime or "NORMAL").upper()
    if regime_norm == "QUIET":
        required = required_quiet
        sl_mult = sl_quiet
    elif regime_norm == "EXTREME":
        required = required_extreme
        sl_mult = sl_extreme
    elif regime_norm == "VOLATILE":
        required = required_volatile
        sl_mult = sl_volatile
    else:
        required = required_base
        sl_mult = sl_base

    required = max(0.0, min(100.0, float(required)))
    sl_mult = max(0.1, float(sl_mult))
    return {
        "required_score": float(required),
        "sl_buffer_multiplier": float(sl_mult),
        "required_score_base": float(required_base),
    }


def apply_contextual_scoring(
    technical_score: float,
    symbol: str,
    direction: str,
    vol_info: Optional[Dict[str, Any]] = None,
    inducement_swept: bool = False,
    factor_scores: Optional[Dict[str, float]] = None
) -> Dict[str, Any]:
    """Combine technical and macro context into final score and allow/deny decision."""
    cfg = _load_runtime_cfg()
    if isinstance(vol_info, dict):
        regime = str(vol_info.get('regime', 'NORMAL')).upper()
    else:
        regime = 'NORMAL'

    weighting_policy = _resolve_weighting_policy(cfg)
    weighted_technical = _weighted_technical_score(
        technical_score,
        factor_scores=factor_scores,
        regime=regime,
        weighting_policy=weighting_policy,
    )

    ctx = 0.0
    dxy_ctx = compute_dxy_context_adjustment(symbol, direction)
    ctx += float(dxy_ctx.get('delta_score', 0.0) or 0.0)
    bias = str(dxy_ctx.get('bias', 'Neutral'))

    # Inducement boost: prioritize institutional setups
    if bool(inducement_swept):
        ctx += 15.0

    gate_cfg = _resolve_context_gate(regime, cfg=cfg)
    required_score = float(gate_cfg.get("required_score", 75.0))
    sl_buffer_multiplier = float(gate_cfg.get("sl_buffer_multiplier", 1.0))

    final = float(weighted_technical) + float(ctx)
    allowed = final >= required_score
    return {
        'technical_score': float(weighted_technical),
        'context_score': float(ctx),
        'final_score': float(final),
        'allowed': bool(allowed),
        'dxy_bias': bias,
        'dxy_context': dxy_ctx,
        'dxy_adjustment': float(dxy_ctx.get('delta_score', 0.0) or 0.0),
        'required_score': float(required_score),
        'required_score_base': float(gate_cfg.get("required_score_base", required_score)),
        'sl_buffer_multiplier': float(sl_buffer_multiplier),
        'volatility_regime': regime,
        'technical_score_mode': str(weighting_policy.get("mode", "BLEND")),
        'factor_scores': factor_scores if isinstance(factor_scores, dict) else None,
    }
