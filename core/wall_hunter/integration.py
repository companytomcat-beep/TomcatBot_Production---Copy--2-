"""Feature-flagged runtime integration helpers for Wall Hunter."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import pandas as pd

from .engine import analyze_4h_context
from .models import Candle, WallHunterResult
from .telemetry import build_summary, dump_wall_hunter_result


def _cfg(cfg: Dict[str, Any]) -> Dict[str, Any]:
    src = cfg.get("wall_hunter", {}) if isinstance(cfg, dict) else {}
    if not isinstance(src, dict):
        src = {}
    pip_size_by_symbol = src.get("pip_size_by_symbol", {})
    if not isinstance(pip_size_by_symbol, dict):
        pip_size_by_symbol = {}
    return {
        "enabled": bool(src.get("enabled", False)),
        "pip_size": src.get("pip_size"),
        "pip_size_by_symbol": dict(pip_size_by_symbol),
        "atr_mode": str(src.get("atr_mode", "TR")).upper(),
        "top_k_liquidity": max(1, int(src.get("top_k_liquidity", 10))),
        "pivot_range_min": float(src.get("pivot_range_min", 0.5)),
        "bos_buffer": float(src.get("bos_buffer", 0.1)),
        "fvg_merge_gap": float(src.get("fvg_merge_gap", 0.2)),
        "displacement_body_sum_lookahead": int(src.get("displacement_body_sum_lookahead", 3)),
        "displacement_body_sum_min": float(src.get("displacement_body_sum_min", 2.0)),
        "ob_body_ratio_min": float(src.get("ob_body_ratio_min", 0.25)),
        "volume_gate_mult": float(src.get("volume_gate_mult", 1.5)),
        "allow_equal_sweep": bool(src.get("allow_equal_sweep", False)),
        "dump_json": bool(src.get("dump_json", False)),
        "dump_path": str(src.get("dump_path", "backtest/output")),
        "recommended_candles": max(300, int(src.get("recommended_candles", 320))),
    }


def is_enabled(cfg: Dict[str, Any]) -> bool:
    return bool(_cfg(cfg)["enabled"])


def _resolve_pip_size(symbol: str, cfg: Dict[str, Any]) -> Optional[float]:
    wc = _cfg(cfg)
    by_symbol = wc.get("pip_size_by_symbol", {}) or {}
    if symbol in by_symbol:
        try:
            return float(by_symbol[symbol])
        except Exception:
            return None
    raw = wc.get("pip_size")
    if raw is None:
        return None
    try:
        return float(raw)
    except Exception:
        return None


def df_to_candles(df: Optional[pd.DataFrame]) -> list[Candle]:
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return []
    tmp = df.copy()
    if "time" not in tmp.columns and isinstance(tmp.index, pd.DatetimeIndex):
        tmp = tmp.reset_index().rename(columns={tmp.columns[0]: "time"})
    if "time" not in tmp.columns:
        return []
    vol_col = "volume" if "volume" in tmp.columns else ("tick_volume" if "tick_volume" in tmp.columns else None)
    if vol_col is None:
        return []
    cols = ["time", "open", "high", "low", "close", vol_col]
    for c in cols:
        if c not in tmp.columns:
            return []
    tmp["time"] = pd.to_datetime(tmp["time"], utc=True, errors="coerce")
    tmp = tmp[cols].dropna().sort_values("time").drop_duplicates(subset=["time"]).reset_index(drop=True)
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
    try:
        df = engine.fetch_symbol_data(symbol, "H4", count=count, closed_only=False)
        if isinstance(df, pd.DataFrame):
            out["H4"] = df
            return out
    except TypeError:
        df = engine.fetch_symbol_data(symbol, "H4", count=count)
        if isinstance(df, pd.DataFrame):
            out["H4"] = df
            return out
    except Exception:
        pass
    return out


def run_wall_hunter_observer(
    *,
    symbol: str,
    h4_df: Optional[pd.DataFrame],
    cfg: Dict[str, Any],
    logger: Optional[logging.Logger] = None,
) -> Optional[WallHunterResult]:
    wc = _cfg(cfg)
    if not wc["enabled"]:
        return None
    lg = logger or logging.getLogger(__name__)
    pip_size = _resolve_pip_size(symbol, cfg)
    if pip_size is None or float(pip_size) <= 0:
        lg.warning("[WALL_HUNTER] symbol=%s skipped: wall_hunter.pip_size is missing/invalid", symbol)
        return None
    h4 = df_to_candles(h4_df)
    if len(h4) < 20:
        lg.warning("[WALL_HUNTER] symbol=%s skipped: missing H4 data", symbol)
        return None
    result = analyze_4h_context(
        h4,
        symbol=symbol,
        pip_size=float(pip_size),
        atr_mode=str(wc["atr_mode"]),
        top_k_liquidity=int(wc["top_k_liquidity"]),
        pivot_range_min=float(wc["pivot_range_min"]),
        bos_buffer=float(wc["bos_buffer"]),
        fvg_merge_gap=float(wc["fvg_merge_gap"]),
        displacement_body_sum_lookahead=int(wc["displacement_body_sum_lookahead"]),
        displacement_body_sum_min=float(wc["displacement_body_sum_min"]),
        ob_body_ratio_min=float(wc["ob_body_ratio_min"]),
        volume_gate_mult=float(wc["volume_gate_mult"]),
        allow_equal_sweep=bool(wc["allow_equal_sweep"]),
    )
    lg.info("%s", build_summary(symbol, result))
    if bool(wc["dump_json"]):
        path = dump_wall_hunter_result(result, base_path=str(wc["dump_path"]), symbol=str(symbol))
        if path:
            lg.debug("[WALL_HUNTER] dump_json path=%s", path)
    return result
