"""Feature-flagged runtime integration helpers for ITEE."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import pandas as pd

from .engine import analyze_itee
from .models import Candle, ITEEResult
from .telemetry import build_summary, dump_itee_result


def _cfg(cfg: Dict[str, Any]) -> Dict[str, Any]:
    src = cfg.get("itee", {}) if isinstance(cfg, dict) else {}
    if not isinstance(src, dict):
        src = {}
    return {
        "enabled": bool(src.get("enabled", False)),
        "min_candles": max(10, int(src.get("min_candles", 200))),
        "recommended_candles": max(30, int(src.get("recommended_candles", 500))),
        "dump_json": bool(src.get("dump_json", False)),
        "dump_path": str(src.get("dump_path", "backtest/output")),
        "exclude_last_candle": bool(src.get("exclude_last_candle", True)),
        "analysis_window": max(10, int(src.get("analysis_window", 200))),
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
    cols = ["time", "open", "high", "low", "close", vol_col]
    for c in cols:
        if c not in tmp.columns:
            return []
    tmp = tmp[cols].dropna().sort_values("time").drop_duplicates(subset=["time"]).reset_index(drop=True)
    out: list[Candle] = []
    for _, row in tmp.iterrows():
        ts = int(pd.Timestamp(row["time"]).timestamp())
        out.append(
            Candle(
                timestamp=ts,
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row[vol_col]),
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
    for tf in ("D1", "H4", "H1"):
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


def run_itee_observer(
    *,
    symbol: str,
    d1_df: Optional[pd.DataFrame],
    h4_df: Optional[pd.DataFrame],
    h1_df: Optional[pd.DataFrame],
    cfg: Dict[str, Any],
    logger: Optional[logging.Logger] = None,
) -> Optional[ITEEResult]:
    itee_cfg = _cfg(cfg)
    if not itee_cfg["enabled"]:
        return None
    lg = logger or logging.getLogger(__name__)

    d1 = df_to_candles(d1_df)
    h4 = df_to_candles(h4_df)
    h1 = df_to_candles(h1_df)
    if not d1 or not h4 or not h1:
        lg.warning("[ITEE] symbol=%s skipped: missing D1/H4/H1 data", symbol)
        return None

    result = analyze_itee(
        d1,
        h4,
        h1,
        min_candles=int(itee_cfg["min_candles"]),
        exclude_last_candle=bool(itee_cfg["exclude_last_candle"]),
        analysis_window=int(itee_cfg["analysis_window"]),
    )
    lg.info("%s", build_summary(symbol, result))
    if bool(itee_cfg["dump_json"]):
        path = dump_itee_result(result, base_path=str(itee_cfg["dump_path"]), symbol=str(symbol))
        if path:
            lg.debug("[ITEE] dump_json path=%s", path)
    return result
