from __future__ import annotations

import re

from core.sl_finder_ghost.models import AnchorCandidate, Candle, Pivot, GhostStatusCode
from core.sl_finder_ghost.protocol import run_ghost_protocol


class _Bias:
    def __init__(self):
        self.bias = "Bullish"
        self.reason = "FIXTURE"
        self.events = []


def _gen(tf_step: int, n: int, start_ts: int) -> list[Candle]:
    out = []
    px = 2510.0
    for i in range(n):
        o = px
        c = px + (0.4 if i % 3 != 1 else -0.2)
        h = max(o, c) + 0.2
        l = min(o, c) - 0.2
        out.append(Candle(timestamp=start_ts + i * tf_step, open=round(o, 1), high=round(h, 1), low=round(l, 1), close=round(c, 1), volume=150.0))
        px += 0.3
    return out


def test_ghost_golden_fixture(monkeypatch):
    h4 = _gen(14400, 14, 1_700_000_000)
    h1 = _gen(3600, 18, 1_700_000_000)
    m15 = _gen(900, 24, 1_700_000_000)

    anchor = AnchorCandidate(
        anchor_type="OB",
        grade="A",
        direction="BUY",
        zone_top=2511.2,
        zone_bottom=2510.8,
        index=10,
        timestamp=1_700_000_000 + 10 * 900,
        volume_spike=True,
    )

    def fake_catalog(_candles):
        return {
            "anchors": [anchor],
            "atr14": [None] * (len(_candles) - 1) + [2.0],
            "vol_sma20": [100.0] * len(_candles),
        }

    def fake_pivots(_candles):
        highs = [Pivot(index=5, timestamp=1, price=2520.0, kind="HIGH")]
        lows = [
            Pivot(index=3, timestamp=1, price=2510.8, kind="LOW"),
            Pivot(index=2, timestamp=1, price=2505.0, kind="LOW"),
        ]
        return highs, lows

    monkeypatch.setattr("core.sl_finder_ghost.protocol.catalog_anchors", fake_catalog)
    monkeypatch.setattr("core.sl_finder_ghost.protocol.derive_bias", lambda _c: _Bias())
    monkeypatch.setattr("core.sl_finder_ghost.protocol.detect_pivots_n1", fake_pivots)
    monkeypatch.setattr("core.sl_finder_ghost.protocol.latest_atr14", lambda _c: 2.0)
    monkeypatch.setattr("core.sl_finder_ghost.protocol.detect_eqh_eql", lambda _h, _l: {"EQH": [], "EQL": [2509.8]})
    monkeypatch.setattr("core.sl_finder_ghost.protocol.select_s2_level", lambda **_k: 2505.0)

    entry = 2512.0
    res = run_ghost_protocol(h4=h4, h1=h1, m15=m15, entry=entry, tick_size=0.1)

    assert res.M15.status == GhostStatusCode.PASS
    assert res.M15.sl_price == 2504.0
    assert abs(res.risk_dist_pct - ((entry - 2504.0) / entry * 100.0)) < 1e-9
    assert res.risk_status == "OK"
    assert re.match(r"^M15-BULLISH-[A-Z_]+-[0-9]+\.[0-9]{5}-[A-F0-9]{3}$", res.verification_hash)
    payload = res.to_dict()
    assert payload["M15"]["sl_price"] == 2504.0
    assert payload["execution_mode"] == "Ghost_v4.0"
