"""MT5 historical data loading for backtests."""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import MetaTrader5 as mt5
import pandas as pd

from core.exception_hygiene import record_exception
from core.mtf_utils import (
    attach_trend_state,
    compute_entry_structure_df,
    compute_required_mtf_bar_counts,
    compute_unified_timeframe_requirements,
)
from data_layers.market_fetcher import ensure_volume
from backtest.engine.metrics import _build_entry_runtime_metrics

TIMEFRAME_MAP = {
    "M15": mt5.TIMEFRAME_M15,
    "H1": mt5.TIMEFRAME_H1,
    "H4": mt5.TIMEFRAME_H4,
    "D1": mt5.TIMEFRAME_D1,
}

def _fetch_symbol_info(symbol: str) -> Dict[str, Any]:
    info = mt5.symbol_info(symbol)
    if info is None:
        return {
            "volume_min": None,
            "volume_step": None,
            "volume_max": None,
            "digits": None,
            "contract_size": None,
            "tick_value": None,
            "tick_size": None,
            "point": None,
            "spread_points": None,
            "spread_price": None,
            "stops_level_points": None,
            "freeze_level_points": None,
            "stops_level_price": None,
            "freeze_level_price": None,
            "spread_source": "missing",
        }
    contract = getattr(info, "trade_contract_size", None) or getattr(info, "contract_size", None)
    point = getattr(info, "point", None)
    tick_value = getattr(info, "trade_tick_value", None)
    if tick_value is None and contract is not None and point is not None:
        try:
            tick_value = float(contract) * float(point)
        except Exception:
            tick_value = None
    tick_size = getattr(info, "trade_tick_size", None) or getattr(info, "tick_size", None) or point
    spread_points = getattr(info, "spread", None)
    stops_level_points = getattr(info, "trade_stops_level", None) or getattr(info, "stops_level", None)
    freeze_level_points = getattr(info, "trade_freeze_level", None) or getattr(info, "freeze_level", None)
    try:
        spread_price = float(spread_points) * float(point) if spread_points is not None and point is not None else None
    except Exception:
        spread_price = None
    try:
        stops_level_price = float(stops_level_points) * float(point) if stops_level_points is not None and point is not None else None
    except Exception:
        stops_level_price = None
    try:
        freeze_level_price = float(freeze_level_points) * float(point) if freeze_level_points is not None and point is not None else None
    except Exception:
        freeze_level_price = None

    return {
        "volume_min": getattr(info, "volume_min", None) or getattr(info, "lot_min", None),
        "volume_step": getattr(info, "volume_step", None) or getattr(info, "lot_step", None),
        "volume_max": getattr(info, "volume_max", None) or getattr(info, "lot_max", None),
        "digits": getattr(info, "digits", None),
        "contract_size": float(contract) if contract is not None else None,
        "tick_value": float(tick_value) if tick_value is not None else None,
        "tick_size": float(tick_size) if tick_size is not None else None,
        "point": float(point) if point is not None else None,
        "spread_points": float(spread_points) if spread_points is not None else None,
        "spread_price": float(spread_price) if spread_price is not None else None,
        "stops_level_points": float(stops_level_points) if stops_level_points is not None else None,
        "freeze_level_points": float(freeze_level_points) if freeze_level_points is not None else None,
        "stops_level_price": float(stops_level_price) if stops_level_price is not None else None,
        "freeze_level_price": float(freeze_level_price) if freeze_level_price is not None else None,
        "spread_source": "live_snapshot",
    }


def _fetch_historical_data(
    symbols: List[str],
    timeframe: str,
    start_utc: datetime,
    end_utc: datetime,
    output_data_dir: str,
) -> Tuple[Dict[str, pd.DataFrame], Dict[str, Dict[str, Any]]]:
    tf_const = TIMEFRAME_MAP[timeframe]
    data: Dict[str, pd.DataFrame] = {}
    sym_info: Dict[str, Dict[str, Any]] = {}
    os.makedirs(output_data_dir, exist_ok=True)

    for symbol in symbols:
        try:
            try:
                mt5.symbol_select(symbol, True)
            except Exception:
                record_exception(
                    "backtest.run_backtest._fetch_historical_data",
                    operation="symbol_select",
                    logger=logging.getLogger(__name__),
                    symbol=symbol,
                    timeframe=timeframe,
                    recoverable=True,
                )
            rates = mt5.copy_rates_range(symbol, tf_const, start_utc, end_utc)
            if rates is None or len(rates) == 0:
                logging.warning("No rates for %s in selected range", symbol)
                continue
            df = pd.DataFrame(rates)
            if df.empty:
                continue
            df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
            df = df.sort_values("time").drop_duplicates(subset=["time"]).reset_index(drop=True)
            df = ensure_volume(df, symbol=symbol, engine=None)
            req_cols = ["time", "open", "high", "low", "close", "tick_volume"]
            if "volume" in df.columns:
                req_cols.append("volume")
            df = df[req_cols]
            data[symbol] = df
            sym_info[symbol] = _fetch_symbol_info(symbol)

            out_csv = os.path.join(output_data_dir, f"{symbol}_{timeframe}.csv")
            df.to_csv(out_csv, index=False)
            logging.info("Fetched %s bars for %s (%s)", len(df), symbol, timeframe)
        except Exception:
            record_exception(
                "backtest.run_backtest._fetch_historical_data",
                operation="fetch_symbol_history",
                logger=logging.getLogger(__name__),
                symbol=symbol,
                timeframe=timeframe,
                recoverable=True,
            )
    return data, sym_info


def _timeframe_to_minutes(timeframe: str) -> int:
    tf = str(timeframe or "").strip().upper()
    return {
        "M1": 1,
        "M5": 5,
        "M15": 15,
        "M30": 30,
        "H1": 60,
        "H4": 240,
        "D1": 1440,
    }.get(tf, 15)


def _prefetch_start(start_utc: datetime, timeframe: str, required_bars: int) -> datetime:
    bars = max(0, int(required_bars))
    if bars <= 0:
        return start_utc
    tf_minutes = max(1, _timeframe_to_minutes(timeframe))
    delta = timedelta(minutes=(bars * tf_minutes))
    return start_utc - delta


def _build_symbol_frames(
    symbols: List[str],
    tf_cfg: Dict[str, Any],
    start_utc: datetime,
    end_utc: datetime,
    output_data_dir: str,
    full_cfg: Optional[Dict[str, Any]] = None,
) -> Tuple[
    Dict[str, Dict[str, Any]],
    Dict[str, Dict[str, Any]],
    str,
    Dict[str, Dict[str, pd.DataFrame]],
    Dict[str, int],
]:
    """Fetch symbol data for the effective multi-timeframe contract.

    Returns:
      - symbol_frames: {symbol: {"df_entry","df_trend","df_confirm","entry_tf","trend_tf","confirm_tf"}}
      - symbol_info: per-symbol broker metadata
      - primary_timeframe: timeframe used for entry processing/timeline
      - shared_tf_data: {timeframe: {symbol: dataframe}}
      - unified_tf_requirements: resolved bars requested per timeframe
    """
    trend_tf = str(tf_cfg.get("trend_tf") or "H4").upper()
    confirm_tf = str(tf_cfg.get("confirm_tf") or "H1").upper()
    confirm_enabled = bool(tf_cfg.get("confirm_tf_enabled", False))
    entry_tf = str(tf_cfg.get("entry_tf") or "M15").upper()
    bars_required = compute_required_mtf_bar_counts(full_cfg or {})
    unified_tf_requirements = compute_unified_timeframe_requirements(full_cfg or {})

    tf_data: Dict[str, Dict[str, pd.DataFrame]] = {}
    merged_info: Dict[str, Dict[str, Any]] = {}
    unique_timeframes: List[str] = list(dict.fromkeys([str(tf).upper() for tf in unified_tf_requirements.keys()]))
    if not unique_timeframes:
        unique_timeframes = list(dict.fromkeys([trend_tf, entry_tf] + ([confirm_tf] if confirm_enabled else [])))
        unified_tf_requirements = {
            trend_tf: int(bars_required.get("trend", 0) or 0),
            entry_tf: int(bars_required.get("entry", 0) or 0),
        }
        if confirm_enabled:
            unified_tf_requirements[confirm_tf] = int(bars_required.get("confirm", 0) or 0)

    for tf in unique_timeframes:
        required_for_tf = int(unified_tf_requirements.get(tf, 0) or 0)
        prefetch_start = _prefetch_start(start_utc, tf, required_for_tf)
        data_map, sym_info = _fetch_historical_data(
            symbols=symbols,
            timeframe=tf,
            start_utc=prefetch_start,
            end_utc=end_utc,
            output_data_dir=output_data_dir,
        )
        tf_data[tf] = data_map
        for symbol, info in sym_info.items():
            if symbol not in merged_info:
                merged_info[symbol] = info

    symbol_frames = {}
    for symbol in symbols:
        df_trend = tf_data.get(trend_tf, {}).get(symbol)
        df_entry = tf_data.get(entry_tf, {}).get(symbol)
        if df_trend is None or df_trend.empty or df_entry is None or df_entry.empty:
            continue
        df_confirm = None
        if confirm_enabled:
            df_confirm = tf_data.get(confirm_tf, {}).get(symbol)
            if df_confirm is None or df_confirm.empty:
                continue
        # MTF mapping: entry structure confirmation + trend alignment.
        df_entry_aligned = compute_entry_structure_df(df_entry)
        df_entry_aligned = attach_trend_state(
            df_entry_aligned,
            df_trend,
            df_confirm=df_confirm,
            confirm_tf_enabled=confirm_enabled,
        )
        df_entry_aligned = ensure_volume(df_entry_aligned, symbol=symbol, engine=None)
        symbol_frames[symbol] = {
            "trend_tf": trend_tf,
            "confirm_tf": confirm_tf,
            "confirm_tf_enabled": confirm_enabled,
            "entry_tf": entry_tf,
            "df_trend": df_trend,
            "df_confirm": df_confirm,
            "df_entry": df_entry_aligned,
            "bars_required": bars_required,
            "runtime_metrics": _build_entry_runtime_metrics(df_entry_aligned),
        }

    return symbol_frames, merged_info, entry_tf, tf_data, unified_tf_requirements
