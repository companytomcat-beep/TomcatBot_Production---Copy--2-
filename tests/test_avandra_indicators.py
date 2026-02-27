from __future__ import annotations

from core.avandra_v9.indicators import compute_indicator_frame
from core.avandra_v9.models import Candle


def test_indicator_frame_atr_sma_std():
    candles = []
    for i in range(20):
        o = 100.0 + i
        candles.append(
            Candle(
                timestamp=1_700_000_000 + i * 900,
                open=o,
                high=o + 1.0,
                low=o - 1.0,
                close=o,
                volume=10.0 + i,
                delta=float(i + 1),
            )
        )
    df = compute_indicator_frame(candles)
    assert not df.empty
    assert abs(float(df["tr"].iloc[-1]) - 2.0) < 1e-12
    assert abs(float(df["atr14"].iloc[-1]) - 2.0) < 1e-12
    assert abs(float(df["sma_vol20"].iloc[-1]) - 19.5) < 1e-12
    assert float(df["std_delta20"].iloc[-1]) > 0.0

