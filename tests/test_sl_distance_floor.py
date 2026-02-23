import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from signal_layers.signal_generator import _build_buy_levels, _build_sell_levels


def _tiny_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "open": [1.0000, 1.0002, 1.0004],
            "high": [1.0003, 1.0005, 1.0007],
            "low": [0.9998, 1.0000, 1.0002],
            "close": [1.0002, 1.0004, 1.0006],
        }
    )


def test_buy_levels_apply_min_risk_floor():
    df = _tiny_df()
    entry = 1.0006
    levels = _build_buy_levels(
        df=df,
        entry=entry,
        level_price=1.0004,
        formed_idx=None,
        sweep_idx=2,
        sl_multiplier=1.0,
        atr_value=0.0,
        sl_atr_buffer_mult=0.0,
        rr_target=2.0,
        min_risk_distance=0.0010,
    )
    assert levels is not None
    sl, tp = levels
    assert abs((entry - sl) - 0.0010) < 1e-12
    assert abs(tp - (entry + (0.0010 * 2.0))) < 1e-12


def test_sell_levels_apply_min_risk_floor():
    df = _tiny_df()
    entry = 1.0006
    levels = _build_sell_levels(
        df=df,
        entry=entry,
        level_price=1.0007,
        formed_idx=None,
        sweep_idx=2,
        sl_multiplier=1.0,
        atr_value=0.0,
        sl_atr_buffer_mult=0.0,
        rr_target=2.0,
        min_risk_distance=0.0012,
    )
    assert levels is not None
    sl, tp = levels
    assert abs((sl - entry) - 0.0012) < 1e-12
    assert abs(tp - (entry - (0.0012 * 2.0))) < 1e-12


def test_buy_anchor_distance_guard_blocks_far_liquidity_anchor():
    df = pd.DataFrame(
        {
            "open": [1.0000, 1.0005, 1.0100],
            "high": [1.0008, 1.0010, 1.0110],
            "low": [0.9998, 0.9800, 0.9900],
            "close": [1.0004, 1.0008, 1.0105],
        }
    )
    levels = _build_buy_levels(
        df=df,
        entry=1.0100,
        level_price=0.9900,
        formed_idx=None,
        sweep_idx=2,
        sl_multiplier=1.0,
        atr_value=0.0,
        sl_atr_buffer_mult=0.0,
        rr_target=2.0,
        liquidity_anchor_enabled=True,
        liquidity_anchor_lookback_bars=10,
        liquidity_cluster_tolerance=0.0,
        max_anchor_distance=0.0050,
        min_risk_distance=0.0,
    )
    assert levels is not None
    sl, tp = levels
    assert abs(sl - 0.9900) < 1e-12
    assert abs(tp - (1.0100 + ((1.0100 - 0.9900) * 2.0))) < 1e-12


def test_sell_anchor_distance_guard_blocks_far_liquidity_anchor():
    df = pd.DataFrame(
        {
            "open": [1.0300, 1.0310, 1.0200],
            "high": [1.0320, 1.0400, 1.0300],
            "low": [1.0290, 1.0300, 1.0190],
            "close": [1.0310, 1.0350, 1.0205],
        }
    )
    levels = _build_sell_levels(
        df=df,
        entry=1.0200,
        level_price=1.0300,
        formed_idx=None,
        sweep_idx=2,
        sl_multiplier=1.0,
        atr_value=0.0,
        sl_atr_buffer_mult=0.0,
        rr_target=2.0,
        liquidity_anchor_enabled=True,
        liquidity_anchor_lookback_bars=10,
        liquidity_cluster_tolerance=0.0,
        max_anchor_distance=0.0050,
        min_risk_distance=0.0,
    )
    assert levels is not None
    sl, tp = levels
    assert abs(sl - 1.0300) < 1e-12
    assert abs(tp - (1.0200 - ((1.0300 - 1.0200) * 2.0))) < 1e-12


def test_buy_anchor_uses_levels_after_formation_index():
    df = pd.DataFrame(
        {
            "open": [1.0000, 1.0002, 1.0004, 1.0100],
            "high": [1.0002, 1.0004, 1.0006, 1.0108],
            "low": [0.9700, 0.9995, 0.9990, 0.9985],
            "close": [1.0001, 1.0003, 1.0005, 1.0104],
        }
    )
    levels = _build_buy_levels(
        df=df,
        entry=1.0100,
        level_price=0.9990,
        formed_idx=2,
        sweep_idx=3,
        sl_multiplier=1.0,
        atr_value=0.0,
        sl_atr_buffer_mult=0.0,
        rr_target=2.0,
        liquidity_anchor_enabled=True,
        liquidity_anchor_lookback_bars=10,
        liquidity_cluster_tolerance=0.0,
        max_anchor_distance=0.0,
        min_risk_distance=0.0,
    )
    assert levels is not None
    sl, _ = levels
    assert abs(sl - 0.9985) < 1e-12


def test_sell_anchor_uses_levels_after_formation_index():
    df = pd.DataFrame(
        {
            "open": [1.0300, 1.0298, 1.0296, 1.0200],
            "high": [1.0800, 1.0305, 1.0310, 1.0320],
            "low": [1.0290, 1.0288, 1.0286, 1.0192],
            "close": [1.0299, 1.0297, 1.0295, 1.0205],
        }
    )
    levels = _build_sell_levels(
        df=df,
        entry=1.0200,
        level_price=1.0310,
        formed_idx=2,
        sweep_idx=3,
        sl_multiplier=1.0,
        atr_value=0.0,
        sl_atr_buffer_mult=0.0,
        rr_target=2.0,
        liquidity_anchor_enabled=True,
        liquidity_anchor_lookback_bars=10,
        liquidity_cluster_tolerance=0.0,
        max_anchor_distance=0.0,
        min_risk_distance=0.0,
    )
    assert levels is not None
    sl, _ = levels
    assert abs(sl - 1.0320) < 1e-12


def test_buy_sell_level_builders_are_symmetric_for_mirrored_levels():
    df = pd.DataFrame(
        {
            "open": [100.0, 100.0, 100.0],
            "high": [100.4, 101.0, 101.2],
            "low": [99.6, 99.0, 98.8],
            "close": [100.1, 100.0, 100.2],
        }
    )
    rr = 2.0
    buy = _build_buy_levels(
        df=df,
        entry=100.0,
        level_price=99.0,
        formed_idx=1,
        sweep_idx=2,
        sl_multiplier=1.0,
        atr_value=0.0,
        sl_atr_buffer_mult=0.0,
        rr_target=rr,
        liquidity_anchor_enabled=False,
        min_risk_distance=0.0,
    )
    sell = _build_sell_levels(
        df=df,
        entry=100.0,
        level_price=101.0,
        formed_idx=1,
        sweep_idx=2,
        sl_multiplier=1.0,
        atr_value=0.0,
        sl_atr_buffer_mult=0.0,
        rr_target=rr,
        liquidity_anchor_enabled=False,
        min_risk_distance=0.0,
    )
    assert buy is not None and sell is not None
    buy_sl, buy_tp = buy
    sell_sl, sell_tp = sell
    buy_risk = 100.0 - buy_sl
    sell_risk = sell_sl - 100.0
    assert abs(buy_risk - sell_risk) < 1e-12
    assert abs((buy_tp - 100.0) - (buy_risk * rr)) < 1e-12
    assert abs((100.0 - sell_tp) - (sell_risk * rr)) < 1e-12
