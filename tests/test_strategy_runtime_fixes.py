import os
import sys
from dataclasses import dataclass
from datetime import timezone

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from ai_engine.scoring_matrix import apply_contextual_scoring
from core import config_loader
from core.mtf_utils import _resolve_signal_row_idx
import signal_layers.signal_generator as sg


def _mk_df() -> pd.DataFrame:
    rows = []
    base_time = pd.Timestamp("2026-01-01T00:00:00Z")
    for i in range(24):
        close = 1.1000 + (i * 0.0005)
        rows.append(
            {
                "time": base_time + pd.Timedelta(minutes=15 * i),
                "open": close - 0.0002,
                "high": close + 0.0003,
                "low": close - 0.0003,
                "close": close,
                "tick_volume": 100 + i,
            }
        )
    return pd.DataFrame(rows)


def test_generate_signals_uses_bar_time_for_time_filter(monkeypatch):
    df = _mk_df()
    captured = {"now": None}

    monkeypatch.setattr(
        sg.config,
        "load",
        lambda: {
            "strategy": {
                "score_threshold": 60,
                "sell_signals_enabled": False,
            }
        },
    )
    monkeypatch.setattr(sg, "identify_swings", lambda _df: [])
    monkeypatch.setattr(sg, "detect_structure", lambda _df, _sw: {"state": "bullish"})
    monkeypatch.setattr(
        sg,
        "evaluate_news_filter",
        lambda **_kwargs: {
            "blocked": False,
            "unavailable": False,
            "reason": "NO_HIGH_IMPACT_EVENT",
            "fail_mode": "ALLOW",
            "enabled": True,
            "window_minutes": 30,
        },
    )

    def _fake_allowed(now=None):
        captured["now"] = now
        return False

    monkeypatch.setattr(sg, "is_trading_allowed", _fake_allowed)
    out = sg.generate_signals("EURUSD", df)
    assert out == []
    assert captured["now"] is not None
    expected = pd.to_datetime(df["time"].iat[-1], utc=True).to_pydatetime()
    assert captured["now"] == expected


@dataclass
class _DummySignal:
    direction: str
    entry_price: float
    signal_idx: int


def test_resolve_signal_row_idx_prefers_signal_idx():
    df = pd.DataFrame(
        {
            "time": pd.date_range("2026-01-01T00:00:00Z", periods=5, freq="15min", tz=timezone.utc),
            "close": [1.10, 1.11, 1.12, 1.13, 1.14],
        }
    )
    sig = _DummySignal(direction="buy", entry_price=1.10, signal_idx=3)
    idx = _resolve_signal_row_idx(sig, df)
    assert idx == 3


def test_context_required_score_defaults_to_strategy_threshold():
    old_loaded = config_loader.config._loaded
    old_data = dict(config_loader.config._data) if isinstance(config_loader.config._data, dict) else config_loader.config._data
    try:
        config_loader.config._loaded = True
        config_loader.config._data = {
            "mt5": {},
            "risk": {"max_lot_cap": 1.0, "min_stop_points": 10, "risk_percent": 1.0},
            "symbols": ["EURUSD"],
            "strategy": {
                "score_threshold": 65,
                "atr_window": 14,
                "swing_window": 5,
                "session_times": {"london": [0, 24], "ny": [0, 24]},
            },
            "ai": {"dxy_bias_enabled": False},
        }
        low = apply_contextual_scoring(64.0, "EURUSD", "buy", vol_info={"regime": "NORMAL"})
        hit = apply_contextual_scoring(65.0, "EURUSD", "buy", vol_info={"regime": "NORMAL"})
    finally:
        config_loader.config._loaded = old_loaded
        config_loader.config._data = old_data

    assert low["required_score"] == 65.0
    assert hit["required_score"] == 65.0
    assert low["allowed"] is False
    assert hit["allowed"] is True
