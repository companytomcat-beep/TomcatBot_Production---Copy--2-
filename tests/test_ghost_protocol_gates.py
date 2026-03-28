from __future__ import annotations

from datetime import datetime, timedelta, timezone

from core.sl_finder_ghost.models import AnchorCandidate, Candle, GhostStatusCode
from core.sl_finder_ghost import protocol as ghost_protocol
from core.sl_finder_ghost.protocol import run_ghost_protocol
from core.strategy_blueprint_v2.adapters import adapt_ghost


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


def _apply_timestamps(candles: list[Candle], timestamps: list[int]) -> list[Candle]:
    out: list[Candle] = []
    for idx, c in enumerate(candles):
        out.append(
            Candle(
                timestamp=int(timestamps[idx]),
                open=c.open,
                high=c.high,
                low=c.low,
                close=c.close,
                volume=c.volume,
            )
        )
    return out


def _gen_neutral(n: int, step: int, start_ts: int, base_price: float) -> list[Candle]:
    out = []
    wave = [0.2, -0.2, 0.1, -0.1]
    price = float(base_price)
    for i in range(n):
        move = float(wave[i % len(wave)])
        o = round(price, 1)
        c = round(price + move, 1)
        h = round(max(o, c) + 0.2, 1)
        l = round(min(o, c) - 0.2, 1)
        out.append(Candle(timestamp=start_ts + i * step, open=o, high=h, low=l, close=c, volume=100.0 + i))
        price = round(base_price + wave[(i + 1) % len(wave)], 1)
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


def test_gate1_allows_broker_weekend_closure_pattern():
    h4_times = [
        datetime(2026, 2, 6, 0, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 6, 4, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 6, 8, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 6, 12, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 6, 16, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 6, 20, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 0, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 4, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 8, 0, tzinfo=timezone.utc),
    ]
    h1_times = [
        datetime(2026, 2, 6, 21, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 6, 22, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 6, 23, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 0, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 1, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 2, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 3, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 4, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 5, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 6, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 7, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 8, 0, tzinfo=timezone.utc),
    ]
    m15_times = [
        datetime(2026, 2, 6, 20, 15, tzinfo=timezone.utc) + timedelta(minutes=15 * i)
        for i in range(15)
    ]
    m15_times.append(datetime(2026, 2, 9, 0, 0, tzinfo=timezone.utc))

    h4 = _apply_timestamps(_gen_bullish(9, 14400, int(h4_times[0].timestamp()), 200.0), [int(x.timestamp()) for x in h4_times])
    h1 = _apply_timestamps(_gen_bullish(12, 3600, int(h1_times[0].timestamp()), 150.0), [int(x.timestamp()) for x in h1_times])
    m15 = _apply_timestamps(_gen_bullish(16, 900, int(m15_times[0].timestamp()), 100.0), [int(x.timestamp()) for x in m15_times])

    h4_slice, h4_err = ghost_protocol._slice_and_gap_check(h4, "H4")
    h1_slice, h1_err = ghost_protocol._slice_and_gap_check(h1, "H1")
    m15_slice, m15_err = ghost_protocol._slice_and_gap_check(m15, "M15")

    assert h4_err is None and len(h4_slice) == 9
    assert h1_err is None and len(h1_slice) == 12
    assert m15_err is None and len(m15_slice) == 16


def test_gate1_rejects_large_gap_outside_broker_weekend_pattern():
    times = [
        datetime(2026, 2, 6, 0, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 6, 4, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 6, 8, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 6, 12, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 6, 16, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 0, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 4, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 8, 0, tzinfo=timezone.utc),
        datetime(2026, 2, 9, 12, 0, tzinfo=timezone.utc),
    ]
    h4 = _apply_timestamps(_gen_bullish(9, 14400, int(times[0].timestamp()), 200.0), [int(x.timestamp()) for x in times])
    _slice, err = ghost_protocol._slice_and_gap_check(h4, "H4")
    assert err == GhostStatusCode.ERR_INCOMPLETE_DATA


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


def test_protocol_keeps_m15_buy_candidate_when_h4_bias_conflicts(monkeypatch):
    h4 = _gen_bullish(14, 14400, 1_700_000_000, 200.0)
    h1 = _gen_neutral(18, 3600, 1_700_000_000, 150.0)
    m15 = _gen_bullish(24, 900, 1_700_000_000, 100.0)
    entry = 106.0

    class _Bias:
        def __init__(self, bias: str):
            self.bias = bias
            self.reason = f"TEST_{bias.upper()}"
            self.events = []

    def _fake_catalog(candles):
        last_ts = int(candles[-1].timestamp)
        if len(candles) == 9:
            anchor = AnchorCandidate(
                anchor_type="FVG",
                grade="B",
                direction="SELL",
                zone_top=entry + 1.0,
                zone_bottom=entry + 0.6,
                index=max(0, len(candles) - 3),
                timestamp=last_ts,
                volume_spike=True,
            )
        else:
            anchor = AnchorCandidate(
                anchor_type="OB",
                grade="A",
                direction="BUY",
                zone_top=entry - 0.6,
                zone_bottom=entry - 1.0,
                index=max(0, len(candles) - 3),
                timestamp=last_ts,
                volume_spike=True,
            )
        return {"anchors": [anchor], "atr14": [1.0] * len(candles), "vol_sma20": [100.0] * len(candles)}

    def _fake_bias(candles):
        if len(candles) == 9:
            return _Bias("Bearish")
        if len(candles) == 12:
            return _Bias("Neutral")
        return _Bias("Bullish")

    monkeypatch.setattr("core.sl_finder_ghost.protocol.catalog_anchors", _fake_catalog)
    monkeypatch.setattr("core.sl_finder_ghost.protocol.derive_bias", _fake_bias)
    monkeypatch.setattr("core.sl_finder_ghost.protocol.detect_pivots_n1", lambda _c: ([], []))
    monkeypatch.setattr("core.sl_finder_ghost.protocol.latest_atr14", lambda _c: 1.0)
    monkeypatch.setattr(
        "core.sl_finder_ghost.protocol.select_primary_anchor",
        lambda anchors, **_k: anchors[0] if anchors else None,
    )

    res = run_ghost_protocol(h4=h4, h1=h1, m15=m15, entry=entry, tick_size=0.1)
    adapted = adapt_ghost(res)

    assert res.H4.status == GhostStatusCode.PASS
    assert res.M15.status == GhostStatusCode.PASS
    assert adapted.selected_tf == "M15"
    mismatch_events = [
        evt
        for evt in res.audit_log
        if evt.gate == "G4" and evt.reason == GhostStatusCode.FAILED_COHERENCE and evt.inputs.get("tf") == "M15"
    ]
    assert mismatch_events
    assert mismatch_events[0].outputs.get("kept_for_later_side_validation") is True


def test_protocol_keeps_m15_sell_candidate_when_h4_bias_conflicts(monkeypatch):
    h4 = _gen_bullish(14, 14400, 1_700_000_000, 200.0)
    h1 = _gen_neutral(18, 3600, 1_700_000_000, 150.0)
    m15 = _gen_bullish(24, 900, 1_700_000_000, 100.0)
    entry = 106.0

    class _Bias:
        def __init__(self, bias: str):
            self.bias = bias
            self.reason = f"TEST_{bias.upper()}"
            self.events = []

    def _fake_catalog(candles):
        last_ts = int(candles[-1].timestamp)
        if len(candles) == 9:
            anchor = AnchorCandidate(
                anchor_type="OB",
                grade="A",
                direction="BUY",
                zone_top=entry - 0.6,
                zone_bottom=entry - 1.0,
                index=max(0, len(candles) - 3),
                timestamp=last_ts,
                volume_spike=True,
            )
        else:
            anchor = AnchorCandidate(
                anchor_type="FVG",
                grade="B",
                direction="SELL",
                zone_top=entry + 1.0,
                zone_bottom=entry + 0.6,
                index=max(0, len(candles) - 3),
                timestamp=last_ts,
                volume_spike=True,
            )
        return {"anchors": [anchor], "atr14": [1.0] * len(candles), "vol_sma20": [100.0] * len(candles)}

    def _fake_bias(candles):
        if len(candles) == 9:
            return _Bias("Bullish")
        if len(candles) == 12:
            return _Bias("Neutral")
        return _Bias("Bearish")

    monkeypatch.setattr("core.sl_finder_ghost.protocol.catalog_anchors", _fake_catalog)
    monkeypatch.setattr("core.sl_finder_ghost.protocol.derive_bias", _fake_bias)
    monkeypatch.setattr("core.sl_finder_ghost.protocol.detect_pivots_n1", lambda _c: ([], []))
    monkeypatch.setattr("core.sl_finder_ghost.protocol.latest_atr14", lambda _c: 1.0)
    monkeypatch.setattr(
        "core.sl_finder_ghost.protocol.select_primary_anchor",
        lambda anchors, **_k: anchors[0] if anchors else None,
    )

    res = run_ghost_protocol(h4=h4, h1=h1, m15=m15, entry=entry, tick_size=0.1)
    adapted = adapt_ghost(res)

    assert res.H4.status == GhostStatusCode.PASS
    assert res.M15.status == GhostStatusCode.PASS
    assert adapted.selected_tf == "M15"
    mismatch_events = [
        evt
        for evt in res.audit_log
        if evt.gate == "G4" and evt.reason == GhostStatusCode.FAILED_COHERENCE and evt.inputs.get("tf") == "M15"
    ]
    assert mismatch_events
    assert mismatch_events[0].outputs.get("kept_for_later_side_validation") is True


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


def test_protocol_falls_back_to_h1_when_m15_is_neutral(monkeypatch):
    h4 = _gen_bullish(14, 14400, 1_700_000_000, 200.0)
    h1 = _gen_bullish(18, 3600, 1_700_000_000, 150.0)
    m15 = _gen_neutral(24, 900, 1_700_000_000, 100.0)
    entry = 106.0

    class _Bias:
        def __init__(self, bias: str):
            self.bias = bias
            self.reason = f"TEST_{bias.upper()}"
            self.events = []

    def _fake_catalog(candles):
        last_ts = int(candles[-1].timestamp)
        return {
            "anchors": [
                AnchorCandidate(
                    anchor_type="OB",
                    grade="A",
                    direction="BUY",
                    zone_top=entry - 1.0,
                    zone_bottom=entry - 1.6,
                    index=max(0, len(candles) - 3),
                    timestamp=last_ts,
                    volume_spike=True,
                )
            ],
            "atr14": [1.0] * len(candles),
            "vol_sma20": [100.0] * len(candles),
        }

    def _fake_bias(candles):
        if len(candles) == 16:
            return _Bias("Neutral")
        return _Bias("Bullish")

    monkeypatch.setattr("core.sl_finder_ghost.protocol.catalog_anchors", _fake_catalog)
    monkeypatch.setattr("core.sl_finder_ghost.protocol.derive_bias", _fake_bias)

    res = run_ghost_protocol(h4=h4, h1=h1, m15=m15, entry=entry, tick_size=0.1)
    adapted = adapt_ghost(res)

    assert res.M15.status == GhostStatusCode.FAILED_NEUTRAL
    assert res.H1.status == GhostStatusCode.PASS
    assert adapted.selected_tf == "H1"
    assert adapted.data_error is False


def test_protocol_falls_back_to_h4_when_h1_and_m15_are_neutral(monkeypatch):
    h4 = _gen_bullish(14, 14400, 1_700_000_000, 200.0)
    h1 = _gen_neutral(18, 3600, 1_700_000_000, 150.0)
    m15 = _gen_neutral(24, 900, 1_700_000_000, 100.0)
    entry = 106.0

    class _Bias:
        def __init__(self, bias: str):
            self.bias = bias
            self.reason = f"TEST_{bias.upper()}"
            self.events = []

    def _fake_catalog(candles):
        last_ts = int(candles[-1].timestamp)
        return {
            "anchors": [
                AnchorCandidate(
                    anchor_type="OB",
                    grade="A",
                    direction="BUY",
                    zone_top=entry - 1.0,
                    zone_bottom=entry - 1.6,
                    index=max(0, len(candles) - 3),
                    timestamp=last_ts,
                    volume_spike=True,
                )
            ],
            "atr14": [1.0] * len(candles),
            "vol_sma20": [100.0] * len(candles),
        }

    def _fake_bias(candles):
        if len(candles) == 9:
            return _Bias("Bullish")
        return _Bias("Neutral")

    monkeypatch.setattr("core.sl_finder_ghost.protocol.catalog_anchors", _fake_catalog)
    monkeypatch.setattr("core.sl_finder_ghost.protocol.derive_bias", _fake_bias)

    res = run_ghost_protocol(h4=h4, h1=h1, m15=m15, entry=entry, tick_size=0.1)
    adapted = adapt_ghost(res)

    assert res.M15.status == GhostStatusCode.FAILED_NEUTRAL
    assert res.H1.status == GhostStatusCode.FAILED_NEUTRAL
    assert res.H4.status == GhostStatusCode.PASS
    assert adapted.selected_tf == "H4"
    assert adapted.data_error is False


def test_protocol_rejects_side_invalid_localized_stop(monkeypatch):
    h4 = _gen_bullish(14, 14400, 1_700_000_000, 200.0)
    h1 = _gen_neutral(18, 3600, 1_700_000_000, 150.0)
    m15 = _gen_neutral(24, 900, 1_700_000_000, 100.0)
    entry = 106.0

    class _Bias:
        def __init__(self, bias: str):
            self.bias = bias
            self.reason = f"TEST_{bias.upper()}"
            self.events = []

    def _fake_catalog(candles):
        last_ts = int(candles[-1].timestamp)
        return {
            "anchors": [
                AnchorCandidate(
                    anchor_type="FVG",
                    grade="B",
                    direction="BUY",
                    zone_top=107.2,
                    zone_bottom=106.8,
                    index=max(0, len(candles) - 3),
                    timestamp=last_ts,
                    volume_spike=True,
                )
            ],
            "atr14": [1.0] * len(candles),
            "vol_sma20": [100.0] * len(candles),
        }

    def _fake_bias(candles):
        if len(candles) == 9:
            return _Bias("Bullish")
        return _Bias("Neutral")

    monkeypatch.setattr("core.sl_finder_ghost.protocol.catalog_anchors", _fake_catalog)
    monkeypatch.setattr("core.sl_finder_ghost.protocol.derive_bias", _fake_bias)
    monkeypatch.setattr("core.sl_finder_ghost.protocol.detect_pivots_n1", lambda _c: ([], []))
    monkeypatch.setattr("core.sl_finder_ghost.protocol.latest_atr14", lambda _c: 1.0)
    monkeypatch.setattr(
        "core.sl_finder_ghost.protocol.select_primary_anchor",
        lambda anchors, **_k: anchors[0] if anchors else None,
    )

    res = run_ghost_protocol(h4=h4, h1=h1, m15=m15, entry=entry, tick_size=0.1)
    adapted = adapt_ghost(res)

    assert res.M15.status == GhostStatusCode.FAILED_NEUTRAL
    assert res.H1.status == GhostStatusCode.FAILED_NEUTRAL
    assert res.H4.status == GhostStatusCode.ERR_LOGIC_VIOLATION
    assert adapted.selected_tf == "NONE"
    assert adapted.data_error is True
