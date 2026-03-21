import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.portfolio_risk import (
    PORTFOLIO_CORRELATION_GROUP_LIMIT,
    PORTFOLIO_CURRENCY_RISK_LIMIT,
    PORTFOLIO_RISK_OK,
    PORTFOLIO_SYMBOL_RISK_LIMIT,
    PORTFOLIO_TOTAL_RISK_LIMIT,
    evaluate_portfolio_risk,
)


def test_portfolio_risk_disabled_allows():
    ok, reason, ctx = evaluate_portfolio_risk(
        candidate_symbol="EURUSD",
        candidate_direction="BUY",
        candidate_risk_percent=1.0,
        open_positions=[{"symbol": "GBPUSD", "type": "BUY", "risk_percent": 1.0}],
        pending_orders=[],
        risk_cfg={"portfolio_risk_enabled": False},
    )
    assert ok is True
    assert reason == PORTFOLIO_RISK_OK
    assert ctx.get("enabled") is False


def test_total_open_risk_limit_blocks():
    ok, reason, ctx = evaluate_portfolio_risk(
        candidate_symbol="USDJPY",
        candidate_direction="BUY",
        candidate_risk_percent=1.0,
        open_positions=[{"symbol": "EURUSD", "type": "BUY", "risk_percent": 1.5}],
        pending_orders=[{"symbol": "AUDUSD", "side": "BUY", "risk_percent": 1.0}],
        risk_cfg={
            "portfolio_risk_enabled": True,
            "max_total_open_risk_pct": 3.0,
        },
    )
    assert ok is False
    assert reason == PORTFOLIO_TOTAL_RISK_LIMIT
    assert float(ctx.get("projected_total_open_risk_pct", 0.0)) > 3.0


def test_symbol_open_risk_limit_blocks():
    ok, reason, ctx = evaluate_portfolio_risk(
        candidate_symbol="EURUSD",
        candidate_direction="SELL",
        candidate_risk_percent=1.0,
        open_positions=[{"symbol": "EURUSD", "type": "BUY", "risk_percent": 1.0}],
        pending_orders=[],
        risk_cfg={
            "portfolio_risk_enabled": True,
            "max_symbol_open_risk_pct": 1.5,
        },
    )
    assert ok is False
    assert reason == PORTFOLIO_SYMBOL_RISK_LIMIT
    assert ctx.get("symbol") == "EURUSD"


def test_currency_exposure_limit_blocks():
    # Existing BUY EURUSD => USD short exposure -1R.
    # Candidate BUY GBPUSD adds another USD short exposure -1R (projected -2R).
    ok, reason, ctx = evaluate_portfolio_risk(
        candidate_symbol="GBPUSD",
        candidate_direction="BUY",
        candidate_risk_percent=1.0,
        open_positions=[{"symbol": "EURUSD", "type": "BUY", "risk_percent": 1.0}],
        pending_orders=[],
        risk_cfg={
            "portfolio_risk_enabled": True,
            "currency_exposure_enabled": True,
            "max_currency_open_risk_pct": 1.5,
            "currency_exposure_allowlist": ["USD"],
        },
    )
    assert ok is False
    assert reason == PORTFOLIO_CURRENCY_RISK_LIMIT
    assert ctx.get("currency") == "USD"


def test_correlation_group_limit_blocks():
    ok, reason, ctx = evaluate_portfolio_risk(
        candidate_symbol="GBPUSD",
        candidate_direction="BUY",
        candidate_risk_percent=1.0,
        open_positions=[{"symbol": "EURUSD", "type": "BUY", "risk_percent": 1.0}],
        pending_orders=[],
        risk_cfg={
            "portfolio_risk_enabled": True,
            "correlation_guard_enabled": True,
            "correlation_max_open_per_group": 1,
            "correlation_groups": {
                "USD_QUOTE": {
                    "symbols": ["EURUSD", "GBPUSD", "AUDUSD"],
                    "max_open": 1,
                }
            },
        },
    )
    assert ok is False
    assert reason == PORTFOLIO_CORRELATION_GROUP_LIMIT
    assert ctx.get("group") == "USD_QUOTE"


def test_correlation_group_ignores_repeated_positions_on_same_symbol():
    ok, reason, ctx = evaluate_portfolio_risk(
        candidate_symbol="USDJPY",
        candidate_direction="SELL",
        candidate_risk_percent=0.5,
        open_positions=[{"symbol": "USDJPY", "type": "SELL", "risk_percent": 0.5}],
        pending_orders=[],
        risk_cfg={
            "portfolio_risk_enabled": True,
            "correlation_guard_enabled": True,
            "correlation_max_open_per_group": 1,
            "correlation_groups": {
                "USD_BASE": {
                    "symbols": ["USDJPY", "USDCHF", "USDCAD"],
                    "max_open": 1,
                }
            },
        },
    )
    assert ok is True
    assert reason == PORTFOLIO_RISK_OK
    assert float(ctx.get("projected_total_open_risk_pct", 0.0)) == 1.0
