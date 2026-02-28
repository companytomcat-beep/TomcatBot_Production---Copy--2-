from __future__ import annotations

from datetime import datetime, timedelta, timezone

from core.sl_finder_ghost.models import AnchorCandidate, Candle, GhostStatusCode
from core.sl_finder_ghost.protocol import run_ghost_protocol


def _gen_bullish(n: int, step: int, start_ts: int, start_price: float) -> list[Candle]:
    out = []
    px = float(start_price)
    for i in range(n):
        if i % 4 == 1:
            o = round(px + 0.2, 1)
            c = round(px - 0.1, 1)
            v = 220.0
        else:
            o = round(px, 1)
            c = round(px + 0.6, 1)
            v = 120.0
        h = round(max(o, c) + 0.2, 1)
        l = round(min(o, c) - 0.2, 1)
        out.append(Candle(timestamp=start_ts + i * step, open=o, high=h, low=l, close=c, volume=v))
        px = round(px + 0.4, 1)
    return out


def test_gate0_scalelock_rejects_tick_mismatch():
    h4 = _gen_bullish(10, 14400, 1_700_000_000, 100.0)
    h1 = _gen_bullish(13, 3600, 1_700_000_000, 100.0)
    m15 = _gen_bullish(17, 900, 1_700_000_000, 100.0)
    # Inject non-tick-aligned value for tick_size=0.1
    m15[3] = Candle(timestamp=m15[3].timestamp, open=100.05, high=100.3, low=99.9, close=100.2, volume=100.0)

    res = run_ghost_protocol(h4=h4, h1=h1, m15=m15, entry=101.0, tick_size=0.1)
    assert res.H4.status == GhostStatusCode.ERR_SCALELOCK
    assert res.M15.gate_failed == "G0"


def test_gate1_incomplete_data():
    h4 = _gen_bullish(5, 14400, 1_700_000_000, 200.0)
    h1 = _gen_bullish(6, 3600, 1_700_000_000, 150.0)
    m15 = _gen_bullish(7, 900, 1_700_000_000, 100.0)

    res = run_ghost_protocol(h4=h4, h1=h1, m15=m15, entry=101.0, tick_size=0.1)
    assert res.H4.status == GhostStatusCode.ERR_INCOMPLETE_DATA
    assert res.H4.gate_failed == "G1"


def test_protocol_full_pass_on_aligned_bullish_data(monkeypatch):
    h4 = _gen_bullish(14, 14400, 1_700_000_000, 200.0)
    h1 = _gen_bullish(18, 3600, 1_700_000_000, 150.0)
    m15 = _gen_bullish(24, 900, 1_700_000_000, 100.0)
    entry = float(m15[-1].close)

    class _B:
        def __init__(self):
            self.bias = "Bullish"
            self.reason = "TEST_FORCE_BULLISH"
            self.events = []

    def _fake_catalog(candles):
        buy_anchor = AnchorCandidate(
            anchor_type="OB",
            grade="A",
            direction="BUY",
            zone_top=float(entry) - 0.5,
            zone_bottom=float(entry) - 0.8,
            index=max(0, len(candles) - 3),
            timestamp=int(candles[-1].timestamp),
            volume_spike=True,
        )
        return {"anchors": [buy_anchor], "atr14": [None] * len(candles), "vol_sma20": [100.0] * len(candles)}

    monkeypatch.setattr("core.sl_finder_ghost.protocol.derive_bias", lambda _c: _B())
    monkeypatch.setattr("core.sl_finder_ghost.protocol.catalog_anchors", _fake_catalog)

    res = run_ghost_protocol(h4=h4, h1=h1, m15=m15, entry=entry, tick_size=0.1)
    assert res.H4.status == GhostStatusCode.PASS
    assert res.H1.status == GhostStatusCode.PASS
    assert res.M15.status == GhostStatusCode.PASS
    assert res.M15.sl_price is not None
    assert isinstance(res.verification_hash, str) and len(res.verification_hash) > 8


def test_gate1_allows_m15_midnight_maintenance_gap(monkeypatch):
    h4 = _gen_bullish(14, 14400, 1_700_000_000, 200.0)
    h1 = _gen_bullish(18, 3600, 1_700_000_000, 150.0)
    start_dt = datetime(2026, 2, 24, 21, 0, tzinfo=timezone.utc)
    timestamps = [int((start_dt + timedelta(minutes=15 * i)).timestamp()) for i in range(12)]
    tail_start = datetime(2026, 2, 25, 1, 0, tzinfo=timezone.utc)
    timestamps.extend(int((tail_start + timedelta(minutes=15 * i)).timestamp()) for i in range(4))
    m15 = _gen_bullish(16, 900, timestamps[0], 100.0)
    shifted: list[Candle] = []
    for idx, c in enumerate(m15):
        ts = int(timestamps[idx])
        shifted.append(
            Candle(
                timestamp=ts,
                open=c.open,
                high=c.high,
                low=c.low,
                close=c.close,
                volume=c.volume,
            )
        )
    m15 = shifted

    class _B:
        def __init__(self):
            self.bias = "Bullish"
            self.reason = "TEST_FORCE_BULLISH"
            self.events = []

    def _fake_catalog(candles):
        return {
            "anchors": [
                AnchorCandidate(
                    anchor_type="OB",
                    grade="A",
                    direction="BUY",
                    zone_top=105.0,
                    zone_bottom=104.0,
                    index=max(0, len(candles) - 3),
                    timestamp=int(candles[-1].timestamp),
                    volume_spike=True,
                )
            ],
            "atr14": [1.0] * len(candles),
            "vol_sma20": [100.0] * len(candles),
        }

    monkeypatch.setattr("core.sl_finder_ghost.protocol.derive_bias", lambda _c: _B())
    monkeypatch.setattr("core.sl_finder_ghost.protocol.catalog_anchors", _fake_catalog)

    res = run_ghost_protocol(h4=h4, h1=h1, m15=m15, entry=106.0, tick_size=0.1)
    assert res.M15.gate_failed != "G1"
