from __future__ import annotations

from core.avandra_v9.models import Candle
from core.avandra_v9.poi import resolve_poi


def _candles_for_ob_fvg_buy() -> list[Candle]:
    rows = [
        (1.1000, 1.1010, 1.0990, 1.1005),
        (1.1005, 1.1020, 1.1000, 1.1015),
        (1.1015, 1.1040, 1.1010, 1.1035),  # major high
        (1.1030, 1.1035, 1.1005, 1.1010),
        (1.1010, 1.1015, 1.0990, 1.0995),  # local low
        (1.0998, 1.1008, 1.0988, 1.0992),
        (1.0992, 1.1000, 1.0990, 1.0998),
        (1.1005, 1.1010, 1.0995, 1.0997),  # bearish candle before break => OB
        (1.1020, 1.1050, 1.1025, 1.1045),  # close breaks high + bullish FVG vs idx6
        (1.1042, 1.1056, 1.1035, 1.1040),
        (1.1038, 1.1042, 1.1030, 1.1036),
    ]
    out = []
    for i, (o, h, l, c) in enumerate(rows):
        out.append(
            Candle(
                timestamp=1_700_000_000 + i * 900,
                open=o,
                high=h,
                low=l,
                close=c,
                volume=100.0 + i,
                delta=float(i),
            )
        )
    return out


def test_poi_priority_prefers_ob_fvg_confluence():
    candles = _candles_for_ob_fvg_buy()
    out = resolve_poi(candles, candles, direction="BUY", atr14_m15=0.0010)
    selected = out["selected"]
    assert selected is not None
    assert selected.kind == "OB_FVG"
    assert selected.direction == "BUY"
    assert bool(out["confluence"]) is True
