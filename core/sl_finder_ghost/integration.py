"""Feature-flagged observer integration for Ghost v4.0."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import pandas as pd

from .engine import compute_sl_package
from .models import Candle, GhostSLResult
from .telemetry import build_summary, dump_ghost_result


def _cfg(cfg: Dict[str, Any]) -> Dict[str, Any]:
    src = cfg.get("ghost_sl", {}) if isinstance(cfg, dict) else {}
    if not isinstance(src, dict):
        src = {}
    tick_size = src.get("tick_size")
    return {
        "enabled": bool(src.get("enabled", False)),
        "tick_size": None if tick_size is None else float(tick_size),
        "dump_json": bool(src.get("dump_json", False)),
        "dump_path": str(src.get("dump_path", "backtest/output")),
        "exclude_last_candle": bool(src.get("exclude_last_candle", True)),
        "recommended_candles": max(20, int(src.get("recommended_candles", 120))),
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
        return []
    cols = ["time", "open", "high", "low", "close", vol_col]
    for c in cols:
        if c not in tmp.columns:
            return []

    tmp = tmp[cols].dropna(subset=cols).sort_values("time").drop_duplicates(subset=["time"]).reset_index(drop=True)
    out: list[Candle] = []
    for _, row in tmp.iterrows():
        out.append(
            Candle(
                timestamp=int(pd.Timestamp(row["time"]).timestamp()),
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row[vol_col]),
            )
        )
    return out


def fetch_engine_frames(engine: Any, symbol: str, *, count: int) -> Dict[str, pd.DataFrame]:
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


def run_ghost_observer(
    *,
    symbol: str,
    h4_df: Optional[pd.DataFrame],
    h1_df: Optional[pd.DataFrame],
    m15_df: Optional[pd.DataFrame],
    cfg: Dict[str, Any],
    logger: Optional[logging.Logger] = None,
) -> Optional[GhostSLResult]:
    gcfg = _cfg(cfg)
    if not gcfg["enabled"]:
        return None

    lg = logger or logging.getLogger(__name__)
    tick_size = gcfg.get("tick_size")
    if tick_size is None or float(tick_size) <= 0:
        lg.warning("[GHOST] symbol=%s skipped: ghost_sl.tick_size is missing/invalid", symbol)
        return None

    h4 = df_to_candles(h4_df)
    h1 = df_to_candles(h1_df)
    m15 = df_to_candles(m15_df)
    if not h4 or not h1 or not m15:
        lg.warning("[GHOST] symbol=%s skipped: missing H4/H1/M15 data", symbol)
        return None

    entry = float(m15[-1].close)
    result = compute_sl_package(
        h4=h4,
        h1=h1,
        m15=m15,
        entry=entry,
        tick_size=float(tick_size),
        exclude_last_candle=bool(gcfg["exclude_last_candle"]),
    )

    lg.info("%s", build_summary(symbol, result))
    if bool(gcfg["dump_json"]):
        path = dump_ghost_result(result, base_path=str(gcfg["dump_path"]), symbol=str(symbol))
        if path:
            lg.debug("[GHOST] dump_json path=%s", path)
    return result
