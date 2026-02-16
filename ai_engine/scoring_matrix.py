from typing import Dict, Any, Optional
from ai_engine.context_processor import compute_dxy_context_adjustment


def _weighted_technical_score(
    fallback_score: float,
    factor_scores: Optional[Dict[str, float]],
    regime: str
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
    except Exception:
        return float(fallback_score)

    score = (
        (trend * weights['trend']) +
        (volume * weights['volume']) +
        (liquidity * weights['liquidity'])
    )
    # Backward-compatibility guard: dynamic matrix may boost quality gates,
    # but should not unintentionally downgrade an already-qualified setup.
    return float(max(float(fallback_score), float(score)))


def apply_contextual_scoring(
    technical_score: float,
    symbol: str,
    direction: str,
    vol_info: Optional[Dict[str, Any]] = None,
    inducement_swept: bool = False,
    factor_scores: Optional[Dict[str, float]] = None
) -> Dict[str, Any]:
    """Combine technical and macro context into final score and allow/deny decision."""
    if isinstance(vol_info, dict):
        regime = str(vol_info.get('regime', 'NORMAL')).upper()
    else:
        regime = 'NORMAL'

    weighted_technical = _weighted_technical_score(technical_score, factor_scores=factor_scores, regime=regime)

    ctx = 0.0
    dxy_ctx = compute_dxy_context_adjustment(symbol, direction)
    ctx += float(dxy_ctx.get('delta_score', 0.0) or 0.0)
    bias = str(dxy_ctx.get('bias', 'Neutral'))

    # Inducement boost: prioritize institutional setups
    if bool(inducement_swept):
        ctx += 15.0

    required_score = 75.0
    sl_buffer_multiplier = 1.0
    if regime == 'QUIET':
        required_score = 70.0
        sl_buffer_multiplier = 0.8
    elif regime == 'VOLATILE':
        required_score = 80.0
        sl_buffer_multiplier = 1.5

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
        'sl_buffer_multiplier': float(sl_buffer_multiplier),
        'volatility_regime': regime,
        'factor_scores': factor_scores if isinstance(factor_scores, dict) else None,
    }
