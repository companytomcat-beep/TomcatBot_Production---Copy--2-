import inspect

import pandas as pd

import signal_layers.signal_generator as sg


def _mk_df() -> pd.DataFrame:
    rows = []
    base = 1.0000
    for i in range(20):
        close = base + (i * 0.0010)
        rows.append(
            {
                "time": pd.Timestamp("2026-01-01", tz="UTC") + pd.Timedelta(minutes=15 * i),
                "open": close - 0.0005,
                "high": close + 0.0007,
                "low": close - 0.0007,
                "close": close,
                "tick_volume": 100 + i,
            }
        )
    return pd.DataFrame(rows)


def _patch_common(monkeypatch, threshold: int) -> None:
    monkeypatch.setattr(
        sg.config,
        "load",
        lambda: {
            "strategy": {
                "score_threshold": threshold,
                "sell_signals_enabled": False,
                "mtf_enabled": True,
                "atr_window": 14,
            }
        },
    )
    monkeypatch.setattr(sg, "identify_swings", lambda _df: [])
    monkeypatch.setattr(sg, "detect_structure", lambda _df, _sw: {"state": "bullish"})
    monkeypatch.setattr(sg, "is_trading_allowed", lambda: True)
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
    monkeypatch.setattr(sg, "analyze_volatility", lambda _df: {"atr": 0.0010, "regime": "NORMAL"})
    monkeypatch.setattr(
        sg,
        "find_equal_levels",
        lambda _df, _sw: {"eqh": [], "eql": [{"indices": [10], "price": 1.0100}], "inducements": [], "tolerance": 0.0005},
    )
    monkeypatch.setattr(
        sg,
        "collect_sweep_candidates",
        lambda df, **_kwargs: {
            "counters": {},
            "rejected_reasons": {},
            "candidates": [
                {
                    "swept_level_price": float(df["low"].iat[-2]),
                    "sweep_idx": len(df) - 2,
                    "return_idx": len(df) - 1,
                    "source": "TEST",
                    "distance_to_level": 0.0,
                    "volume_confirmed": True,
                    "divergence": False,
                    "divergence_score": 0.0,
                    "price_ratio": 1.0,
                    "volume_ratio": 1.0,
                    "formed_idx": len(df) - 3,
                }
            ],
        },
    )
    monkeypatch.setattr(sg, "calculate_displacement_velocity", lambda _df, _idx, return_idx=None: {"displacement": False})
    monkeypatch.setattr(sg.gap_engine, "detect_fvg", lambda _df: [])
    monkeypatch.setattr(sg.gap_engine, "rank_fvgs", lambda _fvgs, liquidity_levels=None: [])
    monkeypatch.setattr(
        sg,
        "apply_contextual_scoring",
        lambda score, symbol, direction, **kwargs: {
            "allowed": True,
            "final_score": float(score),
            "sl_buffer_multiplier": 1.0,
        },
    )


def test_score_threshold_uses_config_value(monkeypatch):
    df = _mk_df()

    _patch_common(monkeypatch, threshold=61)
    blocked = sg.generate_signals("EURUSD", df)
    assert len(blocked) == 0

    _patch_common(monkeypatch, threshold=60)
    passed = sg.generate_signals("EURUSD", df)
    assert len(passed) >= 1


def test_no_hardcoded_60_threshold_in_signal_gate():
    src = inspect.getsource(sg.generate_signals)
    assert "score < 60" not in src
    assert "threshold 60" not in src
