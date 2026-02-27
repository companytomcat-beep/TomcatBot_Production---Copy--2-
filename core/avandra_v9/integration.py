"""Feature-flagged runtime integration helpers for AVANDRA v9.1."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import pandas as pd

from .engine import analyze_avandra
from .models import AvandraResult, Candle
from .telemetry import build_summary, dump_avandra_result


def _cfg(cfg: Dict[str, Any]) -> Dict[str, Any]:
    src = cfg.get("avandra", {}) if isinstance(cfg, dict) else {}
    if not isinstance(src, dict):
        src = {}
    return {
        "enabled": bool(src.get("enabled", False)),
        "tehran_offset_minutes": int(src.get("tehran_offset_minutes", 210)),
        "dump_json": bool(src.get("dump_json", False)),
        "dump_path": str(src.get("dump_path", "backtest/output")),
        "require_delta": bool(src.get("require_delta", False)),
        "exclude_last_candle": bool(src.get("exclude_last_candle", True)),
        "recommended_candles": max(40, int(src.get("recommended_candles", 500))),
        "max_gap_intervals_h4": max(1, int(src.get("max_gap_intervals_h4", 1))),
        "max_gap_intervals_h1": max(1, int(src.get("max_gap_intervals_h1", 1))),
        "max_gap_intervals_m15": max(1, int(src.get("max_gap_intervals_m15", 1))),
    }


def is_enabled(cfg: Dict[str, Any]) -> bool:
    return bool(_cfg(cfg)["enabled"])


def df_to_candles(df: Optional[pd.DataFrame]) -> list[Candle]:
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return []
    tmp = df.copy()
    if "time" not in tmp.columns and isinstance(tmp.index, pd.DatetimeIndex):
        tmp = tmp.reset_index().rename(columns={tmp.columns[0]: "time"})
    if "time" not in tmp.columns:
        return []

    tmp["time"] = pd.to_datetime(tmp["time"], utc=True, errors="coerce")
    vol_col = "volume" if "volume" in tmp.columns else ("tick_volume" if "tick_volume" in tmp.columns else None)
    if vol_col is None:
        tmp["volume"] = 0.0
        vol_col = "volume"
    delta_col = None
    for cand in ("delta", "volume_delta", "delta_volume"):
        if cand in tmp.columns:
            delta_col = cand
            break

    cols = ["time", "open", "high", "low", "close", vol_col]
    if delta_col is not None:
        cols.append(delta_col)
    for c in cols:
        if c not in tmp.columns:
            return []

    tmp = tmp[cols].dropna(subset=["time", "open", "high", "low", "close", vol_col]).sort_values("time")
    tmp = tmp.drop_duplicates(subset=["time"]).reset_index(drop=True)
    out: list[Candle] = []
    for _, row in tmp.iterrows():
        ts = int(pd.Timestamp(row["time"]).timestamp())
        delta = None
        if delta_col is not None:
            try:
                delta = float(row[delta_col])
            except Exception:
                delta = None
        out.append(
            Candle(
                timestamp=ts,
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row[vol_col]),
                delta=delta,
            )
        )
    return out


def fetch_engine_frames(
    engine: Any,
    symbol: str,
    *,
    count: int,
) -> Dict[str, pd.DataFrame]:
    out: Dict[str, pd.DataFrame] = {}
    for tf in ("H4", "H1", "M15"):
        try:
            df = engine.fetch_symbol_data(symbol, tf, count=count, closed_only=False)
            if isinstance(df, pd.DataFrame):
                out[tf] = df
        except TypeError:
            df = engine.fetch_symbol_data(symbol, tf, count=count)
            if isinstance(df, pd.DataFrame):
                out[tf] = df
        except Exception:
            continue
    return out


def run_avandra_observer(
    *,
    symbol: str,
    h4_df: Optional[pd.DataFrame],
    h1_df: Optional[pd.DataFrame],
    m15_df: Optional[pd.DataFrame],
    cfg: Dict[str, Any],
    logger: Optional[logging.Logger] = None,
) -> Optional[AvandraResult]:
    acfg = _cfg(cfg)
    if not acfg["enabled"]:
        return None

    lg = logger or logging.getLogger(__name__)
    h4 = df_to_candles(h4_df)
    h1 = df_to_candles(h1_df)
    m15 = df_to_candles(m15_df)
    if not h4 or not h1 or not m15:
        lg.warning("[AVANDRA] symbol=%s skipped: missing H4/H1/M15 data", symbol)
        return None

    result = analyze_avandra(
        symbol,
        h4,
        h1,
        m15,
        tehran_offset_minutes=int(acfg["tehran_offset_minutes"]),
        require_delta=bool(acfg["require_delta"]),
        exclude_last_candle=bool(acfg["exclude_last_candle"]),
        max_gap_intervals_h4=int(acfg["max_gap_intervals_h4"]),
        max_gap_intervals_h1=int(acfg["max_gap_intervals_h1"]),
        max_gap_intervals_m15=int(acfg["max_gap_intervals_m15"]),
    )
    lg.info("%s", build_summary(symbol, result))
    if bool(acfg["dump_json"]):
        path = dump_avandra_result(result, base_path=str(acfg["dump_path"]), symbol=str(symbol))
        if path:
            lg.debug("[AVANDRA] dump_json path=%s", path)
    return result
