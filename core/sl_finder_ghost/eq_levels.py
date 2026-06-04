"""Equal levels and S2 relocation rules for Ghost SL Finder."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from .models import Pivot
from .pivots import next_higher_swing, next_lower_swing


def _is_equal_level(a: float, b: float, threshold_pct: float = 0.0005) -> bool:
    price = max(abs(float(a)), abs(float(b)), 1e-12)
    return abs(float(a) - float(b)) / price < float(threshold_pct)


def detect_eqh_eql(
    highs: Sequence[Pivot],
    lows: Sequence[Pivot],
    *,
    threshold_pct: float = 0.0005,
) -> Dict[str, List[float]]:
    eqh: List[float] = []
    eql: List[float] = []
    hs = sorted(highs, key=lambda p: int(p.index))
    ls = sorted(lows, key=lambda p: int(p.index))

    for i in range(1, len(hs)):
        p1 = float(hs[i - 1].price)
        p2 = float(hs[i].price)
        if _is_equal_level(p1, p2, threshold_pct=threshold_pct):
            eqh.append((p1 + p2) * 0.5)

    for i in range(1, len(ls)):
        p1 = float(ls[i - 1].price)
        p2 = float(ls[i].price)
        if _is_equal_level(p1, p2, threshold_pct=threshold_pct):
            eql.append((p1 + p2) * 0.5)

    return {"EQH": eqh, "EQL": eql}


def sl_hits_equal_level(sl: float, *, direction: str, eq_levels: Dict[str, List[float]], tick_size: float) -> bool:
    tol = max(1e-12, float(tick_size) * 2.0)
    levels = eq_levels.get("EQL", []) if str(direction) == "BUY" else eq_levels.get("EQH", [])
    return any(abs(float(sl) - float(lv)) <= tol for lv in levels)


def select_s2_level(
    *,
    direction: str,
    reference_level: float,
    highs: Sequence[Pivot],
    lows: Sequence[Pivot],
) -> Optional[float]:
    if str(direction) == "BUY":
        nxt = next_lower_swing(float(reference_level), lows)
        return float(nxt.price) if nxt is not None else None
    nxt = next_higher_swing(float(reference_level), highs)
    return float(nxt.price) if nxt is not None else None
