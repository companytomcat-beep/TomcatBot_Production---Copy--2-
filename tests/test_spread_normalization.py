import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.order_validation import (
    SPREAD_TOO_HIGH,
    resolve_max_spread_points,
    spread_price_to_points,
    validate_levels,
)


def test_spread_points_scaling_sanity_fx_vs_xau():
    # 2 pips on EURUSD (0.00020) with point=0.00001 => 20 points.
    eur_points = spread_price_to_points(0.00020, point=0.00001)
    # 0.20 on XAUUSD with point=0.01 => 20 points.
    xau_points = spread_price_to_points(0.20, point=0.01)
    assert eur_points == 20.0
    assert xau_points == 20.0


def test_resolve_max_spread_points_supports_symbol_override_and_pips():
    risk_cfg = {
        "max_spread_points": 40,
        "max_spread_points_by_symbol": {"XAUUSD": 70},
        "max_spread_pips": 3.0,
        "max_spread_pips_by_symbol": {"GBPUSD": 2.0},
    }
    # Symbol override in points must win.
    assert resolve_max_spread_points("XAUUSD", risk_cfg, point=0.01) == 70.0
    # GBPUSD override in pips: 2.0 pips with point=0.00001 => 20 points.
    assert resolve_max_spread_points("GBPUSD", risk_cfg, point=0.00001) == 20.0
    # No override falls back to global points.
    assert resolve_max_spread_points("EURUSD", risk_cfg, point=0.00001) == 40.0


def test_validate_levels_uses_normalized_spread_points():
    common = dict(
        symbol="EURUSD",
        direction="BUY",
        entry_price=1.1000,
        sl=1.0990,
        tp=1.1015,
        tick_size=0.0001,
        min_stop_distance=0.0002,
        freeze_level=0.0,
    )
    ok, reason, _, _ = validate_levels(
        **common,
        spread_points=18.0,
        max_spread_points=25.0,
    )
    assert ok is True
    assert reason == "OK"

    ok, reason, _, _ = validate_levels(
        **common,
        spread_points=30.0,
        max_spread_points=25.0,
    )
    assert ok is False
    assert reason == SPREAD_TOO_HIGH
