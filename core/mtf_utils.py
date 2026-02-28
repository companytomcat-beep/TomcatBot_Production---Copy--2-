"""Utilities for multi-timeframe data loading and alignment."""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

import pandas as pd

from analytic_layers.liquidity_finder import find_equal_levels
from analytic_layers.structure_analyzer import identify_swings
from core import config_loader
from core.colored_logger import emit_signal_event, install_signal_console_coloring, level_from_name
from core.exception_hygiene import record_exception
from signal_layers.sweep_detector import check_liquidity_sweep


def _safe_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _normalize_timeframe(tf: Optional[str], default: str) -> str:
    try:
        raw = str(tf).strip().upper()
        return raw if raw else default
    except Exception:
        return default


def _with_time_column(df: Optional[pd.DataFrame]) -> pd.DataFrame:
    """Return a normalized dataframe with UTC `time` column when possible."""
    if df is None:
        return pd.DataFrame()
    if not isinstance(df, pd.DataFrame):
        return pd.DataFrame()
    if df.empty:
        return df.copy()

    out = df.copy()
    if "time" not in out.columns and isinstance(out.index, pd.DatetimeIndex):
        out = out.reset_index()
        idx_name = out.columns[0]
        out = out.rename(columns={idx_name: "time"})
    if "time" in out.columns:
        out["time"] = pd.to_datetime(out["time"], utc=True, errors="coerce")
        out = out.dropna(subset=["time"])
        out = out.sort_values("time").drop_duplicates(subset=["time"]).reset_index(drop=True)
    return out


def compute_required_mtf_bar_counts(cfg: Dict[str, Any]) -> Dict[str, int]:
    """Compute deterministic minimum bars required per MTF role."""
    strategy_cfg = cfg.get("strategy", {}) if isinstance(cfg, dict) else {}
    base_swing = max(1, _safe_int(strategy_cfg.get("swing_window", 5), 5))
    trend_swing = max(1, _safe_int(strategy_cfg.get("trend_swing_window", base_swing), base_swing))
    entry_swing = max(1, _safe_int(strategy_cfg.get("entry_swing_window", base_swing), base_swing))

    trend_lookback = max(50, _safe_int(strategy_cfg.get("trend_structure_lookback", 200), 200))
    confirm_lookback = max(50, _safe_int(strategy_cfg.get("confirm_structure_lookback", trend_lookback), trend_lookback))
    entry_struct_lookback = max(50, _safe_int(strategy_cfg.get("entry_structure_lookback", 200), 200))
    liquidity_lb = max(50, _safe_int(strategy_cfg.get("liquidity_context_lookback_bars", 160), 160))
    sweep_anchor_lb = max(20, _safe_int(strategy_cfg.get("sweep_anchor_lookback_bars", 60), 60))
    warmup_bars = max(10, _safe_int(strategy_cfg.get("structure_warmup_bars", 50), 50))

    trend_required = trend_lookback + (2 * trend_swing) + warmup_bars
    confirm_required = confirm_lookback + (2 * trend_swing) + warmup_bars
    entry_required = max(entry_struct_lookback, liquidity_lb, sweep_anchor_lb) + (2 * entry_swing) + warmup_bars

    trend_fetch_override = _safe_int(strategy_cfg.get("trend_fetch_bars", 0), 0)
    confirm_fetch_override = _safe_int(strategy_cfg.get("confirm_fetch_bars", 0), 0)
    entry_fetch_override = _safe_int(strategy_cfg.get("entry_fetch_bars", 0), 0)

    if trend_fetch_override > 0:
        trend_required = max(trend_required, trend_fetch_override)
    if confirm_fetch_override > 0:
        confirm_required = max(confirm_required, confirm_fetch_override)
    if entry_fetch_override > 0:
        entry_required = max(entry_required, entry_fetch_override)

    return {
        "trend": int(trend_required),
        "confirm": int(confirm_required),
        "entry": int(entry_required),
    }


def compute_unified_timeframe_requirements(cfg: Dict[str, Any]) -> Dict[str, int]:
    """Compute unified per-timeframe candle requirements for strategy + observers.

    This allows one incremental fetch pass per symbol/timeframe and reusing the same
    dataframes across signal pipeline + ITEE/AVANDRA/Ghost/WallHunter observers.
    """
    req: Dict[str, int] = {"D1": 0, "H4": 0, "H1": 0, "M15": 0}
    tf_cfg = config_loader.resolve_timeframes(cfg)
    mtf_enabled = bool(tf_cfg.get("mtf_enabled", False))
    trend_tf = _normalize_timeframe(tf_cfg.get("trend_tf"), "H4")
    confirm_tf = _normalize_timeframe(tf_cfg.get("confirm_tf"), "H1")
    confirm_enabled = bool(tf_cfg.get("confirm_tf_enabled", False))
    entry_tf = _normalize_timeframe(tf_cfg.get("entry_tf"), "M15")
    bars_required = compute_required_mtf_bar_counts(cfg)

    if mtf_enabled:
        req[trend_tf] = max(int(req.get(trend_tf, 0)), int(bars_required.get("trend", 0) or 0))
        req[entry_tf] = max(int(req.get(entry_tf, 0)), int(bars_required.get("entry", 0) or 0))
        if confirm_enabled:
            req[confirm_tf] = max(int(req.get(confirm_tf, 0)), int(bars_required.get("confirm", 0) or 0))
    else:
        req[trend_tf] = max(int(req.get(trend_tf, 0)), int(bars_required.get("trend", 0) or 0))

    if isinstance(cfg, dict):
        bp_cfg = cfg.get("strategy_blueprint", {}) if isinstance(cfg.get("strategy_blueprint", {}), dict) else {}
        bp_mods = cfg.get("modules", {}) if isinstance(cfg.get("modules", {}), dict) else {}
        bp_enabled = bool(bp_cfg.get("enabled", False))

        def _bp_module_enabled(name: str) -> bool:
            node = bp_mods.get(name, {})
            return bool(bp_enabled and isinstance(node, dict) and node.get("enabled", False))

        itee_cfg = cfg.get("itee", {}) if isinstance(cfg.get("itee", {}), dict) else {}
        av_cfg = cfg.get("avandra", {}) if isinstance(cfg.get("avandra", {}), dict) else {}
        ghost_cfg = cfg.get("ghost_sl", {}) if isinstance(cfg.get("ghost_sl", {}), dict) else {}
        wall_cfg = cfg.get("wall_hunter", {}) if isinstance(cfg.get("wall_hunter", {}), dict) else {}

        if bool(itee_cfg.get("enabled", False)) or _bp_module_enabled("itee"):
            itee_n = max(
                30,
                _safe_int(itee_cfg.get("recommended_candles", 500), 500),
                _safe_int(itee_cfg.get("min_candles", 200), 200),
            )
            req["D1"] = max(int(req.get("D1", 0)), int(itee_n))
            req["H4"] = max(int(req.get("H4", 0)), int(itee_n))
            req["H1"] = max(int(req.get("H1", 0)), int(itee_n))

        if bool(av_cfg.get("enabled", False)) or _bp_module_enabled("avandra"):
            av_n = max(40, _safe_int(av_cfg.get("recommended_candles", 500), 500))
            req["H4"] = max(int(req.get("H4", 0)), int(av_n))
            req["H1"] = max(int(req.get("H1", 0)), int(av_n))
            req["M15"] = max(int(req.get("M15", 0)), int(av_n))

        if bool(ghost_cfg.get("enabled", False)) or _bp_module_enabled("ghost_sl"):
            ghost_n = max(20, _safe_int(ghost_cfg.get("recommended_candles", 120), 120))
            req["H4"] = max(int(req.get("H4", 0)), int(ghost_n))
            req["H1"] = max(int(req.get("H1", 0)), int(ghost_n))
            req["M15"] = max(int(req.get("M15", 0)), int(ghost_n))

        if bool(wall_cfg.get("enabled", False)) or _bp_module_enabled("wall_hunter"):
            wall_n = max(300, _safe_int(wall_cfg.get("recommended_candles", 320), 320))
            req["H4"] = max(int(req.get("H4", 0)), int(wall_n))

    # Keep only strictly positive requirements.
    return {str(k).upper(): int(v) for k, v in req.items() if int(v) > 0}


def prefetch_symbol_timeframes(
    base_dir: str,
    symbol: str,
    engine: Any,
    cfg: Dict[str, Any],
    *,
    requirements: Optional[Dict[str, int]] = None,
    closed_only: bool = False,
    incremental: Optional[bool] = None,
) -> Dict[str, pd.DataFrame]:
    """Prefetch required symbol timeframes once and reuse across modules/pipeline."""
    req_map = requirements if isinstance(requirements, dict) else compute_unified_timeframe_requirements(cfg)
    out: Dict[str, pd.DataFrame] = {}
    for tf, req in req_map.items():
        tf_norm = _normalize_timeframe(tf, str(tf))
        cnt = max(1, _safe_int(req, 0))
        if cnt <= 0:
            continue
        df_tf = _load_symbol_df(
            base_dir,
            symbol,
            tf_norm,
            engine,
            count_required=cnt,
            closed_only=bool(closed_only),
            incremental=incremental,
        )
        if isinstance(df_tf, pd.DataFrame) and not df_tf.empty:
            out[tf_norm] = df_tf
    return out


def _load_symbol_df(
    base_dir: str,
    symbol: str,
    timeframe: str,
    engine: Any,
    *,
    count_required: Optional[int] = None,
    closed_only: bool = False,
    incremental: Optional[bool] = None,
) -> pd.DataFrame:
    """Load symbol candles from engine first, then CSV fallback."""
    tf = _normalize_timeframe(timeframe, "H4")
    req = None
    try:
        if count_required is not None and int(count_required) > 0:
            req = int(count_required)
    except Exception:
        req = None
    try:
        if engine is not None and hasattr(engine, "fetch_symbol_data"):
            if req is not None:
                try:
                    df = engine.fetch_symbol_data(
                        symbol,
                        tf,
                        count=req,
                        closed_only=bool(closed_only),
                        incremental=incremental,
                    )
                except TypeError:
                    try:
                        df = engine.fetch_symbol_data(symbol, tf, count=req)
                    except TypeError:
                        df = engine.fetch_symbol_data(symbol, tf)
            else:
                try:
                    df = engine.fetch_symbol_data(
                        symbol,
                        tf,
                        closed_only=bool(closed_only),
                        incremental=incremental,
                    )
                except TypeError:
                    df = engine.fetch_symbol_data(symbol, tf)
            if isinstance(df, pd.DataFrame) and not df.empty:
                out_df = _with_time_column(df)
                if req is not None and len(out_df) > req:
                    out_df = out_df.tail(req).reset_index(drop=True)
                return out_df
    except Exception as exc:
        record_exception(
            "core.mtf_utils._load_symbol_df",
            operation="engine_fetch_symbol_df",
            logger=logging.getLogger(__name__),
            symbol=symbol,
            timeframe=tf,
            recoverable=True,
            extra={"count_required": req, "closed_only": bool(closed_only)},
            exc=exc,
        )

    try:
        csv_path = os.path.join(base_dir, "data_history", f"{symbol}_{tf}.csv")
        if os.path.exists(csv_path):
            df = pd.read_csv(csv_path)
            out_df = _with_time_column(df)
            if req is not None and len(out_df) > req:
                out_df = out_df.tail(req).reset_index(drop=True)
            return out_df
    except Exception as exc:
        record_exception(
            "core.mtf_utils._load_symbol_df",
            operation="csv_fallback_fetch",
            logger=logging.getLogger(__name__),
            symbol=symbol,
            timeframe=tf,
            recoverable=True,
            extra={"base_dir": base_dir},
            exc=exc,
        )
    return pd.DataFrame()


def _compute_structural_annotations(
    df: pd.DataFrame,
    *,
    swing_window: int,
    lookback: int,
) -> pd.DataFrame:
    """Compute causal structural state + event annotations on a candle frame."""
    out = _with_time_column(df)
    if out.empty:
        empty = out.copy()
        empty["structure_state"] = pd.Series(dtype=object)
        empty["structure_event_type"] = pd.Series(dtype=object)
        empty["structure_event_direction"] = pd.Series(dtype=object)
        return empty

    highs = pd.to_numeric(out.get("high"), errors="coerce")
    lows = pd.to_numeric(out.get("low"), errors="coerce")
    closes = pd.to_numeric(out.get("close"), errors="coerce")
    if highs.isna().all() or lows.isna().all() or closes.isna().all():
        out["structure_state"] = "NEUTRAL"
        out["structure_event_type"] = "NONE"
        out["structure_event_direction"] = "NEUTRAL"
        return out

    w = max(1, min(50, int(swing_window)))
    max_lookback = int(lookback) if int(lookback) > 0 else 0

    state = "NEUTRAL"
    last_high: Optional[float] = None
    last_low: Optional[float] = None
    last_high_seen_idx: Optional[int] = None
    last_low_seen_idx: Optional[int] = None

    states: List[str] = []
    event_types: List[str] = []
    event_dirs: List[str] = []

    n = len(out)
    for i in range(n):
        if i >= (2 * w):
            pivot = i - w
            left = pivot - w
            right = pivot + w
            seg_high = highs.iloc[left : right + 1]
            seg_low = lows.iloc[left : right + 1]
            pivot_high = highs.iat[pivot]
            pivot_low = lows.iat[pivot]

            if pd.notna(pivot_high):
                mx = seg_high.max(skipna=True)
                if pd.notna(mx) and float(pivot_high) == float(mx):
                    if int((seg_high == pivot_high).sum()) == 1:
                        last_high = float(pivot_high)
                        last_high_seen_idx = i

            if pd.notna(pivot_low):
                mn = seg_low.min(skipna=True)
                if pd.notna(mn) and float(pivot_low) == float(mn):
                    if int((seg_low == pivot_low).sum()) == 1:
                        last_low = float(pivot_low)
                        last_low_seen_idx = i

        if max_lookback > 0:
            if last_high_seen_idx is not None and (i - last_high_seen_idx) > max_lookback:
                last_high = None
                last_high_seen_idx = None
            if last_low_seen_idx is not None and (i - last_low_seen_idx) > max_lookback:
                last_low = None
                last_low_seen_idx = None

        event_type = "NONE"
        event_dir = "NEUTRAL"
        close_i = closes.iat[i]
        if pd.notna(close_i):
            close_val = float(close_i)
            broke_up = (last_high is not None) and (close_val > float(last_high))
            broke_down = (last_low is not None) and (close_val < float(last_low))
            prev_state = state

            direction = None
            if broke_up and not broke_down:
                direction = "BULLISH"
            elif broke_down and not broke_up:
                direction = "BEARISH"
            elif broke_up and broke_down:
                up_dist = abs(close_val - float(last_high)) if last_high is not None else 0.0
                down_dist = abs(close_val - float(last_low)) if last_low is not None else 0.0
                direction = "BULLISH" if up_dist >= down_dist else "BEARISH"

            if direction == "BULLISH":
                state = "BULLISH"
                event_dir = "BULLISH"
                event_type = "CHOCH" if prev_state == "BEARISH" else "BOS"
                last_low = None
                last_low_seen_idx = None
            elif direction == "BEARISH":
                state = "BEARISH"
                event_dir = "BEARISH"
                event_type = "CHOCH" if prev_state == "BULLISH" else "BOS"
                last_high = None
                last_high_seen_idx = None

        states.append(state)
        event_types.append(event_type)
        event_dirs.append(event_dir)

    out["structure_state"] = pd.Series(states, index=out.index, dtype=object)
    out["structure_event_type"] = pd.Series(event_types, index=out.index, dtype=object)
    out["structure_event_direction"] = pd.Series(event_dirs, index=out.index, dtype=object)

    out["structure_state"] = out["structure_state"].fillna("NEUTRAL").astype(str).str.upper()
    out["structure_event_type"] = out["structure_event_type"].fillna("NONE").astype(str).str.upper()
    out["structure_event_direction"] = out["structure_event_direction"].fillna("NEUTRAL").astype(str).str.upper()

    out.loc[~out["structure_state"].isin(["BULLISH", "BEARISH", "NEUTRAL"]), "structure_state"] = "NEUTRAL"
    out.loc[~out["structure_event_type"].isin(["BOS", "CHOCH", "NONE"]), "structure_event_type"] = "NONE"
    out.loc[~out["structure_event_direction"].isin(["BULLISH", "BEARISH", "NEUTRAL"]), "structure_event_direction"] = "NEUTRAL"
    return out


def compute_trend_state_df(
    df_trend: pd.DataFrame,
    *,
    method: str = "swing_bos",
    lookback: int = 200,
) -> pd.DataFrame:
    """Compute causal trend state from trend timeframe candles.

    Default method (`swing_bos`) uses structure:
      - confirm swings causally (pivot is confirmed after `swing_window` bars)
      - break of structure only when candle close breaks last confirmed swing
        level (body-close rule, no wick-only confirmation)
      - resulting state is one of: BULLISH / BEARISH / NEUTRAL

    Optional method (`ema`) keeps legacy EMA20/EMA50 trend classification.
    """
    trend = _with_time_column(df_trend)
    if trend.empty:
        out = trend.copy()
        out["trend_state"] = pd.Series(dtype=object)
        return out

    out = trend.copy()
    close = pd.to_numeric(out.get("close"), errors="coerce")
    if close.isna().all():
        out["trend_state"] = "NEUTRAL"
        return out

    method_key = str(method or "swing_bos").strip().lower()
    if method_key in ("ema", "ema_cross", "ema20_50"):
        close = close.ffill().bfill()
        ema_fast = close.ewm(span=20, adjust=False, min_periods=1).mean()
        ema_slow = close.ewm(span=50, adjust=False, min_periods=1).mean()
        states = pd.Series("NEUTRAL", index=out.index, dtype=object)
        states.loc[ema_fast > ema_slow] = "BULLISH"
        states.loc[ema_fast < ema_slow] = "BEARISH"
        out["trend_state"] = states
        return out

    try:
        cfg = config_loader.config.load() or {}
        strategy_cfg = cfg.get("strategy", {}) if isinstance(cfg, dict) else {}
        swing_window = int(strategy_cfg.get("trend_swing_window", strategy_cfg.get("swing_window", 5)))
    except Exception:
        swing_window = 5
    annotations = _compute_structural_annotations(
        out,
        swing_window=swing_window,
        lookback=lookback,
    )
    out["trend_state"] = annotations.get("structure_state", pd.Series(["NEUTRAL"] * len(out), index=out.index))
    out["trend_state"] = out["trend_state"].fillna("NEUTRAL").astype(str).str.upper()
    out.loc[~out["trend_state"].isin(["BULLISH", "BEARISH", "NEUTRAL"]), "trend_state"] = "NEUTRAL"
    return out


def compute_confirm_state_df(
    df_confirm: pd.DataFrame,
    *,
    method: str = "swing_bos",
    lookback: int = 200,
) -> pd.DataFrame:
    """Compute confirm timeframe state using the same causal structural method as trend."""
    out = compute_trend_state_df(df_confirm, method=method, lookback=lookback)
    if out.empty:
        out = out.copy()
        out["confirm_state"] = pd.Series(dtype=object)
        return out
    out = out.copy()
    out["confirm_state"] = out.get("trend_state", pd.Series(["NEUTRAL"] * len(out), index=out.index))
    out["confirm_state"] = out["confirm_state"].fillna("NEUTRAL").astype(str).str.upper()
    out.loc[~out["confirm_state"].isin(["BULLISH", "BEARISH", "NEUTRAL"]), "confirm_state"] = "NEUTRAL"
    return out


def compute_entry_structure_df(
    df_entry: pd.DataFrame,
    *,
    method: str = "swing_bos",
    lookback: int = 200,
) -> pd.DataFrame:
    """Annotate entry timeframe dataframe with causal structural confirmation."""
    entry = _with_time_column(df_entry)
    if entry.empty:
        out = entry.copy()
        out["entry_structure_state"] = pd.Series(dtype=object)
        out["entry_structure_event_type"] = pd.Series(dtype=object)
        out["entry_structure_event_direction"] = pd.Series(dtype=object)
        return out

    method_key = str(method or "swing_bos").strip().lower()
    if method_key not in ("swing_bos", "structure", "bos"):
        out = entry.copy()
        out["entry_structure_state"] = "NEUTRAL"
        out["entry_structure_event_type"] = "NONE"
        out["entry_structure_event_direction"] = "NEUTRAL"
        return out

    try:
        cfg = config_loader.config.load() or {}
        strategy_cfg = cfg.get("strategy", {}) if isinstance(cfg, dict) else {}
        swing_window = int(strategy_cfg.get("entry_swing_window", strategy_cfg.get("swing_window", 5)))
    except Exception:
        swing_window = 5

    annotations = _compute_structural_annotations(
        entry,
        swing_window=swing_window,
        lookback=lookback,
    )
    out = entry.copy()
    out["entry_structure_state"] = annotations.get(
        "structure_state",
        pd.Series(["NEUTRAL"] * len(out), index=out.index),
    )
    out["entry_structure_event_type"] = annotations.get(
        "structure_event_type",
        pd.Series(["NONE"] * len(out), index=out.index),
    )
    out["entry_structure_event_direction"] = annotations.get(
        "structure_event_direction",
        pd.Series(["NEUTRAL"] * len(out), index=out.index),
    )
    out["entry_structure_state"] = out["entry_structure_state"].fillna("NEUTRAL").astype(str).str.upper()
    out["entry_structure_event_type"] = out["entry_structure_event_type"].fillna("NONE").astype(str).str.upper()
    out["entry_structure_event_direction"] = out["entry_structure_event_direction"].fillna("NEUTRAL").astype(str).str.upper()
    return out


def _combine_trend_confirm_states(trend_state: Any, confirm_state: Any, confirm_tf_enabled: bool) -> str:
    t = _coerce_trend_state(trend_state)
    if not bool(confirm_tf_enabled):
        return t
    c = _coerce_trend_state(confirm_state)
    if t in ("BULLISH", "BEARISH") and c == t:
        return t
    return "NEUTRAL"


def attach_trend_state(
    df_entry: pd.DataFrame,
    df_trend: pd.DataFrame,
    df_confirm: Optional[pd.DataFrame] = None,
    *,
    confirm_tf_enabled: bool = False,
) -> pd.DataFrame:
    """Attach trend state to entry bars without lookahead.

    Aligns by backward as-of merge so each entry bar at time T uses latest trend
    bar with trend_time <= T.
    """
    entry = _with_time_column(df_entry)
    trend = _with_time_column(df_trend)
    if entry.empty:
        return entry.copy()

    out = entry.copy()
    if "trend_state" not in trend.columns:
        trend = compute_trend_state_df(trend)

    if "trend_state" in trend.columns:
        trend["trend_state"] = trend["trend_state"].fillna("NEUTRAL").astype(str).str.upper()
        trend.loc[~trend["trend_state"].isin(["BULLISH", "BEARISH", "NEUTRAL"]), "trend_state"] = "NEUTRAL"

    out["trend_state"] = "NEUTRAL"
    out["confirm_state"] = "NEUTRAL"
    if trend.empty or "time" not in trend.columns:
        out["trend_time"] = pd.NaT
        out["confirm_time"] = pd.NaT
        return out

    tmp_entry = pd.DataFrame(
        {
            "_row_id": range(len(out)),
            "_entry_time": pd.to_datetime(out["time"], utc=True, errors="coerce"),
        }
    ).sort_values("_entry_time")
    tmp_trend = pd.DataFrame(
        {
            "_trend_time": pd.to_datetime(trend["time"], utc=True, errors="coerce"),
            "_trend_state": trend.get("trend_state", pd.Series(["NEUTRAL"] * len(trend))).astype(str).str.upper(),
        }
    ).dropna(subset=["_trend_time"])
    tmp_trend = tmp_trend.sort_values("_trend_time")

    aligned = pd.merge_asof(
        tmp_entry,
        tmp_trend,
        left_on="_entry_time",
        right_on="_trend_time",
        direction="backward",
        allow_exact_matches=True,
    )
    aligned = aligned.sort_values("_row_id")
    out["trend_time"] = pd.to_datetime(aligned["_trend_time"], utc=True, errors="coerce")
    out["trend_state"] = aligned["_trend_state"].fillna("NEUTRAL").astype(str).str.upper().values
    out.loc[~out["trend_state"].isin(["BULLISH", "BEARISH", "NEUTRAL"]), "trend_state"] = "NEUTRAL"

    # Optional confirm-TF state alignment and conservative state combination.
    if bool(confirm_tf_enabled):
        confirm = _with_time_column(df_confirm)
        if "confirm_state" not in confirm.columns:
            confirm = compute_confirm_state_df(confirm)
        if "confirm_state" in confirm.columns:
            confirm["confirm_state"] = confirm["confirm_state"].fillna("NEUTRAL").astype(str).str.upper()
            confirm.loc[~confirm["confirm_state"].isin(["BULLISH", "BEARISH", "NEUTRAL"]), "confirm_state"] = "NEUTRAL"

        if confirm.empty or "time" not in confirm.columns:
            out["confirm_time"] = pd.NaT
            out["confirm_state"] = "NEUTRAL"
            out["trend_state"] = "NEUTRAL"
            return out

        tmp_confirm = pd.DataFrame(
            {
                "_confirm_time": pd.to_datetime(confirm["time"], utc=True, errors="coerce"),
                "_confirm_state": confirm.get(
                    "confirm_state",
                    pd.Series(["NEUTRAL"] * len(confirm)),
                ).astype(str).str.upper(),
            }
        ).dropna(subset=["_confirm_time"])
        tmp_confirm = tmp_confirm.sort_values("_confirm_time")

        aligned_confirm = pd.merge_asof(
            tmp_entry,
            tmp_confirm,
            left_on="_entry_time",
            right_on="_confirm_time",
            direction="backward",
            allow_exact_matches=True,
        )
        aligned_confirm = aligned_confirm.sort_values("_row_id")
        out["confirm_time"] = pd.to_datetime(aligned_confirm["_confirm_time"], utc=True, errors="coerce")
        out["confirm_state"] = aligned_confirm["_confirm_state"].fillna("NEUTRAL").astype(str).str.upper().values
        out.loc[~out["confirm_state"].isin(["BULLISH", "BEARISH", "NEUTRAL"]), "confirm_state"] = "NEUTRAL"
        out["trend_state"] = [
            _combine_trend_confirm_states(t, c, True)
            for t, c in zip(out["trend_state"].tolist(), out["confirm_state"].tolist())
        ]
    else:
        out["confirm_time"] = pd.NaT
        out["confirm_state"] = "NEUTRAL"

    return out


def attach_trend_state_placeholder(df_entry: pd.DataFrame, df_trend: pd.DataFrame) -> pd.DataFrame:
    """Backward-compatible alias for older imports."""
    return attach_trend_state(df_entry, df_trend)


def _latest_trend_state(df_entry: Optional[pd.DataFrame]) -> str:
    if df_entry is None or not isinstance(df_entry, pd.DataFrame) or df_entry.empty:
        return "NEUTRAL"
    if "trend_state" not in df_entry.columns:
        return "NEUTRAL"
    try:
        state = str(df_entry["trend_state"].iloc[-1]).upper()
    except Exception:
        return "NEUTRAL"
    if state not in ("BULLISH", "BEARISH", "NEUTRAL"):
        return "NEUTRAL"
    return state


def _coerce_trend_state(raw: Any) -> str:
    try:
        state = str(raw).upper()
    except Exception:
        return "NEUTRAL"
    if state not in ("BULLISH", "BEARISH", "NEUTRAL"):
        return "NEUTRAL"
    return state


def _resolve_signal_row_idx(sig: Any, df_entry: Optional[pd.DataFrame]) -> Optional[int]:
    """Resolve signal row index on entry dataframe using causal-safe matching."""
    if df_entry is None or not isinstance(df_entry, pd.DataFrame) or df_entry.empty:
        return None

    # Explicit index-based lookup (most reliable when signal carries decision bar index).
    try:
        raw_idx = (
            getattr(sig, "signal_idx", None)
            or getattr(sig, "bar_index", None)
            or getattr(sig, "decision_idx", None)
        )
        if raw_idx is not None:
            idx = int(raw_idx)
            if 0 <= idx < len(df_entry):
                return idx
    except (TypeError, ValueError, AttributeError):
        pass

    # Time-based lookup (preferred if signal carries timestamp).
    try:
        signal_time = getattr(sig, "signal_time", None) or getattr(sig, "entry_time", None) or getattr(sig, "time", None)
        if signal_time is not None and "time" in df_entry.columns:
            t = pd.to_datetime(signal_time, utc=True, errors="coerce")
            if pd.notna(t):
                series_t = pd.to_datetime(df_entry["time"], utc=True, errors="coerce")
                valid = series_t <= t
                if bool(valid.any()):
                    return int(series_t[valid].index[-1])
    except (TypeError, ValueError, KeyError, IndexError, AttributeError):
        pass

    # Price-based lookup using entry/close proximity.
    try:
        entry_raw = getattr(sig, "entry_price", None)
        if entry_raw is None:
            entry_raw = getattr(sig, "entry", None)
        if entry_raw is not None and "close" in df_entry.columns:
            entry_price = float(entry_raw)
            closes = pd.to_numeric(df_entry["close"], errors="coerce")
            diffs = (closes - entry_price).abs()
            min_diff = diffs.min(skipna=True)
            if pd.notna(min_diff):
                tol = max(abs(entry_price) * 1e-6, 1e-8)
                near = diffs[diffs <= tol]
                if not near.empty:
                    return int(near.index[-1])
                else:
                    return int(diffs.idxmin())
    except (TypeError, ValueError, KeyError, IndexError, AttributeError):
        pass

    try:
        return int(len(df_entry) - 1)
    except (TypeError, ValueError):
        return None


def _trend_state_for_signal(sig: Any, df_entry: Optional[pd.DataFrame]) -> str:
    """Resolve per-signal trend_state using causal entry dataframe context."""
    if df_entry is None or not isinstance(df_entry, pd.DataFrame) or df_entry.empty:
        return "NEUTRAL"
    if "trend_state" not in df_entry.columns:
        return "NEUTRAL"
    idx = _resolve_signal_row_idx(sig, df_entry)
    if idx is None:
        return _latest_trend_state(df_entry)
    try:
        return _coerce_trend_state(df_entry["trend_state"].iloc[int(idx)])
    except Exception:
        return _latest_trend_state(df_entry)


def _entry_structure_settings() -> Dict[str, Any]:
    try:
        cfg = config_loader.config.load() or {}
        strategy_cfg = cfg.get("strategy", {}) if isinstance(cfg, dict) else {}
        enabled = bool(strategy_cfg.get("entry_structure_confirm_enabled", True))
        lookback = max(1, int(strategy_cfg.get("entry_structure_confirm_lookback_bars", 6)))
        allow_choch = bool(strategy_cfg.get("entry_structure_allow_choch", True))
        require_state = bool(strategy_cfg.get("entry_structure_require_state", True))
        return {
            "enabled": enabled,
            "lookback": lookback,
            "allow_choch": allow_choch,
            "require_state": require_state,
        }
    except Exception:
        return {
            "enabled": True,
            "lookback": 6,
            "allow_choch": True,
            "require_state": True,
        }


def _liquidity_context_settings() -> Dict[str, Any]:
    try:
        cfg = config_loader.config.load() or {}
        strategy_cfg = cfg.get("strategy", {}) if isinstance(cfg, dict) else {}
        return {
            "enabled": bool(strategy_cfg.get("liquidity_context_enabled", True)),
            "lookback_bars": max(20, int(strategy_cfg.get("liquidity_context_lookback_bars", 160))),
            "sweep_lookback_bars": max(1, int(strategy_cfg.get("liquidity_sweep_lookback_bars", 24))),
            "proximity_atr_mult": max(0.0, float(strategy_cfg.get("liquidity_proximity_atr_mult", 0.35))),
            "require_sweep": bool(strategy_cfg.get("liquidity_require_sweep", True)),
            "require_volume_confirmation": bool(strategy_cfg.get("liquidity_require_volume_confirmation", False)),
            "eq_atr_multiplier": float(strategy_cfg.get("liquidity_eq_atr_multiplier", 0.5)),
            "require_equal_level": bool(strategy_cfg.get("liquidity_require_equal_level", True)),
        }
    except Exception:
        return {
            "enabled": True,
            "lookback_bars": 160,
            "sweep_lookback_bars": 24,
            "proximity_atr_mult": 0.35,
            "require_sweep": True,
            "require_volume_confirmation": False,
            "eq_atr_multiplier": 0.5,
            "require_equal_level": True,
        }


def _atr_last(hist: pd.DataFrame, window: int = 14) -> float:
    try:
        if hist is None or hist.empty:
            return 0.0
        high = pd.to_numeric(hist.get("high"), errors="coerce")
        low = pd.to_numeric(hist.get("low"), errors="coerce")
        close = pd.to_numeric(hist.get("close"), errors="coerce")
        prev = close.shift(1)
        tr = pd.concat([(high - low).abs(), (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
        atr = tr.rolling(window=max(2, int(window)), min_periods=1).mean()
        return float(atr.iloc[-1]) if len(atr) > 0 else 0.0
    except Exception:
        return 0.0


def evaluate_liquidity_context_at_index(df_entry: Optional[pd.DataFrame], idx: int, direction: str) -> Dict[str, Any]:
    """Evaluate causal liquidity context for a signal row index on entry timeframe."""
    if df_entry is None or not isinstance(df_entry, pd.DataFrame) or df_entry.empty:
        return {"ok": False, "reason": "NO_ENTRY_DF"}
    if idx < 0 or idx >= len(df_entry):
        return {"ok": False, "reason": "INVALID_INDEX"}

    settings = _liquidity_context_settings()
    if not settings.get("enabled", True):
        return {"ok": True, "reason": "DISABLED"}

    d = str(direction or "").lower()
    if d.startswith("b"):
        required = "BULLISH"
        sweep_dir = "bearish"
    elif d.startswith("s"):
        required = "BEARISH"
        sweep_dir = "bullish"
    else:
        return {"ok": False, "reason": "INVALID_DIRECTION"}

    hist_start = max(0, int(idx) - int(settings.get("lookback_bars", 160)) + 1)
    hist = _with_time_column(df_entry.iloc[hist_start : int(idx) + 1].copy())
    if hist.empty or len(hist) < 5:
        return {"ok": False, "reason": "INSUFFICIENT_BARS"}
    if not {"high", "low", "close"}.issubset(set(hist.columns)):
        return {"ok": False, "reason": "MISSING_OHLC"}

    try:
        swings = identify_swings(hist)
    except Exception:
        swings = []
    try:
        eq = find_equal_levels(hist, swings, atr_multiplier=float(settings.get("eq_atr_multiplier", 0.5)))
    except Exception:
        eq = {"eqh": [], "eql": [], "atr": 0.0, "tolerance": 0.0}

    groups = eq.get("eql", []) if required == "BULLISH" else eq.get("eqh", [])
    level_prices = []
    for g in groups:
        try:
            if g.get("price") is not None:
                level_prices.append(float(g.get("price")))
        except Exception:
            continue

    if not level_prices:
        if bool(settings.get("require_equal_level", True)):
            return {"ok": False, "reason": "NO_EQUAL_LEVEL"}
        return {"ok": True, "reason": "NO_EQUAL_LEVEL_BYPASS"}

    try:
        price_now = float(pd.to_numeric(hist["close"], errors="coerce").iloc[-1])
    except Exception:
        return {"ok": False, "reason": "PRICE_NAN"}
    nearest = min(level_prices, key=lambda p: abs(price_now - p))
    distance = abs(price_now - nearest)
    try:
        atr = float(eq.get("atr", 0.0) or 0.0)
    except Exception:
        atr = 0.0
    if atr <= 0:
        atr = _atr_last(hist, window=14)
    if atr <= 0:
        # fallback to tolerance from equal-level finder
        try:
            atr = float(eq.get("tolerance", 0.0) or 0.0)
        except Exception:
            atr = 0.0
    proximity_thr = max(1e-12, float(settings.get("proximity_atr_mult", 0.35)) * max(atr, 1e-12))
    if distance > proximity_thr:
        return {
            "ok": False,
            "reason": "PROXIMITY_FAIL",
            "nearest_level": nearest,
            "distance": distance,
            "threshold": proximity_thr,
        }

    if not bool(settings.get("require_sweep", True)):
        return {
            "ok": True,
            "reason": "OK_PROXIMITY_ONLY",
            "nearest_level": nearest,
            "distance": distance,
            "threshold": proximity_thr,
        }

    sweep_lb = int(settings.get("sweep_lookback_bars", 24))
    start = max(0, len(hist) - sweep_lb)
    require_vol = bool(settings.get("require_volume_confirmation", False))
    has_recent_sweep = False
    for lvl in level_prices:
        for j in range(start, len(hist)):
            sw = check_liquidity_sweep(hist, float(lvl), sweep_dir, int(j))
            if not bool(sw.get("swept", False)):
                continue
            ridx = sw.get("return_idx")
            if ridx is None:
                continue
            try:
                ridx_i = int(ridx)
            except Exception:
                continue
            if ridx_i > (len(hist) - 1):
                continue
            if require_vol and not bool(sw.get("volume_confirmed", False)):
                continue
            has_recent_sweep = True
            break
        if has_recent_sweep:
            break

    if not has_recent_sweep:
        return {
            "ok": False,
            "reason": "SWEEP_NOT_FOUND",
            "nearest_level": nearest,
            "distance": distance,
            "threshold": proximity_thr,
        }

    return {
        "ok": True,
        "reason": "OK",
        "nearest_level": nearest,
        "distance": distance,
        "threshold": proximity_thr,
    }


def _entry_structure_confirms_signal(sig: Any, df_entry: Optional[pd.DataFrame], idx: Optional[int]) -> bool:
    if df_entry is None or not isinstance(df_entry, pd.DataFrame) or df_entry.empty:
        return False
    if idx is None:
        return False
    if idx < 0 or idx >= len(df_entry):
        return False
    # Non-invasive fallback: if structural columns are unavailable, do not block.
    required_cols = {"entry_structure_state", "entry_structure_event_type", "entry_structure_event_direction"}
    if not required_cols.issubset(set(df_entry.columns)):
        return True

    direction = str(getattr(sig, "direction", "")).lower()
    if direction.startswith("b"):
        required = "BULLISH"
    elif direction.startswith("s"):
        required = "BEARISH"
    else:
        return False

    settings = _entry_structure_settings()
    if not settings.get("enabled", True):
        return True

    try:
        state_now = _coerce_trend_state(df_entry["entry_structure_state"].iloc[int(idx)])
    except Exception:
        state_now = "NEUTRAL"
    if settings.get("require_state", True) and state_now != required:
        return False

    lb = int(settings.get("lookback", 6))
    start = max(0, int(idx) - lb + 1)
    window = df_entry.iloc[start : int(idx) + 1]
    evt_type = window["entry_structure_event_type"].astype(str).str.upper()
    evt_dir = window["entry_structure_event_direction"].astype(str).str.upper()
    allowed_types = {"BOS"}
    if bool(settings.get("allow_choch", True)):
        allowed_types.add("CHOCH")
    mask = evt_dir.eq(required) & evt_type.isin(allowed_types)
    return bool(mask.any())


def _liquidity_context_confirms_signal(sig: Any, df_entry: Optional[pd.DataFrame], idx: Optional[int]) -> bool:
    if idx is None:
        return False
    result = evaluate_liquidity_context_at_index(
        df_entry=df_entry,
        idx=int(idx),
        direction=str(getattr(sig, "direction", "")),
    )
    return bool(result.get("ok", False))


def filter_signals_by_trend(signals: List[Any], df_entry: Optional[pd.DataFrame], mtf_enabled: bool) -> List[Any]:
    """Apply MTF trend-bias gate + entry-structure + liquidity-context confirmation.

    - BUY allowed only when signal-aligned trend_state == BULLISH
    - SELL allowed only when signal-aligned trend_state == BEARISH
    - NEUTRAL blocks both sides
    - If enabled, entry TF BOS/CHOCH confirmation must be present in recent bars.
    - If enabled, entry TF liquidity context (proximity + recent sweep) must confirm.
    """
    if not mtf_enabled:
        return list(signals or [])

    try:
        cfg = config_loader.config.load() or {}
    except Exception:
        cfg = {}
    logging_cfg = cfg.get("logging", {}) if isinstance(cfg, dict) else {}
    signal_log_enabled = bool(logging_cfg.get("signal_detect_log_enabled", False))
    signal_log_level = level_from_name(logging_cfg.get("signal_detect_log_min_level", "DEBUG"), default=logging.DEBUG)
    if signal_log_enabled:
        install_signal_console_coloring()

    def _signal_row_time(idx: Optional[int]) -> str:
        if idx is None or df_entry is None or not isinstance(df_entry, pd.DataFrame) or df_entry.empty:
            return ""
        if idx < 0 or idx >= len(df_entry):
            return ""
        if "time" not in df_entry.columns:
            return ""
        try:
            return str(df_entry["time"].iat[int(idx)])
        except Exception:
            return ""

    def _emit_mtf_reject(sig: Any, idx: Optional[int], reason: str, state: str) -> None:
        if not signal_log_enabled:
            return
        direction = "BUY" if str(getattr(sig, "direction", "")).lower().startswith("b") else "SELL"
        symbol = str(getattr(sig, "symbol", "") or "")
        entry = getattr(sig, "entry_price", None)
        score = getattr(sig, "confidence_score", None)
        msg = (
            f"event=SIGNAL_REJECTED | symbol={symbol} | direction={direction} | tf=MTF_GATE | "
            f"bar_idx={idx if idx is not None else 'NA'} | time={_signal_row_time(idx) or 'NA'} | "
            f"trend_state={state} | reason={reason}"
        )
        if entry is not None:
            try:
                msg += f" | entry={float(entry):.5f}"
            except Exception:
                pass
        if score is not None:
            try:
                msg += f" | raw_score={float(score):.2f}"
            except Exception:
                pass
        emit_signal_event(
            logging.getLogger(__name__),
            level=signal_log_level,
            event="SIGNAL_REJECTED",
            symbol=symbol,
            direction=direction,
            message=msg,
            extra={
                "signal_reason": str(reason),
                "signal_bar_index": int(idx) if idx is not None else -1,
                "signal_tf": "MTF_GATE",
            },
        )

    out: List[Any] = []
    for sig in (signals or []):
        idx = _resolve_signal_row_idx(sig, df_entry)
        state = _trend_state_for_signal(sig, df_entry)
        direction = str(getattr(sig, "direction", "")).lower()

        if state == "NEUTRAL":
            _emit_mtf_reject(sig, idx, "MTF_TREND_NEUTRAL", state)
            continue

        if direction.startswith("b"):
            if state != "BULLISH":
                _emit_mtf_reject(sig, idx, "MTF_DIRECTION_MISMATCH", state)
                continue
            if not _entry_structure_confirms_signal(sig, df_entry, idx):
                _emit_mtf_reject(sig, idx, "ENTRY_STRUCTURE_GATE_FAIL", state)
                continue
            if not _liquidity_context_confirms_signal(sig, df_entry, idx):
                _emit_mtf_reject(sig, idx, "LIQUIDITY_CONTEXT_GATE_FAIL", state)
                continue
            out.append(sig)
            continue

        if direction.startswith("s"):
            if state != "BEARISH":
                _emit_mtf_reject(sig, idx, "MTF_DIRECTION_MISMATCH", state)
                continue
            if not _entry_structure_confirms_signal(sig, df_entry, idx):
                _emit_mtf_reject(sig, idx, "ENTRY_STRUCTURE_GATE_FAIL", state)
                continue
            if not _liquidity_context_confirms_signal(sig, df_entry, idx):
                _emit_mtf_reject(sig, idx, "LIQUIDITY_CONTEXT_GATE_FAIL", state)
                continue
            out.append(sig)
            continue

        _emit_mtf_reject(sig, idx, "INVALID_SIGNAL_DIRECTION", state)

    return out


def load_symbol_mtf_data(
    base_dir: str,
    symbol: str,
    engine: Any,
    cfg: Dict[str, Any],
    *,
    preloaded_by_tf: Optional[Dict[str, pd.DataFrame]] = None,
) -> Dict[str, Any]:
    """Load per-symbol dataframes for legacy single-TF or MTF modes."""
    tf_cfg = config_loader.resolve_timeframes(cfg)
    mtf_enabled = bool(tf_cfg.get("mtf_enabled", False))
    trend_tf = _normalize_timeframe(tf_cfg.get("trend_tf"), "H4")
    confirm_tf = _normalize_timeframe(tf_cfg.get("confirm_tf"), "H1")
    confirm_enabled = bool(tf_cfg.get("confirm_tf_enabled", False))
    entry_tf = _normalize_timeframe(tf_cfg.get("entry_tf"), "M15")
    execution_cfg = cfg.get("execution", {}) if isinstance(cfg, dict) else {}
    closed_only = bool(execution_cfg.get("signal_use_closed_bars_only", False))
    incremental_enabled = bool(execution_cfg.get("incremental_data_enabled", False))
    bars_required = compute_required_mtf_bar_counts(cfg)

    preload_map = preloaded_by_tf if isinstance(preloaded_by_tf, dict) else {}

    def _load_or_preloaded(tf_name: str, role_key: str) -> pd.DataFrame:
        req = bars_required.get(role_key)
        tf_norm = _normalize_timeframe(tf_name, tf_name)
        if tf_norm in preload_map:
            pre = _with_time_column(preload_map.get(tf_norm))
            if req is not None and int(req) > 0 and len(pre) > int(req):
                pre = pre.tail(int(req)).reset_index(drop=True)
            if not pre.empty:
                return pre
        return _load_symbol_df(
            base_dir,
            symbol,
            tf_norm,
            engine,
            count_required=req,
            closed_only=closed_only,
            incremental=incremental_enabled,
        )

    if not mtf_enabled:
        df_primary = _load_or_preloaded(trend_tf, "trend")
        if isinstance(df_primary, pd.DataFrame) and not df_primary.empty:
            df_primary = df_primary.copy()
            df_primary["trend_state"] = "NEUTRAL"
            df_primary["trend_time"] = pd.NaT
            df_primary["entry_structure_state"] = "NEUTRAL"
            df_primary["entry_structure_event_type"] = "NONE"
            df_primary["entry_structure_event_direction"] = "NEUTRAL"
        return {
            "mtf_enabled": False,
            "trend_tf": trend_tf,
            "confirm_tf": confirm_tf,
            "confirm_tf_enabled": False,
            "entry_tf": trend_tf,
            "primary_tf": trend_tf,
            "df_trend": df_primary,
            "df_confirm": None,
            "df_entry": df_primary,
            "bars_required": bars_required,
        }

    df_trend = _load_or_preloaded(trend_tf, "trend")
    df_entry = _load_or_preloaded(entry_tf, "entry")
    df_confirm = (
        _load_or_preloaded(confirm_tf, "confirm")
        if confirm_enabled
        else None
    )

    if not df_entry.empty:
        df_entry = compute_entry_structure_df(df_entry)
        df_entry = attach_trend_state(
            df_entry,
            df_trend,
            df_confirm=df_confirm,
            confirm_tf_enabled=confirm_enabled,
        )

    return {
        "mtf_enabled": True,
        "trend_tf": trend_tf,
        "confirm_tf": confirm_tf,
        "confirm_tf_enabled": confirm_enabled,
        "entry_tf": entry_tf,
        "primary_tf": entry_tf,
        "df_trend": df_trend,
        "df_confirm": df_confirm,
        "df_entry": df_entry,
        "bars_required": bars_required,
    }
