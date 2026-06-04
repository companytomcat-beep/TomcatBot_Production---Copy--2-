"""Shared data-bundle helpers for blueprint runtime (v2)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .contracts import Candle, DataBundle, DataBundleMeta

LAST_BLUEPRINT_DIAGNOSTICS: Dict[str, Any] = {}
_BUNDLE_TF_CACHE: Dict[Tuple[Any, ...], Tuple[Candle, ...]] = {}
_BUNDLE_TF_CACHE_MAX = 16384


def _bundle_tf_cache_get(key: Tuple[Any, ...]) -> Optional[Tuple[Candle, ...]]:
    cached = _BUNDLE_TF_CACHE.get(key)
    if cached is None:
        return None
    _BUNDLE_TF_CACHE.pop(key, None)
    _BUNDLE_TF_CACHE[key] = cached
    return cached


def _bundle_tf_cache_put(key: Tuple[Any, ...], candles: List[Candle]) -> None:
    _BUNDLE_TF_CACHE[key] = tuple(candles)
    while len(_BUNDLE_TF_CACHE) > int(_BUNDLE_TF_CACHE_MAX):
        oldest = next(iter(_BUNDLE_TF_CACHE))
        _BUNDLE_TF_CACHE.pop(oldest, None)


def is_primary_strategy_enabled(cfg: Dict[str, Any]) -> bool:
    src = cfg.get("strategy_blueprint", {}) if isinstance(cfg, dict) else {}
    return bool(isinstance(src, dict) and src.get("enabled", False))


def module_toggle_enabled(cfg: Dict[str, Any], name: str) -> bool:
    mods = cfg.get("modules", {}) if isinstance(cfg, dict) else {}
    if not isinstance(mods, dict):
        return False
    node = mods.get(name, {})
    return bool(isinstance(node, dict) and node.get("enabled", False))


def _set_blueprint_diag(**kwargs: Any) -> None:
    LAST_BLUEPRINT_DIAGNOSTICS.clear()
    LAST_BLUEPRINT_DIAGNOSTICS.update(kwargs)


def snapshot_blueprint_diagnostics() -> Dict[str, Any]:
    return dict(LAST_BLUEPRINT_DIAGNOSTICS)


def _candle_ts(raw: Any) -> int:
    try:
        val = getattr(raw, "ts_utc", None)
        if val is None:
            val = getattr(raw, "timestamp", None)
        return int(val or 0)
    except Exception:
        return 0


def _candle_close(raw: Any) -> float:
    try:
        return float(getattr(raw, "close", 0.0) or 0.0)
    except Exception:
        return 0.0


def _tf_cache_signature(candles: List[Any]) -> Tuple[int, int, int, float]:
    if not candles:
        return (0, 0, 0, 0.0)
    first = candles[0]
    last = candles[-1]
    return (
        int(len(candles)),
        int(_candle_ts(first)),
        int(_candle_ts(last)),
        float(_candle_close(last)),
    )


def _closed_only_candles(candles: List[Any]) -> List[Any]:
    seq = list(candles or [])
    if len(seq) <= 1:
        return []
    return seq[:-1]


def signal_effective_risk_percent(signal: Any, base_risk_percent: float) -> float:
    try:
        base = float(base_risk_percent)
    except (TypeError, ValueError):
        base = 0.0
    try:
        factor = getattr(signal, "risk_scale_factor", None)
        if factor is None:
            factor = getattr(signal, "size_factor", None)
        if factor is None:
            return float(base)
        scale = float(factor)
        if scale <= 0:
            return 0.0
        return float(base) * float(scale)
    except (TypeError, ValueError):
        return float(base)

def _norm_timeframe(tf: str) -> str:
    return str(tf or "").strip().upper()


def _frame_with_time(df: Optional[pd.DataFrame]) -> pd.DataFrame:
    if df is None or not isinstance(df, pd.DataFrame):
        return pd.DataFrame()
    if df.empty:
        return df.copy()
    if bool(df.attrs.get("_rb_time_normalized", False)):
        return df
    if "time" in df.columns:
        time_col = df["time"]
        if (
            isinstance(time_col.dtype, pd.DatetimeTZDtype)
            and bool(time_col.notna().all())
            and bool(time_col.is_monotonic_increasing)
            and bool(time_col.is_unique)
        ):
            df.attrs["_rb_time_normalized"] = True
            return df
    out = df.copy()
    if "time" not in out.columns and isinstance(out.index, pd.DatetimeIndex):
        out = out.reset_index()
        out = out.rename(columns={out.columns[0]: "time"})
    if "time" in out.columns:
        out["time"] = pd.to_datetime(out["time"], utc=True, errors="coerce")
        out = out.dropna(subset=["time"])
        out = out.sort_values("time").drop_duplicates(subset=["time"]).reset_index(drop=True)
    out.attrs["_rb_time_normalized"] = True
    return out


def _frame_cache_signature(df: Optional[pd.DataFrame], tf: str) -> Tuple[Any, ...]:
    src = _frame_with_time(df)
    if src.empty or "time" not in src.columns:
        return (_norm_timeframe(tf), 0, 0, 0, 0.0, 0.0)
    try:
        first_ts = int(pd.Timestamp(src["time"].iat[0]).timestamp())
        last_ts = int(pd.Timestamp(src["time"].iat[-1]).timestamp())
    except Exception:
        first_ts = 0
        last_ts = 0
    try:
        first_close = float(src["close"].iat[0])
    except Exception:
        first_close = 0.0
    try:
        last_close = float(src["close"].iat[-1])
    except Exception:
        last_close = 0.0
    return (
        _norm_timeframe(tf),
        int(len(src)),
        int(first_ts),
        int(last_ts),
        float(first_close),
        float(last_close),
    )


def _decision_log_method(cfg: Dict[str, Any], logger: logging.Logger) -> Any:
    src = cfg.get("strategy_blueprint", {}) if isinstance(cfg, dict) else {}
    verbose = bool(isinstance(src, dict) and src.get("verbose_decision_logs", False))
    return logger.info if verbose else logger.debug


def _blueprint_entry_anchor_mode(cfg: Dict[str, Any]) -> str:
    src = cfg.get("strategy_blueprint", {}) if isinstance(cfg, dict) else {}
    if not isinstance(src, dict):
        return "SETUP_ENTRY"
    raw = str(src.get("entry_anchor_mode", "SETUP_ENTRY") or "SETUP_ENTRY").strip().upper()
    return raw if raw in _BLUEPRINT_ENTRY_ANCHOR_MODES else "SETUP_ENTRY"


def _identity_token(value: Any, default: str = "NONE") -> str:
    text = str(value or "").strip().upper()
    return text or str(default).strip().upper() or "NONE"


def _identity_price(value: Any, *, tick_size: Any = None) -> str:
    num = _diag_float(value)
    if num is None:
        return "NA"
    tick = _diag_float(tick_size)
    if tick is not None and tick > 0:
        try:
            num = round(float(num) / float(tick)) * float(tick)
        except Exception:
            pass
    return f"{float(num):.6f}"


def _build_blueprint_rearm_key(
    *,
    symbol: str,
    side: str,
    setup: Any,
    actual_itee: Optional[ITEEResult],
    actual_avandra: Optional[AvandraResult],
    tick_size: Any,
) -> str:
    zone = getattr(setup, "entry_zone", None)
    if not isinstance(zone, dict):
        return ""
    zone_top = zone.get("top")
    zone_bottom = zone.get("bottom")
    if zone_top is None and zone_bottom is None:
        return ""
    if zone_top is None:
        zone_top = zone_bottom
    if zone_bottom is None:
        zone_bottom = zone_top
    mtf_bias = getattr(actual_itee, "mtf_bias", None) if actual_itee is not None else None
    av_metrics = getattr(actual_avandra, "metrics", None) if actual_avandra is not None else None
    return "|".join(
        [
            _identity_token(symbol, "UNKNOWN"),
            _identity_token(side, "NONE"),
            "BLUEPRINT",
            _identity_token(zone.get("tf"), "M15"),
            _identity_token(zone.get("kind"), "ENTRY"),
            _identity_price(zone_bottom, tick_size=tick_size),
            _identity_price(zone_top, tick_size=tick_size),
            _identity_token(getattr(av_metrics, "h4_zone", None), "UNKNOWN"),
            _identity_token(getattr(actual_avandra, "killzone", None), "NONE"),
            _identity_token(getattr(mtf_bias, "entry_reason", None), "UNKNOWN"),
            _identity_token(getattr(mtf_bias, "combined_bias", None), "UNKNOWN"),
        ]
    )


def _resolve_signal_bar_close_entry(
    *,
    frames_by_tf: Dict[str, pd.DataFrame],
    cfg: Dict[str, Any],
) -> Optional[float]:
    strategy_cfg = cfg.get("strategy", {}) if isinstance(cfg, dict) else {}
    preferred_tf = _norm_timeframe(strategy_cfg.get("entry_tf", "M15")) if isinstance(strategy_cfg, dict) else "M15"
    candidates: List[str] = []
    for raw_tf in (preferred_tf, "M15", "H1", "H4", "D1"):
        tf = _norm_timeframe(raw_tf)
        if tf and tf not in candidates:
            candidates.append(tf)
    for tf in candidates:
        frame = _frame_with_time(frames_by_tf.get(tf))
        if frame.empty or "close" not in frame.columns:
            continue
        try:
            close_val = float(frame["close"].iat[-1])
        except Exception:
            continue
        if math.isfinite(close_val) and close_val > 0:
            return float(close_val)
    return None


def _expected_tf_seconds(tf: str) -> int:
    return {
        "D1": 86400,
        "H4": 14400,
        "H1": 3600,
        "M15": 900,
    }.get(_norm_timeframe(tf), 0)


def _fill_minor_gaps_frame(df: Optional[pd.DataFrame], tf: str, *, max_missing: int = 3) -> pd.DataFrame:
    src = _frame_with_time(df)
    step = int(_expected_tf_seconds(tf) or 0)
    if src.empty or step <= 0 or "time" not in src.columns:
        return src

    volume_col = "volume" if "volume" in src.columns else ("tick_volume" if "tick_volume" in src.columns else None)
    delta_col = None
    for name in ("delta", "volume_delta", "delta_volume"):
        if name in src.columns:
            delta_col = name
            break

    rows: List[Dict[str, Any]] = []
    raw_rows = list(src.to_dict(orient="records"))
    for i, row in enumerate(raw_rows):
        rows.append(dict(row))
        if i >= (len(raw_rows) - 1):
            continue
        cur_t = pd.Timestamp(row["time"])
        next_t = pd.Timestamp(raw_rows[i + 1]["time"])
        diff = int((next_t - cur_t).total_seconds())
        if diff <= step:
            continue
        if diff % step != 0:
            continue
        missing = int(diff // step) - 1
        if missing <= 0 or missing > int(max_missing):
            continue
        prev_close = float(row["close"])
        for j in range(missing):
            synth_time = cur_t + pd.Timedelta(seconds=step * (j + 1))
            synth = dict(row)
            synth["time"] = synth_time
            synth["open"] = prev_close
            synth["high"] = prev_close
            synth["low"] = prev_close
            synth["close"] = prev_close
            if volume_col is not None:
                synth[volume_col] = 0.0
            if delta_col is not None:
                synth[delta_col] = 0.0
            rows.append(synth)
    out = pd.DataFrame(rows)
    if "time" in out.columns:
        out["time"] = pd.to_datetime(out["time"], utc=True, errors="coerce")
        out = out.sort_values("time").drop_duplicates(subset=["time"]).reset_index(drop=True)
    return out


def _infer_tick_size(symbol_info: Optional[Dict[str, Any]], cfg: Dict[str, Any]) -> float:
    ghost_cfg = cfg.get("ghost_sl", {}) if isinstance(cfg, dict) else {}
    if isinstance(ghost_cfg, dict):
        raw = ghost_cfg.get("tick_size")
        try:
            if raw is not None and float(raw) > 0:
                return float(raw)
        except (TypeError, ValueError):
            pass
    info = symbol_info or {}
    for key in ("tick_size", "point"):
        try:
            raw = info.get(key)
            if raw is not None and float(raw) > 0:
                return float(raw)
        except (TypeError, ValueError):
            continue
    return 0.0001


def _infer_pip_size(symbol: str, symbol_info: Optional[Dict[str, Any]], cfg: Dict[str, Any]) -> float:
    wall_cfg = cfg.get("wall_hunter", {}) if isinstance(cfg, dict) else {}
    if isinstance(wall_cfg, dict):
        by_symbol = wall_cfg.get("pip_size_by_symbol", {})
        if isinstance(by_symbol, dict):
            try:
                raw = by_symbol.get(str(symbol or "").upper())
                if raw is not None and float(raw) > 0:
                    return float(raw)
            except (TypeError, ValueError):
                pass
        try:
            raw = wall_cfg.get("pip_size")
            if raw is not None and float(raw) > 0:
                return float(raw)
        except (TypeError, ValueError):
            pass
    info = symbol_info or {}
    try:
        point = float(info.get("point"))
        digits = int(info.get("digits"))
        if point > 0:
            if digits in (3, 5):
                return point * 10.0
            return point
    except (TypeError, ValueError):
        pass
    return _infer_tick_size(symbol_info, cfg)


def _module_dicts(candles: List[Candle]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for c in candles:
        row = {
            "time": int(c.ts_utc),
            "timestamp": int(c.ts_utc),
            "open": float(c.open),
            "high": float(c.high),
            "low": float(c.low),
            "close": float(c.close),
            "volume": float(c.volume),
        }
        if c.delta is not None:
            row["delta"] = float(c.delta)
        out.append(row)
    return out


def _frame_to_bundle_candles(df: Optional[pd.DataFrame]) -> List[Candle]:
    src = _frame_with_time(df)
    if src.empty:
        return []
    volume_col = "volume" if "volume" in src.columns else ("tick_volume" if "tick_volume" in src.columns else None)
    delta_col = None
    for name in ("delta", "volume_delta", "delta_volume"):
        if name in src.columns:
            delta_col = name
            break
    if volume_col is None:
        return []
    required_cols = ["time", "open", "high", "low", "close", volume_col]
    if delta_col is not None:
        required_cols.append(delta_col)
    view = src.loc[:, required_cols]
    out: List[Candle] = []
    for row_idx, row in enumerate(view.itertuples(index=False, name=None)):
        try:
            ts = int(pd.Timestamp(row[0]).timestamp())
            delta_val = None
            if delta_col is not None and len(row) > 6 and pd.notna(row[6]):
                delta_val = float(row[6])
            out.append(
                Candle(
                    ts_utc=ts,
                    open=float(row[1]),
                    high=float(row[2]),
                    low=float(row[3]),
                    close=float(row[4]),
                    volume=float(row[5]),
                    delta=delta_val,
                )
            )
        except (TypeError, ValueError, KeyError):
            record_exception(
                "core.strategy_blueprint.runtime_bridge._frame_to_bundle_candles",
                operation="parse_row_to_candle",
                recoverable=True,
                extra={"row_index": int(row_idx)},
            )
            continue
    return out


def slice_frames_to_time(
    frames_by_tf: Dict[str, pd.DataFrame],
    bar_time: Any,
    *,
    requirements: Optional[Dict[str, int]] = None,
) -> Dict[str, pd.DataFrame]:
    if not isinstance(frames_by_tf, dict):
        return {}
    bt = pd.to_datetime(bar_time, utc=True, errors="coerce")
    if pd.isna(bt):
        return {str(k).upper(): _frame_with_time(v) for k, v in frames_by_tf.items() if isinstance(v, pd.DataFrame)}
    out: Dict[str, pd.DataFrame] = {}
    req_map = requirements if isinstance(requirements, dict) else {}
    for tf, raw_df in frames_by_tf.items():
        tf_key = _norm_timeframe(tf)
        df = _frame_with_time(raw_df)
        if df.empty or "time" not in df.columns:
            continue
        times = df["time"]
        try:
            right_idx = int(times.searchsorted(bt, side="right"))
        except Exception:
            right_idx = int((times <= bt).sum())
        if right_idx <= 0:
            continue
        req = int(req_map.get(tf_key, 0) or 0)
        if req > 0:
            left_idx = max(0, right_idx - req)
        else:
            left_idx = 0
        sliced = df.iloc[left_idx:right_idx]
        if sliced.empty:
            continue
        # Avoid reset_index copy in hot backtest path; consumers only need OHLCV rows.
        out[tf_key] = sliced
    return out


def build_data_bundle(
    *,
    symbol: str,
    frames_by_tf: Dict[str, pd.DataFrame],
    cfg: Dict[str, Any],
    symbol_info: Optional[Dict[str, Any]] = None,
    entry_price: Optional[float] = None,
    exclude_last_unclosed: bool = False,
) -> DataBundle:
    tf_map: Dict[str, List[Candle]] = {}
    for tf, frame in (frames_by_tf or {}).items():
        tf_key = _norm_timeframe(tf)
        normalized = _frame_with_time(frame)
        cache_key = _frame_cache_signature(normalized, tf_key)
        cached = _bundle_tf_cache_get(cache_key)
        if cached is not None:
            candles = list(cached)
        else:
            candles = _frame_to_bundle_candles(_fill_minor_gaps_frame(normalized, tf_key))
            if candles:
                _bundle_tf_cache_put(cache_key, candles)
        if candles:
            tf_map[tf_key] = candles
    meta = DataBundleMeta(
        tick_size=_infer_tick_size(symbol_info, cfg),
        pip_size=_infer_pip_size(symbol, symbol_info, cfg),
        exclude_last_unclosed=bool(exclude_last_unclosed),
    )
    return DataBundle(
        asset=str(symbol),
        timeframes=tf_map,
        meta=meta,
        entry_price=None if entry_price is None else float(entry_price),
    )

__all__ = [
    "build_data_bundle",
    "is_primary_strategy_enabled",
    "module_toggle_enabled",
    "signal_effective_risk_percent",
    "slice_frames_to_time",
    "snapshot_blueprint_diagnostics",
]

