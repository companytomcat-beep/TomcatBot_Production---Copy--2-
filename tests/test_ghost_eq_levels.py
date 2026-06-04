from __future__ import annotations

from core.sl_finder_ghost.eq_levels import detect_eqh_eql, select_s2_level, sl_hits_equal_level
from core.sl_finder_ghost.models import Pivot


def test_eq_detection_threshold_percent():
    highs = [
        Pivot(index=1, timestamp=1, price=100.00, kind="HIGH"),
        Pivot(index=2, timestamp=2, price=100.04, kind="HIGH"),  # 0.04%
    ]
    lows = [
        Pivot(index=3, timestamp=3, price=90.00, kind="LOW"),
        Pivot(index=4, timestamp=4, price=90.03, kind="LOW"),   # 0.033%
    ]
    eq = detect_eqh_eql(highs, lows, threshold_pct=0.0005)
    assert len(eq["EQH"]) == 1
    assert len(eq["EQL"]) == 1


def test_s2_selection_and_level_hit():
    highs = [
        Pivot(index=1, timestamp=1, price=120.0, kind="HIGH"),
        Pivot(index=2, timestamp=2, price=125.0, kind="HIGH"),
    ]
    lows = [
        Pivot(index=1, timestamp=1, price=100.0, kind="LOW"),
        Pivot(index=2, timestamp=2, price=97.5, kind="LOW"),
        Pivot(index=3, timestamp=3, price=95.0, kind="LOW"),
    ]
    eq = {"EQH": [125.0], "EQL": [99.9]}
    assert sl_hits_equal_level(99.9, direction="BUY", eq_levels=eq, tick_size=0.1)

    s2_buy = select_s2_level(direction="BUY", reference_level=100.0, highs=highs, lows=lows)
    assert s2_buy == 97.5

    s2_sell = select_s2_level(direction="SELL", reference_level=120.0, highs=highs, lows=lows)
    assert s2_sell == 125.0
