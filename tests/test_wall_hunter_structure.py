from __future__ import annotations

from core.wall_hunter.models import Candle, Pivot
from core.wall_hunter.structure import detect_structure_events


def test_bos_choch_close_only_and_volume_gate():
    candles = [
        Candle(1, 9.5, 10.0, 9.0, 9.4, 100.0),
        Candle(2, 9.4, 9.8, 8.8, 9.0, 100.0),
        Candle(3, 9.0, 10.0, 8.5, 9.7, 100.0),
        Candle(4, 9.7, 9.9, 8.9, 9.5, 100.0),
        Candle(5, 9.5, 10.2, 9.3, 10.05, 120.0),  # no break (10.05 <= 10.1)
        Candle(6, 10.05, 10.4, 9.9, 10.25, 170.0),  # BOS BULL confirmed
        Candle(7, 10.2, 10.3, 8.6, 8.65, 120.0),  # CHoCH BEAR not confirmed (vol low)
    ]
    pivots = [
        Pivot(index=2, timestamp=3, type="HIGH", price=10.0, candle_range=1.5, atr14=1.0, passed_filter=True),
        Pivot(index=3, timestamp=4, type="LOW", price=8.8, candle_range=1.0, atr14=1.0, passed_filter=True),
    ]
    atr = [1.0] * len(candles)
    sma_vol20 = [100.0] * len(candles)
    events, trend = detect_structure_events(
        candles,
        pivots,
        atr,
        sma_vol20,
        bos_buffer_mult=0.1,
        volume_gate_mult=1.5,
    )
    assert len(events) == 2
    assert events[0].type == "BOS"
    assert events[0].direction == "BULL"
    assert events[0].institutional_confirmed is True
    assert events[1].type == "CHoCH"
    assert events[1].direction == "BEAR"
    assert events[1].institutional_confirmed is False
    assert trend == "UP"
