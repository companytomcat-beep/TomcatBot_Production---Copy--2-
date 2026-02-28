import json
from argparse import Namespace
from types import SimpleNamespace

import pandas as pd

import core.economic_calendar as ec
import backtest.run_backtest as rb


def test_evaluate_news_filter_disabled_skips_cache_and_fetch(monkeypatch):
    calls = {"n": 0}

    def _spy_cached_news(*_args, **_kwargs):
        calls["n"] += 1
        return {"events": [], "unavailable": False}

    monkeypatch.setattr(ec, "_get_cached_news", _spy_cached_news)
    out = ec.evaluate_news_filter(
        symbol="EURUSD",
        window_minutes=30,
        enabled=False,
        fail_mode="BLOCK",
    )
    assert calls["n"] == 0
    assert out["blocked"] is False
    assert out["unavailable"] is False
    assert str(out["reason"]) == "NEWS_FILTER_DISABLED"


def test_backtest_disable_news_filter_forces_disabled_counters(monkeypatch, tmp_path):
    cfg = {
        "mt5": {},
        "risk": {
            "risk_percent": 1.0,
            "max_open_trades": 5,
            "max_lot_cap": 1.0,
            "max_spread": 0.0,
            "min_stop_points": 10,
            "min_volume_policy": "REJECT",
            "max_risk_multiplier_when_rounding": 1.2,
        },
        "symbols": ["EURUSD"],
        "strategy": {
            "mtf_enabled": True,
            "trend_tf": "H4",
            "entry_tf": "M15",
            "confirm_tf": "H1",
            "confirm_tf_enabled": False,
            "sell_signals_enabled": False,
            "news_filter_enabled": True,  # should be forced OFF by backtest toggle
            "news_filter_fail_mode": "BLOCK",
            "news_filter_window_minutes": 30,
            "backtest_disable_news_filter": True,
        },
        "execution": {
            "be_enabled": False,
            "trailing_enabled": False,
            "dry_run_orders": True,
        },
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": True},
        },
    }

    monkeypatch.setattr(rb.config_loader.config, "load", lambda path=None: cfg)
    monkeypatch.setattr(rb, "_resolve_mt5_credentials", lambda *_args, **_kwargs: ("1", "x", "srv"))
    monkeypatch.setattr(rb.mt5, "initialize", lambda **_kwargs: True)
    monkeypatch.setattr(rb.mt5, "shutdown", lambda: True)
    monkeypatch.setattr(rb.mt5, "account_info", lambda: SimpleNamespace(balance=10000.0))

    def _fake_frames(**_kwargs):
        times = pd.date_range("2026-01-01T00:00:00Z", periods=60, freq="15min", tz="UTC")
        df = pd.DataFrame(
            {
                "time": times,
                "open": [1.1] * len(times),
                "high": [1.1004] * len(times),
                "low": [1.0996] * len(times),
                "close": [1.1] * len(times),
                "tick_volume": [100] * len(times),
                "trend_state": ["NEUTRAL"] * len(times),
                "entry_structure_state": ["NEUTRAL"] * len(times),
                "entry_structure_event_type": ["NONE"] * len(times),
                "entry_structure_event_direction": ["NEUTRAL"] * len(times),
            }
        )
        frames = {
            "EURUSD": {
                "mtf_enabled": True,
                "trend_tf": "H4",
                "confirm_tf": "H1",
                "confirm_tf_enabled": False,
                "entry_tf": "M15",
                "df_trend": df.copy(),
                "df_confirm": None,
                "df_entry": df.copy(),
            }
        }
        sym_info = {
            "EURUSD": {
                "volume_min": 0.01,
                "volume_step": 0.01,
                "volume_max": 10.0,
                "tick_value": 1.0,
                "tick_size": 0.0001,
                "point": 0.0001,
            }
        }
        return frames, sym_info, "M15"

    monkeypatch.setattr(rb, "_build_symbol_frames", _fake_frames)

    def _fake_generate_runtime_signals(**_kwargs):
        cfg_now = rb.config_loader.config.load()
        assert cfg_now.get("strategy", {}).get("news_filter_enabled", True) is False
        rb.signal_generator_mod.LAST_NEWS_FILTER_STATUS = {
            "symbol": "EURUSD",
            "blocked": False,
            "unavailable": False,
            "reason": "NEWS_FILTER_DISABLED",
            "enabled": False,
            "cache_hit": False,
            "cache_miss": False,
            "fetch_failure": False,
        }
        rb.signal_generator_mod.LAST_SWEEP_DIAGNOSTICS = {}
        rb.signal_generator_mod.LAST_DXY_CONTEXT_DIAGNOSTICS = {}
        rb.signal_generator_mod.LAST_LIQUIDITY_FALLBACK_DIAGNOSTICS = {}
        return [], None

    monkeypatch.setattr(rb, "generate_runtime_signals", _fake_generate_runtime_signals)

    args = Namespace(
        months=1,
        timeframe=None,
        symbols="EURUSD",
        initial_balance=10000.0,
        output_dir=str(tmp_path),
        log_level="ERROR",
    )
    res = rb.run_backtest(args)
    report = json.loads(open(res["report_path"], "r", encoding="utf-8").read())

    assert int(report.get("news_filter_disabled_count", 0)) > 0
    assert int(report.get("news_filter_blocks_count", 0)) == 0
    assert int(report.get("news_filter_unavailable_count", 0)) == 0
    assert int(report.get("news_cache_hits", 0)) == 0
    assert int(report.get("news_cache_misses", 0)) == 0
    assert int(report.get("news_fetch_failures", 0)) == 0


def test_backtest_days_range_allows_months_none(monkeypatch, tmp_path):
    cfg = {
        "mt5": {},
        "risk": {
            "risk_percent": 1.0,
            "max_open_trades": 5,
            "max_lot_cap": 1.0,
            "max_spread": 0.0,
            "min_stop_points": 10,
            "min_volume_policy": "REJECT",
            "max_risk_multiplier_when_rounding": 1.2,
        },
        "symbols": ["EURUSD"],
        "strategy": {
            "mtf_enabled": True,
            "trend_tf": "H4",
            "entry_tf": "M15",
            "confirm_tf": "H1",
            "confirm_tf_enabled": False,
            "sell_signals_enabled": False,
            "news_filter_enabled": False,
            "news_filter_fail_mode": "ALLOW",
            "news_filter_window_minutes": 30,
            "backtest_disable_news_filter": True,
        },
        "execution": {
            "be_enabled": False,
            "trailing_enabled": False,
            "dry_run_orders": True,
        },
        "strategy_blueprint": {
            "enabled": True,
            "shadow_mode": False,
            "dump_json": False,
        },
        "modules": {
            "itee": {"enabled": True},
            "avandra": {"enabled": True},
            "ghost_sl": {"enabled": True},
            "wall_hunter": {"enabled": True},
        },
    }

    monkeypatch.setattr(rb.config_loader.config, "load", lambda path=None: cfg)
    monkeypatch.setattr(rb, "_resolve_mt5_credentials", lambda *_args, **_kwargs: ("1", "x", "srv"))
    monkeypatch.setattr(rb.mt5, "initialize", lambda **_kwargs: True)
    monkeypatch.setattr(rb.mt5, "shutdown", lambda: True)
    monkeypatch.setattr(rb.mt5, "account_info", lambda: SimpleNamespace(balance=10000.0))

    def _fake_frames(**_kwargs):
        times = pd.date_range("2026-01-01T00:00:00Z", periods=60, freq="15min", tz="UTC")
        df = pd.DataFrame(
            {
                "time": times,
                "open": [1.1] * len(times),
                "high": [1.1004] * len(times),
                "low": [1.0996] * len(times),
                "close": [1.1] * len(times),
                "tick_volume": [100] * len(times),
                "trend_state": ["NEUTRAL"] * len(times),
                "entry_structure_state": ["NEUTRAL"] * len(times),
                "entry_structure_event_type": ["NONE"] * len(times),
                "entry_structure_event_direction": ["NEUTRAL"] * len(times),
            }
        )
        return (
            {
                "EURUSD": {
                    "mtf_enabled": True,
                    "trend_tf": "H4",
                    "confirm_tf": "H1",
                    "confirm_tf_enabled": False,
                    "entry_tf": "M15",
                    "df_trend": df.copy(),
                    "df_confirm": None,
                    "df_entry": df.copy(),
                }
            },
            {
                "EURUSD": {
                    "volume_min": 0.01,
                    "volume_step": 0.01,
                    "volume_max": 10.0,
                    "tick_value": 1.0,
                    "tick_size": 0.0001,
                    "point": 0.0001,
                }
            },
            "M15",
        )

    monkeypatch.setattr(rb, "_build_symbol_frames", _fake_frames)
    monkeypatch.setattr(rb, "generate_runtime_signals", lambda **_kwargs: ([], None))

    args = Namespace(
        months=None,
        days=1,
        timeframe=None,
        symbols="EURUSD",
        initial_balance=10000.0,
        output_dir=str(tmp_path),
        progress_file="",
        run_id="days_range_smoke",
        log_level="ERROR",
        oos_ratio=None,
        walk_forward_folds=None,
        collision_policy=None,
        config_path="",
    )

    res = rb.run_backtest(args)
    report = json.loads(open(res["report_path"], "r", encoding="utf-8").read())

    assert report["run_metadata"]["days"] == 1
    assert report["run_metadata"]["months"] == 0
