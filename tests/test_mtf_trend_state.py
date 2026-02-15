import os
import sys
from datetime import timezone
from dataclasses import dataclass

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import config_loader
from core.mtf_utils import attach_trend_state, compute_trend_state_df, filter_signals_by_trend, load_symbol_mtf_data


def _make_df(start: str, freq: str, closes) -> pd.DataFrame:
    base = pd.to_datetime(start, utc=True)
    times = pd.date_range(base, periods=len(closes), freq=freq, tz=timezone.utc)
    data = {
        "time": times,
        "open": closes,
        "high": [c + 0.001 for c in closes],
        "low": [c - 0.001 for c in closes],
        "close": closes,
        "tick_volume": [100 + i for i in range(len(closes))],
        "volume": [100 + i for i in range(len(closes))],
    }
    return pd.DataFrame(data)


class DummyEngine:
    def __init__(self):
        self.frames = {
            "H4": _make_df("2026-01-01T00:00:00Z", "4h", [1.00 + (i * 0.01) for i in range(30)]),
            "H1": _make_df("2026-01-01T00:00:00Z", "1h", [1.00 + (i * 0.005) for i in range(80)]),
            "M15": _make_df("2026-01-01T00:00:00Z", "15min", [1.00 + (i * 0.002) for i in range(120)]),
        }

    def fetch_symbol_data(self, symbol: str, timeframe: str) -> pd.DataFrame:
        _ = symbol
        return self.frames.get(str(timeframe).upper(), pd.DataFrame()).copy()


@dataclass
class DummySignal:
    direction: str
    entry_price: float


def test_compute_trend_state_df_values():
    closes = [1.0 + (i * 0.01) for i in range(120)]
    df_trend = _make_df("2026-01-01T00:00:00Z", "1h", closes)
    out = compute_trend_state_df(df_trend)
    assert "trend_state" in out.columns
    vals = set(out["trend_state"].dropna().astype(str).str.upper().unique())
    assert vals.issubset({"BULLISH", "BEARISH", "NEUTRAL"})


def test_attach_trend_state_no_lookahead():
    df_trend = _make_df("2026-01-01T00:00:00Z", "1h", [1.0 + (i * 0.01) for i in range(40)])
    df_entry = _make_df("2026-01-01T00:30:00Z", "15min", [1.0 + (i * 0.002) for i in range(120)])
    out = attach_trend_state(df_entry, df_trend)
    assert "trend_state" in out.columns
    aligned = out[["time", "trend_time"]].dropna()
    assert not aligned.empty
    assert (aligned["trend_time"] <= aligned["time"]).all()


def test_mtf_disabled_defaults_neutral_state():
    cfg = {
        "strategy": {
            "mtf_enabled": False,
            "trend_tf": "H4",
            "confirm_tf": "H1",
            "confirm_tf_enabled": True,
            "entry_tf": "M15",
        }
    }
    bundle = load_symbol_mtf_data(ROOT, "EURUSD", DummyEngine(), cfg)
    assert bundle["mtf_enabled"] is False
    assert "trend_state" in bundle["df_entry"].columns
    assert (bundle["df_entry"]["trend_state"] == "NEUTRAL").all()
    assert "entry_structure_state" in bundle["df_entry"].columns
    assert "entry_structure_event_type" in bundle["df_entry"].columns
    assert "entry_structure_event_direction" in bundle["df_entry"].columns
    assert (bundle["df_entry"]["entry_structure_state"] == "NEUTRAL").all()
    assert (bundle["df_entry"]["entry_structure_event_type"] == "NONE").all()
    assert (bundle["df_entry"]["entry_structure_event_direction"] == "NEUTRAL").all()


def test_filter_signals_by_trend_uses_signal_aligned_state():
    df_entry = pd.DataFrame(
        {
            "time": pd.to_datetime(
                ["2026-01-01T00:00:00Z", "2026-01-01T00:15:00Z", "2026-01-01T00:30:00Z"],
                utc=True,
            ),
            "close": [100.0, 101.0, 102.0],
            "trend_state": ["BEARISH", "BULLISH", "NEUTRAL"],
        }
    )
    signals = [
        DummySignal(direction="buy", entry_price=100.0),   # maps to BEARISH -> block
        DummySignal(direction="buy", entry_price=101.0),   # maps to BULLISH -> allow
        DummySignal(direction="sell", entry_price=100.0),  # maps to BEARISH -> allow
        DummySignal(direction="sell", entry_price=102.0),  # maps to NEUTRAL -> block
    ]
    old_loaded = config_loader.config._loaded
    old_data = dict(config_loader.config._data) if isinstance(config_loader.config._data, dict) else config_loader.config._data
    try:
        config_loader.config._loaded = True
        config_loader.config._data = {
            "strategy": {
                "entry_structure_confirm_enabled": False,
                "liquidity_context_enabled": False,
            }
        }
        out = filter_signals_by_trend(signals, df_entry, mtf_enabled=True)
    finally:
        config_loader.config._loaded = old_loaded
        config_loader.config._data = old_data
    assert len(out) == 2
    pairs = {(s.direction, s.entry_price) for s in out}
    assert ("buy", 101.0) in pairs
    assert ("sell", 100.0) in pairs


def test_compute_trend_state_df_structural_is_causal_against_future_extension():
    # Build a wave-like sequence to force confirmed swings and BOS events.
    closes = [
        100.0, 101.0, 99.5, 102.0, 100.5, 103.0, 101.0, 104.0, 102.0, 105.0,
        103.0, 106.0, 104.5, 107.0, 105.5, 108.0, 106.0, 109.0, 107.0, 110.0,
    ]
    base = _make_df("2026-01-01T00:00:00Z", "1h", closes)
    extended = pd.concat(
        [
            base,
            _make_df(
                "2026-01-01T20:00:00Z",
                "1h",
                [111.0, 109.0, 112.0, 110.0, 113.0, 111.0],
            ),
        ],
        ignore_index=True,
    )

    old_loaded = config_loader.config._loaded
    old_data = dict(config_loader.config._data) if isinstance(config_loader.config._data, dict) else config_loader.config._data
    try:
        # Keep swing window small in test for quick structural confirmations.
        config_loader.config._loaded = True
        config_loader.config._data = {
            "strategy": {"swing_window": 2}
        }
        out_base = compute_trend_state_df(base, method="swing_bos")
        out_ext = compute_trend_state_df(extended, method="swing_bos")
    finally:
        config_loader.config._loaded = old_loaded
        config_loader.config._data = old_data

    lhs = out_base["trend_state"].tolist()
    rhs = out_ext["trend_state"].iloc[: len(base)].tolist()
    assert lhs == rhs


def test_compute_trend_state_df_incremental_stability_on_overlapping_timestamps():
    closes_a = [
        100.0, 101.5, 99.0, 102.0, 100.0, 103.0, 101.0, 104.5, 102.0, 105.0,
        103.0, 106.0, 104.0, 107.0, 105.0, 108.0,
    ]
    closes_future = [109.0, 107.0, 110.0, 108.0, 111.0, 109.5]
    df_a = _make_df("2026-01-01T00:00:00Z", "1h", closes_a)
    df_future = _make_df("2026-01-01T16:00:00Z", "1h", closes_future)
    df_b = pd.concat([df_a, df_future], ignore_index=True)

    old_loaded = config_loader.config._loaded
    old_data = dict(config_loader.config._data) if isinstance(config_loader.config._data, dict) else config_loader.config._data
    try:
        config_loader.config._loaded = True
        config_loader.config._data = {"strategy": {"swing_window": 2}}
        out_a = compute_trend_state_df(df_a, method="swing_bos")
        out_b = compute_trend_state_df(df_b, method="swing_bos")
    finally:
        config_loader.config._loaded = old_loaded
        config_loader.config._data = old_data

    lhs = out_a[["time", "trend_state"]].rename(columns={"trend_state": "state_a"})
    rhs = out_b[["time", "trend_state"]].rename(columns={"trend_state": "state_b"})
    merged = lhs.merge(rhs, on="time", how="inner")
    assert len(merged) == len(df_a)
    assert (merged["state_a"] == merged["state_b"]).all()


def test_compute_trend_state_df_structural_detects_non_neutral_states():
    closes = [
        100.0, 102.0, 105.0, 103.0, 101.0, 104.0, 102.0, 106.0, 104.0, 103.0,
        107.0, 105.0, 104.0, 108.0, 106.0,
    ]
    df = _make_df("2026-01-01T00:00:00Z", "1h", closes)

    old_loaded = config_loader.config._loaded
    old_data = dict(config_loader.config._data) if isinstance(config_loader.config._data, dict) else config_loader.config._data
    try:
        config_loader.config._loaded = True
        config_loader.config._data = {
            "strategy": {"swing_window": 2}
        }
        out = compute_trend_state_df(df, method="swing_bos")
    finally:
        config_loader.config._loaded = old_loaded
        config_loader.config._data = old_data

    vals = set(out["trend_state"].dropna().astype(str).str.upper().unique())
    assert "NEUTRAL" in vals
    assert ("BULLISH" in vals) or ("BEARISH" in vals)


def test_entry_structure_confirmation_gate_blocks_unconfirmed_signals():
    df_entry = pd.DataFrame(
        {
            "time": pd.to_datetime(
                [
                    "2026-01-01T00:00:00Z",
                    "2026-01-01T00:15:00Z",
                    "2026-01-01T00:30:00Z",
                ],
                utc=True,
            ),
            "close": [100.0, 101.0, 102.0],
            "trend_state": ["BULLISH", "BULLISH", "BULLISH"],
            "entry_structure_state": ["BULLISH", "BULLISH", "BULLISH"],
            "entry_structure_event_type": ["NONE", "BOS", "NONE"],
            "entry_structure_event_direction": ["NEUTRAL", "BULLISH", "NEUTRAL"],
        }
    )
    signals = [
        DummySignal(direction="buy", entry_price=101.0),  # confirmed by BOS on same bar
        DummySignal(direction="buy", entry_price=102.0),  # no event on same bar -> blocked
    ]

    old_loaded = config_loader.config._loaded
    old_data = dict(config_loader.config._data) if isinstance(config_loader.config._data, dict) else config_loader.config._data
    try:
        config_loader.config._loaded = True
        config_loader.config._data = {
            "strategy": {
                "entry_structure_confirm_enabled": True,
                "entry_structure_confirm_lookback_bars": 1,
                "entry_structure_allow_choch": True,
                "entry_structure_require_state": True,
                "liquidity_context_enabled": False,
            }
        }
        out = filter_signals_by_trend(signals, df_entry, mtf_enabled=True)
    finally:
        config_loader.config._loaded = old_loaded
        config_loader.config._data = old_data

    assert len(out) == 1
    assert out[0].entry_price == 101.0


def test_liquidity_context_blocks_midrange_entry():
    # Equal lows around 100 exist, but signal entry is far at ~110 (mid/extended range).
    df_entry = pd.DataFrame(
        {
            "time": pd.to_datetime(
                [
                    "2026-01-01T00:00:00Z",
                    "2026-01-01T00:15:00Z",
                    "2026-01-01T00:30:00Z",
                    "2026-01-01T00:45:00Z",
                    "2026-01-01T01:00:00Z",
                    "2026-01-01T01:15:00Z",
                    "2026-01-01T01:30:00Z",
                ],
                utc=True,
            ),
            "open": [101.0, 100.5, 102.0, 100.6, 103.0, 104.0, 110.0],
            "high": [101.4, 101.0, 102.5, 101.0, 103.5, 104.5, 110.5],
            "low": [100.5, 100.0, 100.7, 100.02, 100.8, 103.5, 109.5],
            "close": [101.0, 100.4, 102.0, 100.6, 103.0, 104.0, 110.0],
            "volume": [100, 120, 110, 130, 120, 140, 150],
            "tick_volume": [100, 120, 110, 130, 120, 140, 150],
            "trend_state": ["BULLISH"] * 7,
            "entry_structure_state": ["BULLISH"] * 7,
            "entry_structure_event_type": ["NONE", "NONE", "BOS", "NONE", "NONE", "NONE", "BOS"],
            "entry_structure_event_direction": ["NEUTRAL", "NEUTRAL", "BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL", "BULLISH"],
        }
    )
    sigs = [DummySignal(direction="buy", entry_price=110.0)]

    old_loaded = config_loader.config._loaded
    old_data = dict(config_loader.config._data) if isinstance(config_loader.config._data, dict) else config_loader.config._data
    try:
        config_loader.config._loaded = True
        config_loader.config._data = {
            "strategy": {
                "swing_window": 1,
                "entry_structure_confirm_enabled": True,
                "entry_structure_confirm_lookback_bars": 3,
                "liquidity_context_enabled": True,
                "liquidity_require_sweep": False,  # isolate proximity check
                "liquidity_proximity_atr_mult": 0.2,
                "liquidity_require_equal_level": True,
            }
        }
        out = filter_signals_by_trend(sigs, df_entry, mtf_enabled=True)
    finally:
        config_loader.config._loaded = old_loaded
        config_loader.config._data = old_data

    assert len(out) == 0


def test_liquidity_context_allows_near_recent_sweep():
    # EQL near 100, then bearish sweep below level with quick return; entry remains near level.
    df_entry = pd.DataFrame(
        {
            "time": pd.to_datetime(
                [
                    "2026-01-01T00:00:00Z",
                    "2026-01-01T00:15:00Z",
                    "2026-01-01T00:30:00Z",
                    "2026-01-01T00:45:00Z",
                    "2026-01-01T01:00:00Z",
                    "2026-01-01T01:15:00Z",
                    "2026-01-01T01:30:00Z",
                ],
                utc=True,
            ),
            "open": [101.0, 100.4, 101.2, 100.6, 101.3, 100.1, 100.2],
            "high": [101.5, 101.0, 101.6, 101.1, 101.7, 101.0, 100.8],
            "low": [100.5, 100.0, 100.7, 100.02, 100.8, 99.6, 99.9],
            "close": [101.0, 100.4, 101.2, 100.6, 101.3, 100.3, 100.2],
            "volume": [100, 120, 110, 130, 125, 260, 150],
            "tick_volume": [100, 120, 110, 130, 125, 260, 150],
            "trend_state": ["BULLISH"] * 7,
            "entry_structure_state": ["BULLISH"] * 7,
            "entry_structure_event_type": ["NONE", "NONE", "BOS", "NONE", "NONE", "NONE", "BOS"],
            "entry_structure_event_direction": ["NEUTRAL", "NEUTRAL", "BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL", "BULLISH"],
        }
    )
    sigs = [DummySignal(direction="buy", entry_price=100.2)]

    old_loaded = config_loader.config._loaded
    old_data = dict(config_loader.config._data) if isinstance(config_loader.config._data, dict) else config_loader.config._data
    try:
        config_loader.config._loaded = True
        config_loader.config._data = {
            "strategy": {
                "swing_window": 1,
                "entry_structure_confirm_enabled": True,
                "entry_structure_confirm_lookback_bars": 3,
                "liquidity_context_enabled": True,
                "liquidity_require_sweep": True,
                "liquidity_require_volume_confirmation": False,
                "liquidity_sweep_lookback_bars": 3,
                "liquidity_proximity_atr_mult": 0.4,
                "liquidity_require_equal_level": True,
                "liquidity_eq_atr_multiplier": 0.5,
            }
        }
        out = filter_signals_by_trend(sigs, df_entry, mtf_enabled=True)
    finally:
        config_loader.config._loaded = old_loaded
        config_loader.config._data = old_data

    assert len(out) == 1
    assert out[0].entry_price == 100.2


def test_liquidity_context_incremental_stability_on_overlap():
    base_df = pd.DataFrame(
        {
            "time": pd.to_datetime(
                [
                    "2026-01-01T00:00:00Z",
                    "2026-01-01T00:15:00Z",
                    "2026-01-01T00:30:00Z",
                    "2026-01-01T00:45:00Z",
                    "2026-01-01T01:00:00Z",
                    "2026-01-01T01:15:00Z",
                    "2026-01-01T01:30:00Z",
                ],
                utc=True,
            ),
            "open": [101.0, 100.4, 101.2, 100.6, 101.3, 100.1, 100.2],
            "high": [101.5, 101.0, 101.6, 101.1, 101.7, 101.0, 100.8],
            "low": [100.5, 100.0, 100.7, 100.02, 100.8, 99.6, 99.9],
            "close": [101.0, 100.4, 101.2, 100.6, 101.3, 100.3, 100.2],
            "volume": [100, 120, 110, 130, 125, 260, 150],
            "tick_volume": [100, 120, 110, 130, 125, 260, 150],
            "trend_state": ["BULLISH"] * 7,
            "entry_structure_state": ["BULLISH"] * 7,
            "entry_structure_event_type": ["NONE", "NONE", "BOS", "NONE", "NONE", "NONE", "BOS"],
            "entry_structure_event_direction": ["NEUTRAL", "NEUTRAL", "BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL", "BULLISH"],
        }
    )
    future_df = pd.DataFrame(
        {
            "time": pd.to_datetime(
                ["2026-01-01T01:45:00Z", "2026-01-01T02:00:00Z", "2026-01-01T02:15:00Z"],
                utc=True,
            ),
            "open": [103.0, 104.0, 103.5],
            "high": [103.4, 104.5, 103.9],
            "low": [102.7, 103.7, 103.2],
            "close": [103.1, 104.2, 103.6],
            "volume": [140, 150, 145],
            "tick_volume": [140, 150, 145],
            "trend_state": ["BULLISH"] * 3,
            "entry_structure_state": ["BULLISH"] * 3,
            "entry_structure_event_type": ["NONE", "NONE", "NONE"],
            "entry_structure_event_direction": ["NEUTRAL", "NEUTRAL", "NEUTRAL"],
        }
    )
    extended_df = pd.concat([base_df, future_df], ignore_index=True)
    sig = DummySignal(direction="buy", entry_price=100.2)

    old_loaded = config_loader.config._loaded
    old_data = dict(config_loader.config._data) if isinstance(config_loader.config._data, dict) else config_loader.config._data
    try:
        config_loader.config._loaded = True
        config_loader.config._data = {
            "strategy": {
                "swing_window": 1,
                "entry_structure_confirm_enabled": True,
                "entry_structure_confirm_lookback_bars": 3,
                "liquidity_context_enabled": True,
                "liquidity_require_sweep": True,
                "liquidity_require_volume_confirmation": False,
                "liquidity_sweep_lookback_bars": 3,
                "liquidity_proximity_atr_mult": 0.2,
                "liquidity_require_equal_level": True,
                "liquidity_eq_atr_multiplier": 0.5,
            }
        }
        out_a = filter_signals_by_trend([sig], base_df, mtf_enabled=True)
        out_b = filter_signals_by_trend([sig], extended_df, mtf_enabled=True)
    finally:
        config_loader.config._loaded = old_loaded
        config_loader.config._data = old_data

    assert (len(out_a) > 0) == (len(out_b) > 0)
