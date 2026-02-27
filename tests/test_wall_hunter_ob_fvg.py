from __future__ import annotations

from core.wall_hunter.models import Candle, StructureEvent
from core.wall_hunter.ob_fvg import build_ob_fvg_state


def _base_candles() -> list[Candle]:
    return [
        Candle(1, 10.0, 10.5, 9.8, 10.2, 100.0),
        Candle(2, 10.2, 10.4, 9.9, 10.0, 100.0),
        Candle(3, 10.0, 10.3, 9.7, 9.8, 100.0),
        Candle(4, 9.8, 10.0, 9.0, 9.2, 100.0),   # bearish OB origin
        Candle(5, 9.2, 11.0, 10.6, 10.9, 200.0), # break, bullish FVG vs candle 3
        Candle(6, 10.9, 11.2, 10.5, 11.1, 160.0),# partial FVG fill
        Candle(7, 11.1, 11.3, 10.2, 10.4, 160.0),# full FVG mitigation
        Candle(8, 10.4, 10.6, 9.8, 10.0, 120.0), # OB mitigation overlap
        Candle(9, 10.0, 10.1, 8.6, 8.7, 120.0),  # OB invalidation (close < low-buffer)
    ]


def test_volume_gate_prevents_ob_fvg_creation():
    candles = _base_candles()
    events = [
        StructureEvent(
            index=4,
            timestamp=5,
            type="BOS",
            direction="BULL",
            broken_pivot_index=2,
            broken_pivot_price=10.3,
            close=10.9,
            buffer=0.1,
            valid=True,
            reason="LOW_VOLUME_CONFIRMATION",
            institutional_confirmed=False,
            volume=120.0,
            sma_vol20=100.0,
        )
    ]
    atr = [1.0] * len(candles)
    obs, fvgs = build_ob_fvg_state(candles, events, atr)
    assert obs == []
    assert fvgs == []


def test_ob_and_fvg_lifecycle_create_partial_mitigate_invalidate():
    candles = _base_candles()
    events = [
        StructureEvent(
            index=4,
            timestamp=5,
            type="BOS",
            direction="BULL",
            broken_pivot_index=2,
            broken_pivot_price=10.3,
            close=10.9,
            buffer=0.1,
            valid=True,
            reason="VOLUME_CONFIRMED",
            institutional_confirmed=True,
            volume=200.0,
            sma_vol20=100.0,
        )
    ]
    atr = [1.0] * len(candles)
    obs, fvgs = build_ob_fvg_state(candles, events, atr)
    assert len(obs) == 1
    assert len(fvgs) == 1
    ob = obs[0]
    assert ob.type == "BULLISH"
    assert ob.status == "INVALIDATED"
    assert ob.invalidation_index is not None
    assert any(idx >= 7 for idx in ob.mitigations)

    z = fvgs[0]
    assert z.type == "BULLISH"
    assert any(u.status == "PARTIAL" for u in z.updates)
    assert any(u.status == "MITIGATED" for u in z.updates)
    assert z.status in {"MITIGATED", "INVALIDATED"}


def test_fvg_merge_when_gap_is_small():
    candles = [
        Candle(1, 10.0, 10.4, 9.9, 10.2, 100.0),
        Candle(2, 10.2, 10.6, 10.0, 10.5, 100.0),
        Candle(3, 10.5, 10.8, 10.2, 10.7, 100.0),
        Candle(4, 10.7, 11.1, 11.0, 11.05, 200.0),  # event 1, bullish FVG vs idx=1
        Candle(5, 11.05, 11.2, 10.95, 11.1, 200.0),
        Candle(6, 11.1, 11.3, 11.2, 11.25, 200.0),  # event 2, bullish FVG vs idx=3
        Candle(7, 11.3, 11.5, 11.0, 11.2, 150.0),
        Candle(8, 11.2, 11.3, 10.9, 11.0, 150.0),
    ]
    events = [
        StructureEvent(3, 4, "BOS", "BULL", 1, 10.6, 11.05, 0.1, True, "VOLUME_CONFIRMED", True, 200.0, 100.0),
        StructureEvent(5, 6, "BOS", "BULL", 3, 11.1, 11.25, 0.1, True, "VOLUME_CONFIRMED", True, 200.0, 100.0),
    ]
    atr = [1.0] * len(candles)
    _obs, fvgs = build_ob_fvg_state(candles, events, atr, fvg_merge_gap=0.2)
    # With small distance between zones and threshold=0.2*ATR=0.2, zones should merge.
    assert len(fvgs) == 1
    assert fvgs[0].merged_from != []
