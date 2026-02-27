"""Deterministic veto and size-factor rules for blueprint setup assembly."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from .contracts import AvandraResultStub, GhostSLResultStub, ITEEResultStub


@dataclass(slots=True)
class ConflictDecision:
    hard_veto: bool
    size_factor: float
    vetoes: Dict[str, bool]
    reasons: List[str]


def _norm_mode(mode: str) -> str:
    m = str(mode or "conservative").strip().lower()
    if m not in ("conservative", "aggressive"):
        return "conservative"
    return m


def compute_rr(side: str, entry: Optional[float], sl: Optional[float], tp1: Optional[float]) -> Optional[float]:
    if entry is None or sl is None or tp1 is None:
        return None
    try:
        e = float(entry)
        s = float(sl)
        t = float(tp1)
    except (TypeError, ValueError):
        return None

    d = str(side or "NONE").upper()
    if d == "BUY":
        denom = e - s
        if denom <= 0:
            return None
        return (t - e) / denom
    if d == "SELL":
        denom = s - e
        if denom <= 0:
            return None
        return (e - t) / denom
    return None


def apply_conflict_rules(
    *,
    itee: ITEEResultStub,
    avandra: AvandraResultStub,
    ghost: GhostSLResultStub,
    mode: str,
    min_size_factor: float,
) -> ConflictDecision:
    normalized_mode = _norm_mode(mode)
    min_sf = max(0.0, float(min_size_factor))
    size_factor = 1.0
    hard_veto = False
    reasons: List[str] = []
    vetoes = {
        "data_error": False,
        "choppy": False,
        "uncertain_regime": False,
        "mtf_conflict": False,
        "high_exposure": False,
    }

    if bool(itee.data_error) or bool(avandra.data_error) or bool(ghost.data_error):
        vetoes["data_error"] = True
        hard_veto = True
        reasons.append("VETO_DATA_ERROR")

    if bool(itee.choppy):
        vetoes["choppy"] = True
        hard_veto = True
        reasons.append("VETO_CHOPPY")

    if str(avandra.status or "").upper() == "NO-TRADE":
        hard_veto = True
        reasons.append("VETO_AVANDRA_NO_TRADE")

    uncertain = bool(itee.uncertain_regime) or (50.0 <= float(itee.tes) <= 70.0)
    if uncertain:
        vetoes["uncertain_regime"] = True
        size_factor *= 0.5
        reasons.append("SOFT_UNCERTAIN_REGIME")

    score = int(avandra.score or 0)
    if 70 <= score <= 89:
        size_factor *= 0.5
        reasons.append("SOFT_AVANDRA_SCORE_70_89")

    if str(avandra.status or "").upper() == "CONDITIONAL":
        vetoes["mtf_conflict"] = True
        size_factor *= 0.5
        reasons.append("SOFT_MTF_CONFLICT_CONDITIONAL")

    risk_pct = ghost.risk_pct
    if risk_pct is not None and float(risk_pct) > 2.0:
        vetoes["high_exposure"] = True
        if normalized_mode == "conservative":
            hard_veto = True
            reasons.append("VETO_HIGH_EXPOSURE_CONSERVATIVE")
        else:
            size_factor *= 0.5
            reasons.append("SOFT_HIGH_EXPOSURE_AGGRESSIVE")

    if size_factor < min_sf:
        hard_veto = True
        reasons.append("VETO_SIZE_FACTOR_BELOW_MIN")

    size_factor = max(0.0, float(size_factor))
    return ConflictDecision(
        hard_veto=bool(hard_veto),
        size_factor=size_factor,
        vetoes=vetoes,
        reasons=reasons,
    )


__all__ = [
    "ConflictDecision",
    "compute_rr",
    "apply_conflict_rules",
]
