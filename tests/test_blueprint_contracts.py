import json

from core.strategy_blueprint.contracts import (
    Candle,
    DataBundle,
    DataBundleMeta,
    UnifiedSetup,
    neutral_avandra_stub,
    neutral_ghost_sl_stub,
    neutral_itee_stub,
    neutral_wall_hunter_stub,
)


def test_contracts_basic_dataclasses():
    c = Candle(ts_utc=1700000000, open=1.0, high=1.1, low=0.9, close=1.05, volume=1000.0)
    meta = DataBundleMeta(tick_size=0.0001, pip_size=0.0001)
    bundle = DataBundle(asset="EURUSD", timeframes={"M15": [c]}, meta=meta, entry_price=None)
    assert bundle.asset == "EURUSD"
    assert bundle.timeframes["M15"][0].close == 1.05
    assert bundle.meta.timezone == "UTC"


def test_unified_setup_to_json_roundtrip():
    setup = UnifiedSetup(
        asset="EURUSD",
        ts_utc=1700000000,
        state="OBSERVATION",
        side="NONE",
        entry=None,
        entry_zone=None,
        sl=None,
        tp=[None, None, None],
        rr=None,
        size_factor=1.0,
        modules={
            "itee": neutral_itee_stub(),
            "avandra": neutral_avandra_stub(),
            "ghost_sl": neutral_ghost_sl_stub(),
            "wall_hunter": neutral_wall_hunter_stub(),
        },
        vetoes={
            "data_error": False,
            "choppy": False,
            "uncertain_regime": False,
            "mtf_conflict": False,
            "high_exposure": False,
        },
        reasons=[],
    )
    payload = json.loads(setup.to_json())
    assert payload["asset"] == "EURUSD"
    assert payload["state"] == "OBSERVATION"
    assert isinstance(payload["tp"], list)
    assert len(payload["tp"]) == 3
