"""Runtime bridge that turns blueprint module outputs into executable legacy signals."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import math
import time
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from core.avandra_v9.engine import analyze_avandra
from core.avandra_v9.models import AvandraResult
from core.exception_hygiene import record_exception
from core.itee.engine import analyze_itee
from core.itee.models import ITEEResult
from core.sl_finder_ghost.engine import compute_sl_package
from core.sl_finder_ghost.models import GhostSLResult
from core.wall_hunter.engine import analyze_4h_context
from core.wall_hunter.models import WallHunterResult
from core.order_validation import compute_rr_ratio, reanchor_levels_to_fill
from core.signal_models import Signal

from .contracts import (
    AvandraResultStub,
    Candle,
    DataBundle,
    DataBundleMeta,
    GhostSLResultStub,
    ITEEResultStub,
    WallHunterResultStub,
)
from .conflict_rules import compute_rr
from .orchestrator import BlueprintRunners, run_blueprint
from .state_machine import STATE_EXECUTE_READY


LAST_BLUEPRINT_DIAGNOSTICS: Dict[str, Any] = {}
_ITEE_RUNTIME_CACHE: Dict[Tuple[Any, ...], Tuple[Optional[ITEEResult], ITEEResultStub]] = {}
_ITEE_RUNTIME_CACHE_MAX = 4096
_BUNDLE_TF_CACHE: Dict[Tuple[Any, ...], Tuple[Candle, ...]] = {}
_BUNDLE_TF_CACHE_MAX = 16384
_BLUEPRINT_ENTRY_ANCHOR_MODES = {"SETUP_ENTRY", "SIGNAL_BAR_CLOSE"}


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


def _itee_cache_key(
    *,
    bundle: DataBundle,
    min_candles: int,
    analysis_window: int,
    d1_candles: List[Any],
    h4_candles: List[Any],
    h1_candles: List[Any],
) -> Tuple[Any, ...]:
    return (
        str(bundle.asset),
        int(id(analyze_itee)),
        int(min_candles),
        int(analysis_window),
        _tf_cache_signature(d1_candles),
        _tf_cache_signature(h4_candles),
        _tf_cache_signature(h1_candles),
    )


def _itee_cache_get(key: Tuple[Any, ...]) -> Optional[Tuple[Optional[ITEEResult], ITEEResultStub]]:
    cached = _ITEE_RUNTIME_CACHE.get(key)
    if cached is None:
        return None
    _ITEE_RUNTIME_CACHE.pop(key, None)
    _ITEE_RUNTIME_CACHE[key] = cached
    return cached


def _itee_cache_put(key: Tuple[Any, ...], value: Tuple[Optional[ITEEResult], ITEEResultStub]) -> None:
    _ITEE_RUNTIME_CACHE[key] = value
    while len(_ITEE_RUNTIME_CACHE) > int(_ITEE_RUNTIME_CACHE_MAX):
        oldest = next(iter(_ITEE_RUNTIME_CACHE))
        _ITEE_RUNTIME_CACHE.pop(oldest, None)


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


def _setup_diag_payload(setup: Optional[Any]) -> Dict[str, Any]:
    if setup is None:
        return {
            "stage_trace": [],
            "stage_timing_ms": {},
        }
    diagnostics = getattr(setup, "diagnostics", {}) or {}
    if not isinstance(diagnostics, dict):
        diagnostics = {}
    return {
        "stage_trace": list(diagnostics.get("stage_trace", []) or []),
        "stage_timing_ms": dict(diagnostics.get("stage_timing_ms", {}) or {}),
    }


def _diag_float(value: Any) -> Optional[float]:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _diag_int(value: Any) -> Optional[int]:
    try:
        if value is None:
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _diag_list_float(values: Any) -> List[Optional[float]]:
    out: List[Optional[float]] = []
    if not isinstance(values, (list, tuple)):
        return out
    for item in values:
        out.append(_diag_float(item))
    return out


def _diag_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    return {}


def _diag_setup_modules(setup: Optional[Any]) -> Dict[str, Any]:
    modules = getattr(setup, "modules", {}) if setup is not None else {}
    if not isinstance(modules, dict):
        return {}
    return modules


def _build_itee_module_snapshot(setup: Optional[Any], actual_results: Dict[str, Any]) -> Dict[str, Any]:
    modules = _diag_setup_modules(setup)
    stub = modules.get("itee")
    actual: Optional[ITEEResult] = actual_results.get("itee")
    mtf_bias = getattr(actual, "mtf_bias", None) if actual is not None else None
    return {
        "phase": str(getattr(stub, "phase", "") or ""),
        "tes": _diag_float(getattr(stub, "tes", None)),
        "labels": _diag_dict(getattr(stub, "labels", {})),
        "data_error": bool(getattr(stub, "data_error", False)),
        "choppy": bool(getattr(stub, "choppy", False)),
        "uncertain_regime": bool(getattr(stub, "uncertain_regime", False)),
        "combined_bias": str(getattr(mtf_bias, "combined_bias", "") or ""),
        "entry_ready": (
            bool(getattr(mtf_bias, "entry_ready", False))
            if mtf_bias is not None
            else None
        ),
        "entry_reason": str(getattr(mtf_bias, "entry_reason", "") or ""),
        "trend_exhaustion_score": _diag_float(getattr(actual, "trend_exhaustion_score", None)),
        "trend_phase": str(getattr(actual, "trend_phase", "") or ""),
        "cache_hit": bool(actual_results.get("itee_cache_hit", False)),
    }


def _build_avandra_module_snapshot(setup: Optional[Any], actual_results: Dict[str, Any]) -> Dict[str, Any]:
    modules = _diag_setup_modules(setup)
    stub = modules.get("avandra")
    actual: Optional[AvandraResult] = actual_results.get("avandra")
    execution = getattr(actual, "execution", None) if actual is not None else None
    trap_info = getattr(actual, "trap_info", None) if actual is not None else None
    flags = getattr(actual, "flags", None) if actual is not None else None
    metrics = getattr(actual, "metrics", None) if actual is not None else None
    return {
        "score": _diag_int(getattr(stub, "score", None)),
        "status": str(getattr(stub, "status", "") or ""),
        "side": str(getattr(stub, "side", "") or ""),
        "bias": str(getattr(actual, "bias", "") or ""),
        "trap_type": str(getattr(trap_info, "type", "") or ""),
        "h4_zone": str(getattr(metrics, "h4_zone", "") or ""),
        "entry_zone": _diag_dict(getattr(stub, "entry_zone", {})),
        "suggested_sl": _diag_float(getattr(stub, "suggested_sl", None)),
        "tp": _diag_list_float(getattr(stub, "tp", [])),
        "killzone": str(getattr(stub, "killzone", "") or ""),
        "data_error": bool(getattr(stub, "data_error", False)),
        "confidence_score": _diag_int(getattr(trap_info, "confidence_score", None)),
        "probability_pct": _diag_float(getattr(trap_info, "probability_pct", None)),
        "execution_status": str(getattr(execution, "status", "") or ""),
        "execution_side": str(getattr(execution, "side", "") or ""),
        "execution_entry": _diag_float(getattr(execution, "entry", None)),
        "execution_sl": _diag_float(getattr(execution, "sl", None)),
        "execution_tp": _diag_list_float(getattr(execution, "tp", [])),
        "execution_rr": _diag_float(getattr(execution, "rr", None)),
        "flags_reason": str(getattr(flags, "reason", "") or ""),
    }


def _ghost_tf_snapshot(tf_result: Any) -> Dict[str, Any]:
    if tf_result is None:
        return {}
    return {
        "status": str(getattr(tf_result, "status", "") or ""),
        "gate_failed": str(getattr(tf_result, "gate_failed", "") or ""),
        "sl_price": _diag_float(getattr(tf_result, "sl_price", None)),
        "anchor_level": _diag_float(getattr(tf_result, "anchor_level", None)),
    }


def _build_ghost_module_snapshot(setup: Optional[Any], actual_results: Dict[str, Any]) -> Dict[str, Any]:
    modules = _diag_setup_modules(setup)
    stub = modules.get("ghost_sl")
    actual: Optional[GhostSLResult] = actual_results.get("ghost_sl")
    return {
        "sl": _diag_float(getattr(stub, "sl", None)),
        "risk_pct": _diag_float(getattr(stub, "risk_pct", None)),
        "risk_status": str(getattr(stub, "risk_status", "") or ""),
        "data_error": bool(getattr(stub, "data_error", False)),
        "coherence_failed": _ghost_failed_coherence(actual),
        "audit_log_count": int(len(getattr(actual, "audit_log", []) or [])) if actual is not None else 0,
        "per_tf": {
            "H4": _ghost_tf_snapshot(getattr(actual, "H4", None) if actual is not None else None),
            "H1": _ghost_tf_snapshot(getattr(actual, "H1", None) if actual is not None else None),
            "M15": _ghost_tf_snapshot(getattr(actual, "M15", None) if actual is not None else None),
        },
    }


def _build_wall_module_snapshot(setup: Optional[Any], actual_results: Dict[str, Any]) -> Dict[str, Any]:
    modules = _diag_setup_modules(setup)
    stub = modules.get("wall_hunter")
    actual: Optional[WallHunterResult] = actual_results.get("wall_hunter")
    projected_path = getattr(actual, "projected_path", None) if actual is not None else None
    return {
        "pools": _diag_list_float(getattr(stub, "pools", [])),
        "poi": list(getattr(stub, "poi", []) or []),
        "targets": _diag_list_float(getattr(stub, "targets", [])),
        "data_error": bool(getattr(stub, "data_error", False)),
        "liquidity_count": int(len(getattr(actual, "liquidity_pools", []) or [])) if actual is not None else 0,
        "order_block_count": int(len(getattr(actual, "order_blocks", []) or [])) if actual is not None else 0,
        "fvg_count": int(len(getattr(actual, "fvg_zones", []) or [])) if actual is not None else 0,
        "sweep_count": int(len(getattr(actual, "sweeps", []) or [])) if actual is not None else 0,
        "projected_direction": str(getattr(projected_path, "direction", "") or ""),
        "projected_target_level": _diag_float(getattr(projected_path, "target_level", None)),
    }


def _build_module_snapshots(setup: Optional[Any], actual_results: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "itee": _build_itee_module_snapshot(setup, actual_results),
        "avandra": _build_avandra_module_snapshot(setup, actual_results),
        "ghost_sl": _build_ghost_module_snapshot(setup, actual_results),
        "wall_hunter": _build_wall_module_snapshot(setup, actual_results),
    }


def _build_orchestrator_snapshot(setup: Optional[Any]) -> Dict[str, Any]:
    if setup is None:
        return {}
    return {
        "asset": str(getattr(setup, "asset", "") or ""),
        "ts_utc": _diag_int(getattr(setup, "ts_utc", None)),
        "state": str(getattr(setup, "state", "") or ""),
        "side": str(getattr(setup, "side", "") or ""),
        "entry": _diag_float(getattr(setup, "entry", None)),
        "entry_zone": _diag_dict(getattr(setup, "entry_zone", {})),
        "sl": _diag_float(getattr(setup, "sl", None)),
        "tp": _diag_list_float(getattr(setup, "tp", [])),
        "rr": _diag_float(getattr(setup, "rr", None)),
        "size_factor": _diag_float(getattr(setup, "size_factor", None)),
        "vetoes": _diag_dict(getattr(setup, "vetoes", {})),
        "reasons": list(getattr(setup, "reasons", []) or []),
    }


def _build_emitted_signal_snapshot(signal: Optional[Signal]) -> Dict[str, Any]:
    if signal is None:
        return {}
    direction = str(getattr(signal, "direction", "") or "")
    entry = _diag_float(getattr(signal, "entry_price", None))
    sl = _diag_float(getattr(signal, "sl", None))
    tp1 = _diag_float(getattr(signal, "tp", None))
    return {
        "symbol": str(getattr(signal, "symbol", "") or ""),
        "direction": direction,
        "entry": entry,
        "sl": sl,
        "tp1": tp1,
        "rr": _diag_float(compute_rr_ratio(direction, entry, sl, tp1)),
        "confidence_score": _diag_float(getattr(signal, "confidence_score", None)),
        "risk_scale_factor": _diag_float(getattr(signal, "risk_scale_factor", None)),
        "setup_type": str(getattr(signal, "setup_type", "") or ""),
        "signal_id": str(getattr(signal, "signal_id", "") or ""),
        "rearm_key": str(getattr(signal, "rearm_key", "") or ""),
        "setup_family_key": str(getattr(signal, "setup_family_key", "") or ""),
        "entry_anchor_mode": str(getattr(signal, "entry_anchor_mode", "") or ""),
        "blueprint_killzone": str(getattr(signal, "blueprint_killzone", "") or ""),
        "blueprint_bias": str(getattr(signal, "blueprint_bias", "") or ""),
        "tp_targets": _diag_list_float(getattr(signal, "tp_targets", [])),
        "setup_rr": _diag_float(getattr(signal, "blueprint_rr", None)),
    }


def _build_final_decision_snapshot(diag_fields: Dict[str, Any]) -> Dict[str, Any]:
    emitted_signal = diag_fields.get("emitted_signal_snapshot", {})
    if not isinstance(emitted_signal, dict):
        emitted_signal = {}
    return {
        "state": str(diag_fields.get("state") or ""),
        "reason": str(diag_fields.get("reason") or ""),
        "direction": str(diag_fields.get("direction") or ""),
        "detected_count": int(diag_fields.get("detected_count", 0) or 0),
        "accepted_count": int(diag_fields.get("accepted_count", 0) or 0),
        "symbol": str(diag_fields.get("symbol") or ""),
        "bar_time": diag_fields.get("bar_time"),
        "generation_elapsed_ms": _diag_float(diag_fields.get("generation_elapsed_ms", 0.0)),
        "reasons": list(diag_fields.get("reasons", []) or []),
        "emitted_signal": emitted_signal,
    }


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
        out[tf_key] = sliced.reset_index(drop=True)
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


def _actual_itee_to_stub(result: Optional[ITEEResult]) -> ITEEResultStub:
    if result is None:
        return ITEEResultStub(
            tes=0.0,
            phase="NO_DATA",
            labels={"D1": "RANGE", "H4": "RANGE", "H1": "RANGE"},
            data_error=True,
            choppy=False,
            uncertain_regime=False,
        )
    labels = {
        "D1": str(getattr(result.per_tf.get("D1"), "label", "RANGE") if result.per_tf else "RANGE").upper(),
        "H4": str(getattr(result.per_tf.get("H4"), "label", "RANGE") if result.per_tf else "RANGE").upper(),
        "H1": str(getattr(result.per_tf.get("H1"), "label", "RANGE") if result.per_tf else "RANGE").upper(),
    }
    return ITEEResultStub(
        tes=float(result.trend_exhaustion_score),
        phase=str(result.trend_phase),
        labels=labels,
        data_error=bool(result.flags.data_error),
        choppy=bool(result.flags.choppy),
        uncertain_regime=bool(result.flags.uncertain),
    )


def _itee_expected_side(result: Optional[ITEEResult]) -> Optional[str]:
    if result is None:
        return None
    mtf_bias = getattr(result, "mtf_bias", None)
    combined_bias = str(getattr(mtf_bias, "combined_bias", "") or "").strip().upper()
    if combined_bias in {"RANGE_BULLISH_PROBE", "RANGE_BEARISH_PROBE"}:
        return None
    for raw in (
        getattr(mtf_bias, "entry_reason", None),
        getattr(mtf_bias, "combined_bias", None),
    ):
        text = str(raw or "").strip().upper()
        if text.startswith("D1_RANGE_H4_H1_"):
            return None
        if "BULLISH" in text:
            return "BUY"
        if "BEARISH" in text:
            return "SELL"
    return None


def _itee_direction_conflicts(*, result: Optional[ITEEResult], side: Any) -> bool:
    expected = _itee_expected_side(result)
    actual = str(side or "").strip().upper()
    if expected is None or actual not in {"BUY", "SELL"}:
        return False
    return actual != expected


def _avandra_h4_zone_matches_side(result: Optional[AvandraResult]) -> bool:
    if result is None:
        return False
    side = str(getattr(result.execution, "side", "") or "").strip().upper()
    zone = str(getattr(result.metrics, "h4_zone", "") or "").strip().upper()
    if side == "BUY":
        return zone == "DISCOUNT"
    if side == "SELL":
        return zone == "PREMIUM"
    return False


def _entry_zone_trade_direction_position(*, setup: Any, side: str, tolerance: float = 0.0) -> str:
    entry = _resolve_entry_from_setup(setup)
    entry_num = _diag_float(entry)
    if entry_num is None:
        return ""
    zone = _diag_dict(getattr(setup, "entry_zone", None))
    if not zone:
        return ""
    zone_top = _diag_float(zone.get("top"))
    zone_bottom = _diag_float(zone.get("bottom"))
    if zone_top is None and zone_bottom is None:
        return ""
    if zone_top is None:
        zone_top = zone_bottom
    if zone_bottom is None:
        zone_bottom = zone_top
    if zone_bottom is not None and zone_top is not None and zone_bottom > zone_top:
        zone_bottom, zone_top = zone_top, zone_bottom
    tol = max(0.0, _diag_float(tolerance) or 0.0)
    side_up = str(side or "").strip().upper()
    if side_up == "BUY":
        if zone_bottom is not None and entry_num < (float(zone_bottom) - tol):
            return "BEFORE_ZONE"
        if zone_top is not None and entry_num > (float(zone_top) + tol):
            return "BEYOND_ZONE"
        return "IN_ZONE"
    if side_up == "SELL":
        if zone_top is not None and entry_num > (float(zone_top) + tol):
            return "BEFORE_ZONE"
        if zone_bottom is not None and entry_num < (float(zone_bottom) - tol):
            return "BEYOND_ZONE"
        return "IN_ZONE"
    return ""


def _entry_is_before_setup_zone_in_trade_direction(*, setup: Any, side: str, tolerance: float = 0.0) -> bool:
    return _entry_zone_trade_direction_position(setup=setup, side=side, tolerance=tolerance) == "BEFORE_ZONE"


def _entry_is_beyond_setup_zone_in_trade_direction(*, setup: Any, side: str, tolerance: float = 0.0) -> bool:
    return _entry_zone_trade_direction_position(setup=setup, side=side, tolerance=tolerance) == "BEYOND_ZONE"


def _can_accept_explicit_d1_range_contract(
    *,
    setup: Any,
    result: Optional[ITEEResult],
    actual_avandra: Optional[AvandraResult],
    entry_zone_tolerance: float = 0.0,
) -> bool:
    if setup is None or result is None or actual_avandra is None:
        return False
    mtf_bias = getattr(result, "mtf_bias", None)
    if mtf_bias is None:
        return False
    if bool(getattr(mtf_bias, "entry_ready", False)):
        return False
    if str(getattr(mtf_bias, "D1", "") or "").strip().upper() != "RANGE":
        return False
    if str(getattr(mtf_bias, "entry_reason", "") or "").strip().upper() != "D1_RANGE":
        return False
    if bool(getattr(getattr(result, "flags", None), "uncertain", False)):
        return False
    if str(getattr(result, "trend_phase", "") or "").strip().upper() == "EXHAUSTED":
        return False
    if str(getattr(setup, "state", "") or "").strip().upper() != STATE_EXECUTE_READY:
        return False
    if str(getattr(actual_avandra.execution, "status", "") or "").strip().upper() != "SET-READY":
        return False
    if str(getattr(actual_avandra.flags, "reason", "") or "").strip().upper() != "OK":
        return False
    if not _avandra_h4_zone_matches_side(actual_avandra):
        return False
    side = str(getattr(actual_avandra.execution, "side", "") or getattr(setup, "side", "") or "").strip().upper()
    if _entry_is_before_setup_zone_in_trade_direction(setup=setup, side=side, tolerance=entry_zone_tolerance):
        return False
    if _entry_is_beyond_setup_zone_in_trade_direction(setup=setup, side=side, tolerance=entry_zone_tolerance):
        return False
    if str(getattr(result, "trend_phase", "") or "").strip().upper() == "EXHAUSTED":
        return False
    return True


def _explicit_d1_range_reject_reason(
    *,
    setup: Any,
    result: Optional[ITEEResult],
    actual_avandra: Optional[AvandraResult],
    entry_zone_tolerance: float = 0.0,
) -> str:
    if (
        result is not None
        and str(getattr(getattr(result, "mtf_bias", None), "entry_reason", "") or "").strip().upper() == "D1_RANGE"
        and bool(getattr(getattr(result, "flags", None), "uncertain", False))
    ):
        return "D1_RANGE_UNCERTAIN_REGIME"
    if (
        result is not None
        and actual_avandra is not None
        and str(getattr(getattr(result, "mtf_bias", None), "entry_reason", "") or "").strip().upper() == "D1_RANGE"
        and str(getattr(actual_avandra.execution, "status", "") or "").strip().upper() == "SET-READY"
        and str(getattr(actual_avandra.flags, "reason", "") or "").strip().upper() == "OK"
        and _avandra_h4_zone_matches_side(actual_avandra)
    ):
        side = str(getattr(actual_avandra.execution, "side", "") or getattr(setup, "side", "") or "").strip().upper()
        if _entry_is_before_setup_zone_in_trade_direction(setup=setup, side=side, tolerance=entry_zone_tolerance):
            return "D1_RANGE_ENTRY_BEFORE_ZONE"
        if _entry_is_beyond_setup_zone_in_trade_direction(setup=setup, side=side, tolerance=entry_zone_tolerance):
            return "D1_RANGE_ENTRY_BEYOND_ZONE"
        if (
            str(getattr(setup, "state", "") or "").strip().upper() == STATE_EXECUTE_READY
            and str(getattr(result, "trend_phase", "") or "").strip().upper() == "EXHAUSTED"
        ):
            return "D1_RANGE_EXHAUSTED_PHASE"
    return "D1_RANGE"


def _can_accept_wait_h4_range_contract(
    *,
    setup: Any,
    result: Optional[ITEEResult],
    actual_avandra: Optional[AvandraResult],
    actual_ghost: Optional[GhostSLResult],
) -> bool:
    if setup is None or result is None or actual_avandra is None:
        return False
    mtf_bias = getattr(result, "mtf_bias", None)
    if mtf_bias is None:
        return False
    if bool(getattr(mtf_bias, "entry_ready", False)):
        return False
    if str(getattr(mtf_bias, "entry_reason", "") or "").strip().upper() != "WAIT_H4_RANGE":
        return False
    if str(getattr(mtf_bias, "D1", "") or "").strip().upper() not in {"UP", "DOWN"}:
        return False
    if str(getattr(mtf_bias, "H4", "") or "").strip().upper() != "RANGE":
        return False
    if str(getattr(mtf_bias, "H1", "") or "").strip().upper() != "RANGE":
        return False
    if bool(getattr(getattr(result, "flags", None), "uncertain", False)):
        return False
    if str(getattr(setup, "state", "") or "").strip().upper() != STATE_EXECUTE_READY:
        return False
    if str(getattr(actual_avandra.execution, "status", "") or "").strip().upper() != "SET-READY":
        return False
    if str(getattr(actual_avandra.flags, "reason", "") or "").strip().upper() != "OK":
        return False
    if str(getattr(actual_avandra, "killzone", "") or "").strip().upper() != "ASIA":
        return False
    if not _avandra_h4_zone_matches_side(actual_avandra):
        return False
    if _ghost_failed_coherence(actual_ghost):
        return False
    return True


def _wait_h4_range_reject_reason(
    *,
    result: Optional[ITEEResult],
    actual_avandra: Optional[AvandraResult],
    actual_ghost: Optional[GhostSLResult],
) -> str:
    if (
        result is not None
        and str(getattr(getattr(result, "mtf_bias", None), "entry_reason", "") or "").strip().upper() == "WAIT_H4_RANGE"
        and _ghost_failed_coherence(actual_ghost)
    ):
        return "WAIT_H4_RANGE_GHOST_COHERENCE_FAILED"
    if (
        result is not None
        and actual_avandra is not None
        and str(getattr(getattr(result, "mtf_bias", None), "entry_reason", "") or "").strip().upper() == "WAIT_H4_RANGE"
        and str(getattr(actual_avandra.execution, "status", "") or "").strip().upper() == "SET-READY"
        and str(getattr(actual_avandra.flags, "reason", "") or "").strip().upper() == "OK"
        and _avandra_h4_zone_matches_side(actual_avandra)
        and str(getattr(actual_avandra, "killzone", "") or "").strip().upper() != "ASIA"
    ):
        return "WAIT_H4_RANGE_NON_ASIA_KILLZONE"
    return "WAIT_H4_RANGE"


def _is_entry_ready_d1_range_probe(result: Optional[ITEEResult]) -> bool:
    if result is None:
        return False
    mtf_bias = getattr(result, "mtf_bias", None)
    if mtf_bias is None:
        return False
    if not bool(getattr(mtf_bias, "entry_ready", False)):
        return False
    if str(getattr(mtf_bias, "D1", "") or "").strip().upper() != "RANGE":
        return False
    entry_reason = str(getattr(mtf_bias, "entry_reason", "") or "").strip().upper()
    return entry_reason.startswith("D1_RANGE_H4_H1_")


def _entry_ready_d1_range_probe_reject_reason(
    *,
    setup: Any,
    result: Optional[ITEEResult],
) -> str:
    if not _is_entry_ready_d1_range_probe(result):
        return ""
    side = str(getattr(setup, "side", "") or "").strip().upper()
    if side not in {"BUY", "SELL"}:
        return ""
    if _entry_is_before_setup_zone_in_trade_direction(setup=setup, side=side):
        return "D1_RANGE_PROBE_ENTRY_BEFORE_ZONE"
    if _entry_is_beyond_setup_zone_in_trade_direction(setup=setup, side=side):
        return "D1_RANGE_PROBE_ENTRY_BEYOND_ZONE"
    return ""


def _actual_avandra_to_stub(result: Optional[AvandraResult]) -> AvandraResultStub:
    if result is None:
        return AvandraResultStub(
            score=0,
            status="NO-TRADE",
            side="NONE",
            entry_zone=None,
            suggested_sl=None,
            tp=None,
            killzone="NONE",
            data_error=True,
        )
    zone = None
    if result.levels.poi_zone is not None:
        zone = {
            "top": float(result.levels.poi_zone.top),
            "bottom": float(result.levels.poi_zone.bottom),
            "tf": str(result.levels.poi_zone.tf),
            "kind": str(result.levels.poi_zone.kind),
        }
    elif result.execution.entry is not None:
        zone = {
            "top": float(result.execution.entry),
            "bottom": float(result.execution.entry),
            "tf": "M15",
            "kind": "ENTRY",
        }
    return AvandraResultStub(
        score=int(result.trap_info.confidence_score),
        status=str(result.execution.status),
        side=str(result.execution.side),
        entry_zone=zone,
        suggested_sl=None if result.execution.sl is None else float(result.execution.sl),
        tp=[float(x) if x is not None else None for x in list(result.execution.tp or [])],
        killzone=str(result.killzone),
        data_error=bool(result.flags.data_error),
    )


def _can_soft_bypass_state_gate(
    *,
    cfg: Dict[str, Any],
    setup: Any,
    actual_avandra: Optional[AvandraResult],
) -> bool:
    bp_cfg = cfg.get("strategy_blueprint", {}) if isinstance(cfg, dict) else {}
    if not isinstance(bp_cfg, dict):
        return False
    if not bool(bp_cfg.get("state_soft_entry_enabled", False)):
        return False
    state = str(getattr(setup, "state", "") or "").strip().upper()
    raw_allowed = bp_cfg.get("state_soft_entry_allowed_states", ["ARMED"])
    allowed: set[str] = set()
    if isinstance(raw_allowed, (list, tuple, set)):
        for item in raw_allowed:
            txt = str(item or "").strip().upper()
            if txt:
                allowed.add(txt)
    if state not in allowed:
        return False
    if actual_avandra is None:
        return False
    av_status = str(getattr(actual_avandra.execution, "status", "") or "").upper()
    if av_status not in {"SET-READY", "CONDITIONAL"}:
        return False
    min_score = float(bp_cfg.get("state_soft_entry_min_avandra_score", 80.0) or 80.0)
    try:
        score = float(getattr(actual_avandra.trap_info, "confidence_score", 0.0) or 0.0)
    except (TypeError, ValueError):
        score = 0.0
    if score < min_score:
        return False
    if bool(bp_cfg.get("state_soft_entry_require_side_match", True)):
        setup_side = str(getattr(setup, "side", "") or "").upper()
        av_side = str(getattr(actual_avandra.execution, "side", "") or "").upper()
        if setup_side in {"BUY", "SELL"} and av_side in {"BUY", "SELL"} and setup_side != av_side:
            return False
    return True


def _choose_ghost_sl(result: GhostSLResult) -> Optional[float]:
    for tf_name in ("M15", "H1", "H4"):
        tf_res = getattr(result, tf_name, None)
        if tf_res is None:
            continue
        sl_price = getattr(tf_res, "sl_price", None)
        if sl_price is None:
            continue
        try:
            return float(sl_price)
        except (TypeError, ValueError):
            continue
    return None


def _ghost_has_hard_data_error(result: GhostSLResult) -> bool:
    for tf_name in ("M15", "H1", "H4"):
        tf_res = getattr(result, tf_name, None)
        status = str(getattr(tf_res, "status", "") or "").upper()
        if status.startswith("ERR_"):
            return True
    return False


def _ghost_failed_coherence(result: Optional[GhostSLResult]) -> bool:
    if result is None:
        return False
    relevant = []
    for tf_name in ("M15", "H1", "H4"):
        tf_res = getattr(result, tf_name, None)
        if tf_res is not None:
            relevant.append(tf_res)
    if not relevant:
        return False
    return all(
        str(getattr(tf_res, "status", "") or "").upper() == "FAILED_COHERENCE"
        or str(getattr(tf_res, "gate_failed", "") or "").upper() == "G4"
        for tf_res in relevant
    )


def _ghost_coherence_hard_block_enabled(cfg: Dict[str, Any]) -> bool:
    bp_cfg = cfg.get("strategy_blueprint", {}) if isinstance(cfg, dict) else {}
    if not isinstance(bp_cfg, dict):
        return True
    return bool(bp_cfg.get("ghost_coherence_hard_block", True))


def _actual_ghost_to_stub(result: Optional[GhostSLResult]) -> GhostSLResultStub:
    if result is None:
        return GhostSLResultStub(sl=None, risk_pct=None, risk_status="ERROR", data_error=True)
    chosen_sl = _choose_ghost_sl(result)
    data_error = _ghost_has_hard_data_error(result)
    return GhostSLResultStub(
        sl=chosen_sl,
        risk_pct=float(result.risk_dist_pct) if result.risk_dist_pct is not None else None,
        risk_status=str(result.risk_status),
        data_error=bool(data_error),
    )


def _actual_wall_to_stub(result: Optional[WallHunterResult]) -> WallHunterResultStub:
    if result is None:
        return WallHunterResultStub(pools=[], poi=[], targets=[], data_error=True)
    pools = [float(x.price) for x in list(result.liquidity_pools or [])]
    poi: List[Dict[str, Any]] = []
    for ob in list(result.order_blocks or []):
        if str(ob.status).upper() == "ACTIVE":
            poi.append(
                {
                    "type": "ORDER_BLOCK",
                    "side": str(ob.type),
                    "top": float(ob.range_high),
                    "bottom": float(ob.range_low),
                }
            )
    for zone in list(result.fvg_zones or []):
        if str(zone.status).upper() in {"UNMITIGATED", "PARTIAL"}:
            poi.append(
                {
                    "type": "FVG",
                    "side": str(zone.type),
                    "top": float(zone.range_high),
                    "bottom": float(zone.range_low),
                }
            )
    targets: List[float] = []
    try:
        if result.projected_path.target_level is not None:
            targets.append(float(result.projected_path.target_level))
    except (TypeError, ValueError, AttributeError):
        pass
    return WallHunterResultStub(
        pools=pools,
        poi=poi,
        targets=targets,
        data_error=False,
    )


def _resolve_entry_from_setup(setup: Any) -> Optional[float]:
    try:
        if getattr(setup, "entry", None) is not None:
            return float(setup.entry)
    except (TypeError, ValueError):
        pass
    zone = getattr(setup, "entry_zone", None)
    if isinstance(zone, dict):
        try:
            return (float(zone.get("top")) + float(zone.get("bottom"))) * 0.5
        except (TypeError, ValueError):
            return None
    return None


def _levels_are_valid(side: str, entry: float, sl: float, tp: float) -> bool:
    d = str(side or "").upper()
    if d == "BUY":
        return float(sl) < float(entry) < float(tp)
    if d == "SELL":
        return float(tp) < float(entry) < float(sl)
    return False


def _choose_runtime_tp(
    *,
    side: str,
    entry: Optional[float],
    sl: Optional[float],
    tp_values: List[Any],
    min_rr_floor: float,
) -> Optional[float]:
    candidates: List[float] = []
    for raw_tp in list(tp_values or []):
        if raw_tp is None:
            continue
        try:
            tp_val = float(raw_tp)
        except (TypeError, ValueError):
            continue
        candidates.append(tp_val)
    if not candidates or entry is None or sl is None:
        return candidates[0] if candidates else None

    valid_candidates = [tp for tp in candidates if _levels_are_valid(side, float(entry), float(sl), float(tp))]
    if not valid_candidates:
        return candidates[0]

    rr_floor = float(min_rr_floor or 0.0)
    if rr_floor <= 0:
        return valid_candidates[0]

    passing: List[tuple[float, float]] = []
    for tp_val in valid_candidates:
        rr = compute_rr(side=side, entry=float(entry), sl=float(sl), tp1=float(tp_val))
        if rr is not None and float(rr) >= rr_floor:
            passing.append((float(tp_val), float(rr)))
    if passing:
        passing.sort(key=lambda item: item[1])
        return passing[0][0]
    return valid_candidates[0]


def _try_repair_levels(
    *,
    side: str,
    entry: Optional[float],
    sl: Optional[float],
    tp: Optional[float],
) -> Tuple[Optional[float], Optional[float], bool]:
    """Attempt deterministic pre-execution level repair.

    Some module combinations can produce inverted SL/TP sides for the chosen
    direction. We re-anchor distances around entry (fill==entry at this stage)
    and accept only if directional validity is restored.
    """
    if entry is None or sl is None or tp is None:
        return sl, tp, False
    if _levels_are_valid(str(side), float(entry), float(sl), float(tp)):
        return sl, tp, False
    try:
        new_sl, new_tp = reanchor_levels_to_fill(
            str(side),
            float(entry),
            float(sl),
            float(tp),
            float(entry),
        )
    except Exception:
        record_exception(
            "core.strategy_blueprint.runtime_bridge._try_repair_levels",
            operation="reanchor_levels_to_fill",
            recoverable=True,
            extra={"side": str(side), "entry": entry, "sl": sl, "tp": tp},
        )
        return sl, tp, False
    if new_sl is None or new_tp is None:
        return sl, tp, False
    if not _levels_are_valid(str(side), float(entry), float(new_sl), float(new_tp)):
        return sl, tp, False
    return float(new_sl), float(new_tp), True


def _augment_tp_candidates_with_wall_targets(
    *,
    setup: Any,
    tp_values: List[Any],
) -> List[Any]:
    out = list(tp_values or [])
    try:
        modules = getattr(setup, "modules", None)
        if not isinstance(modules, dict):
            return out
        wall = modules.get("wall_hunter")
        wall_targets = getattr(wall, "targets", None)
        if not isinstance(wall_targets, list):
            return out
        for raw in wall_targets:
            try:
                val = float(raw)
            except (TypeError, ValueError):
                continue
            if val not in out:
                out.append(val)
    except Exception:
        record_exception(
            "core.strategy_blueprint.runtime_bridge._augment_tp_candidates_with_wall_targets",
            operation="append_wall_targets",
            recoverable=True,
            extra={"has_modules": isinstance(getattr(setup, "modules", None), dict)},
        )
        return out
    return out


def _build_runners(
    cfg: Dict[str, Any],
    *,
    actual_results: Dict[str, Any],
) -> BlueprintRunners:
    itee_cfg = cfg.get("itee", {}) if isinstance(cfg, dict) else {}
    av_cfg = cfg.get("avandra", {}) if isinstance(cfg, dict) else {}
    ghost_cfg = cfg.get("ghost_sl", {}) if isinstance(cfg, dict) else {}
    wall_cfg = cfg.get("wall_hunter", {}) if isinstance(cfg, dict) else {}

    def run_itee(bundle: DataBundle) -> ITEEResultStub:
        min_candles = max(10, int((itee_cfg or {}).get("min_candles", 200)))
        analysis_window = max(10, int((itee_cfg or {}).get("analysis_window", 200)))
        d1_candles = _closed_only_candles(list(bundle.timeframes.get("D1", [])))
        h4_candles = _closed_only_candles(list(bundle.timeframes.get("H4", [])))
        h1_candles = _closed_only_candles(list(bundle.timeframes.get("H1", [])))
        if not d1_candles or not h4_candles or not h1_candles:
            actual_results["itee_cache_hit"] = False
            actual_results["itee"] = None
            return _actual_itee_to_stub(None)
        cache_key = _itee_cache_key(
            bundle=bundle,
            min_candles=min_candles,
            analysis_window=analysis_window,
            d1_candles=d1_candles,
            h4_candles=h4_candles,
            h1_candles=h1_candles,
        )
        cached = _itee_cache_get(cache_key)
        if cached is not None:
            cached_actual, cached_stub = cached
            actual_results["itee_cache_hit"] = True
            actual_results["itee"] = cached_actual
            return cached_stub
        d1 = _module_dicts(d1_candles)
        h4 = _module_dicts(h4_candles)
        h1 = _module_dicts(h1_candles)
        try:
            actual = analyze_itee(
                d1,
                h4,
                h1,
                min_candles=min_candles,
                exclude_last_candle=False,
                analysis_window=analysis_window,
            )
        except Exception:
            record_exception(
                "core.strategy_blueprint.runtime_bridge.run_itee",
                operation="analyze_itee",
                symbol=str(bundle.asset),
                timeframe="H4",
                recoverable=True,
            )
            actual_results["itee_cache_hit"] = False
            actual_results["itee"] = None
            return _actual_itee_to_stub(None)
        stub = _actual_itee_to_stub(actual)
        _itee_cache_put(cache_key, (actual, stub))
        actual_results["itee_cache_hit"] = False
        actual_results["itee"] = actual
        return stub

    def run_avandra(bundle: DataBundle) -> AvandraResultStub:
        h4 = bundle.timeframes.get("H4", []) or []
        h1 = bundle.timeframes.get("H1", []) or []
        m15 = bundle.timeframes.get("M15", []) or []
        if not h4 or not h1 or not m15:
            actual_results["avandra"] = None
            return _actual_avandra_to_stub(None)
        try:
            actual = analyze_avandra(
                str(bundle.asset),
                h4,
                h1,
                m15,
                tehran_offset_minutes=int((av_cfg or {}).get("tehran_offset_minutes", 210)),
                require_delta=bool((av_cfg or {}).get("require_delta", False)),
                exclude_last_candle=False,
                max_gap_intervals_h4=max(1, int((av_cfg or {}).get("max_gap_intervals_h4", 1))),
                max_gap_intervals_h1=max(1, int((av_cfg or {}).get("max_gap_intervals_h1", 1))),
                max_gap_intervals_m15=max(1, int((av_cfg or {}).get("max_gap_intervals_m15", 1))),
                set_ready_threshold=max(0, int((av_cfg or {}).get("set_ready_threshold", 70) or 70)),
                a_plus_threshold=max(0, int((av_cfg or {}).get("a_plus_threshold", 90) or 90)),
            )
        except Exception:
            record_exception(
                "core.strategy_blueprint.runtime_bridge.run_avandra",
                operation="analyze_avandra",
                symbol=str(bundle.asset),
                timeframe="M15",
                recoverable=True,
            )
            actual_results["avandra"] = None
            return _actual_avandra_to_stub(None)
        actual_results["avandra"] = actual
        return _actual_avandra_to_stub(actual)

    def run_ghost(bundle: DataBundle) -> GhostSLResultStub:
        h4 = _module_dicts(list(bundle.timeframes.get("H4", [])))
        h1 = _module_dicts(list(bundle.timeframes.get("H1", [])))
        m15 = _module_dicts(list(bundle.timeframes.get("M15", [])))
        tick_size = float(bundle.meta.tick_size or 0.0)
        if not h4 or not h1 or not m15 or tick_size <= 0 or bundle.entry_price is None:
            actual_results["ghost_sl"] = None
            return _actual_ghost_to_stub(None)
        try:
            actual = compute_sl_package(
                h4=h4,
                h1=h1,
                m15=m15,
                entry=float(bundle.entry_price),
                tick_size=float(tick_size),
                exclude_last_candle=False,
            )
        except Exception:
            record_exception(
                "core.strategy_blueprint.runtime_bridge.run_ghost",
                operation="compute_sl_package",
                symbol=str(bundle.asset),
                timeframe="M15",
                recoverable=True,
            )
            actual_results["ghost_sl"] = None
            return _actual_ghost_to_stub(None)
        actual_results["ghost_sl"] = actual
        return _actual_ghost_to_stub(actual)

    def run_wall(bundle: DataBundle) -> WallHunterResultStub:
        h4 = _module_dicts(_closed_only_candles(list(bundle.timeframes.get("H4", []))))
        pip_size = float(bundle.meta.pip_size or 0.0)
        if not h4 or pip_size <= 0:
            actual_results["wall_hunter"] = None
            return _actual_wall_to_stub(None)
        try:
            actual = analyze_4h_context(
                h4,
                symbol=str(bundle.asset),
                pip_size=float(pip_size),
                atr_mode=str((wall_cfg or {}).get("atr_mode", "TR")).upper(),
                top_k_liquidity=max(1, int((wall_cfg or {}).get("top_k_liquidity", 10))),
                pivot_range_min=float((wall_cfg or {}).get("pivot_range_min", 0.5)),
                bos_buffer=float((wall_cfg or {}).get("bos_buffer", 0.1)),
                fvg_merge_gap=float((wall_cfg or {}).get("fvg_merge_gap", 0.2)),
                displacement_body_sum_lookahead=int((wall_cfg or {}).get("displacement_body_sum_lookahead", 3)),
                displacement_body_sum_min=float((wall_cfg or {}).get("displacement_body_sum_min", 2.0)),
                ob_body_ratio_min=float((wall_cfg or {}).get("ob_body_ratio_min", 0.25)),
                volume_gate_mult=float((wall_cfg or {}).get("volume_gate_mult", 1.5)),
                allow_equal_sweep=bool((wall_cfg or {}).get("allow_equal_sweep", False)),
            )
        except Exception:
            record_exception(
                "core.strategy_blueprint.runtime_bridge.run_wall",
                operation="analyze_4h_context",
                symbol=str(bundle.asset),
                timeframe="H4",
                recoverable=True,
            )
            actual_results["wall_hunter"] = None
            return _actual_wall_to_stub(None)
        actual_results["wall_hunter"] = actual
        return _actual_wall_to_stub(actual)

    return BlueprintRunners(
        run_itee=run_itee,
        run_avandra=run_avandra,
        run_ghost_sl=run_ghost,
        run_wall_hunter=run_wall,
    )


def generate_blueprint_signals(
    *,
    symbol: str,
    frames_by_tf: Dict[str, pd.DataFrame],
    cfg: Dict[str, Any],
    symbol_info: Optional[Dict[str, Any]] = None,
    logger: Optional[logging.Logger] = None,
    bar_time: Optional[Any] = None,
) -> Tuple[List[Signal], Optional[Any]]:
    lg = logger or logging.getLogger(__name__)
    decision_log = _decision_log_method(cfg, lg)
    started = time.perf_counter()
    actual_results: Dict[str, Any] = {}

    def emit_diag(**kwargs: Any) -> None:
        setup = kwargs.pop("setup", None)
        payload = _setup_diag_payload(setup)
        kwargs.setdefault("stage_trace", payload.get("stage_trace", []))
        kwargs.setdefault("stage_timing_ms", payload.get("stage_timing_ms", {}))
        kwargs.setdefault("generation_elapsed_ms", round((time.perf_counter() - started) * 1000.0, 3))
        kwargs.setdefault("itee_cache_hit", bool(actual_results.get("itee_cache_hit", False)))
        kwargs.setdefault(
            "bar_time",
            (
                pd.to_datetime(bar_time, utc=True, errors="coerce").isoformat()
                if bar_time is not None and not pd.isna(pd.to_datetime(bar_time, utc=True, errors="coerce"))
                else None
            ),
        )
        kwargs.setdefault("module_snapshots", _build_module_snapshots(setup, actual_results))
        kwargs.setdefault("orchestrator_snapshot", _build_orchestrator_snapshot(setup))
        emitted_signal_snapshot = kwargs.get("emitted_signal_snapshot", {})
        if not isinstance(emitted_signal_snapshot, dict):
            emitted_signal_snapshot = {}
        kwargs["emitted_signal_snapshot"] = emitted_signal_snapshot
        kwargs.setdefault("final_decision_snapshot", _build_final_decision_snapshot(kwargs))
        _set_blueprint_diag(**kwargs)

    if not is_primary_strategy_enabled(cfg):
        emit_diag(
            detected_count=0,
            accepted_count=0,
            state="DISABLED",
            reason="BLUEPRINT_DISABLED",
            symbol=str(symbol),
        )
        return [], None

    entry_anchor_mode = _blueprint_entry_anchor_mode(cfg)
    bundle_entry_price = None
    if entry_anchor_mode == "SIGNAL_BAR_CLOSE":
        bundle_entry_price = _resolve_signal_bar_close_entry(frames_by_tf=frames_by_tf, cfg=cfg)

    bundle = build_data_bundle(
        symbol=str(symbol),
        frames_by_tf=frames_by_tf,
        cfg=cfg,
        symbol_info=symbol_info,
        entry_price=bundle_entry_price,
        exclude_last_unclosed=False,
    )
    if not bundle.timeframes:
        emit_diag(
            detected_count=0,
            accepted_count=0,
            state="NO_DATA",
            reason="EMPTY_DATA_BUNDLE",
            symbol=str(symbol),
        )
        return [], None

    runners = _build_runners(cfg, actual_results=actual_results)
    try:
        setup = run_blueprint(bundle, runners, cfg, logger=lg)
    except Exception:
        record_exception(
            "core.strategy_blueprint.runtime_bridge.generate_blueprint_signals",
            operation="run_blueprint",
            logger=lg,
            symbol=str(symbol),
            timeframe="M15",
            recoverable=True,
        )
        emit_diag(
            detected_count=0,
            accepted_count=0,
            state="ERROR",
            reason="ORCHESTRATOR_EXCEPTION",
            symbol=str(symbol),
        )
        return [], None
    if setup is None:
        emit_diag(
            detected_count=0,
            accepted_count=0,
            state="DISABLED",
            reason="NO_SETUP",
            symbol=str(symbol),
            setup=setup,
        )
        return [], None

    actual_itee: Optional[ITEEResult] = actual_results.get("itee")
    actual_avandra: Optional[AvandraResult] = actual_results.get("avandra")
    actual_ghost: Optional[GhostSLResult] = actual_results.get("ghost_sl")
    setup_side = str(getattr(setup, "side", "NONE") or "").upper()

    if _itee_direction_conflicts(result=actual_itee, side=setup_side):
        expected_side = _itee_expected_side(actual_itee) or "NONE"
        emit_diag(
            detected_count=1,
            accepted_count=0,
            state=str(setup.state),
            reason="ITEE_DIRECTION_CONFLICT",
            symbol=str(symbol),
            direction=str(setup_side),
            reasons=list(getattr(setup, "reasons", []) or []),
            setup=setup,
        )
        decision_log(
            "[BLUEPRINT] symbol=%s no-signal: itee direction conflict expected=%s actual=%s bias=%s",
            symbol,
            expected_side,
            setup_side,
            getattr(actual_itee.mtf_bias, "combined_bias", "UNKNOWN") if actual_itee is not None else "UNKNOWN",
        )
        return [], setup

    if actual_itee is not None and not bool(actual_itee.mtf_bias.entry_ready):
        entry_reason = str(getattr(actual_itee.mtf_bias, "entry_reason", "WAIT"))
        entry_zone_tolerance = float(bundle.meta.tick_size or 0.0) if entry_anchor_mode == "SIGNAL_BAR_CLOSE" else 0.0
        if entry_reason == "D1_RANGE":
            if not _can_accept_explicit_d1_range_contract(
                setup=setup,
                result=actual_itee,
                actual_avandra=actual_avandra,
                entry_zone_tolerance=entry_zone_tolerance,
            ):
                reject_reason = _explicit_d1_range_reject_reason(
                    setup=setup,
                    result=actual_itee,
                    actual_avandra=actual_avandra,
                    entry_zone_tolerance=entry_zone_tolerance,
                )
                emit_diag(
                    detected_count=1,
                    accepted_count=0,
                    state=str(setup.state),
                    reason=reject_reason,
                    symbol=str(symbol),
                    reasons=list(getattr(setup, "reasons", []) or []),
                    setup=setup,
                )
                decision_log(
                    "[BLUEPRINT] symbol=%s no-signal: itee entry gate blocked reason=%s bias=%s",
                    symbol,
                    reject_reason,
                    getattr(actual_itee.mtf_bias, "combined_bias", "UNKNOWN"),
                )
                return [], setup
            decision_log(
                "[BLUEPRINT] symbol=%s explicit d1-range contract accepted side=%s zone=%s avandra_score=%s",
                symbol,
                str(getattr(actual_avandra.execution, "side", "NONE") if actual_avandra is not None else "NONE"),
                str(getattr(actual_avandra.metrics, "h4_zone", "UNKNOWN") if actual_avandra is not None else "UNKNOWN"),
                getattr(actual_avandra.trap_info, "confidence_score", None) if actual_avandra is not None else None,
            )
        elif entry_reason == "WAIT_H4_RANGE":
            if not _can_accept_wait_h4_range_contract(
                setup=setup,
                result=actual_itee,
                actual_avandra=actual_avandra,
                actual_ghost=actual_ghost,
            ):
                reject_reason = _wait_h4_range_reject_reason(
                    result=actual_itee,
                    actual_avandra=actual_avandra,
                    actual_ghost=actual_ghost,
                )
                emit_diag(
                    detected_count=1,
                    accepted_count=0,
                    state=str(setup.state),
                    reason=reject_reason,
                    symbol=str(symbol),
                    reasons=list(getattr(setup, "reasons", []) or []),
                    setup=setup,
                )
                decision_log(
                    "[BLUEPRINT] symbol=%s no-signal: wait_h4_range contract blocked reason=%s bias=%s",
                    symbol,
                    reject_reason,
                    getattr(actual_itee.mtf_bias, "combined_bias", "UNKNOWN"),
                )
                return [], setup
            decision_log(
                "[BLUEPRINT] symbol=%s explicit wait_h4_range contract accepted side=%s killzone=%s avandra_score=%s",
                symbol,
                str(getattr(actual_avandra.execution, "side", "NONE") if actual_avandra is not None else "NONE"),
                str(getattr(actual_avandra, "killzone", "UNKNOWN") if actual_avandra is not None else "UNKNOWN"),
                getattr(actual_avandra.trap_info, "confidence_score", None) if actual_avandra is not None else None,
            )
        else:
            emit_diag(
                detected_count=1,
                accepted_count=0,
                state=str(setup.state),
                reason=entry_reason,
                symbol=str(symbol),
                reasons=list(getattr(setup, "reasons", []) or []),
                setup=setup,
            )
            decision_log(
                "[BLUEPRINT] symbol=%s no-signal: itee entry gate blocked reason=%s bias=%s",
                symbol,
                entry_reason,
                getattr(actual_itee.mtf_bias, "combined_bias", "UNKNOWN"),
            )
            return [], setup

    ghost_coherence_failed = _ghost_failed_coherence(actual_ghost)
    if ghost_coherence_failed:
        if _ghost_coherence_hard_block_enabled(cfg):
            emit_diag(
                detected_count=1,
                accepted_count=0,
                state=str(setup.state),
                reason="GHOST_COHERENCE_FAILED",
                symbol=str(symbol),
                reasons=list(getattr(setup, "reasons", []) or []),
                setup=setup,
            )
            decision_log(
                "[BLUEPRINT] symbol=%s no-signal: ghost coherence blocked side=%s",
                symbol,
                getattr(setup, "side", "NONE"),
            )
            return [], setup
        decision_log(
            "[BLUEPRINT] symbol=%s soft-bypass ghost coherence side=%s",
            symbol,
            getattr(setup, "side", "NONE"),
        )

    if str(setup.state) != STATE_EXECUTE_READY:
        if _can_soft_bypass_state_gate(
            cfg=cfg,
            setup=setup,
            actual_avandra=actual_avandra,
        ):
            decision_log(
                "[BLUEPRINT] symbol=%s soft-bypass state gate state=%s avandra_score=%s",
                symbol,
                str(setup.state),
                getattr(actual_avandra.trap_info, "confidence_score", None) if actual_avandra is not None else None,
            )
        else:
            av_status = None
            av_score = None
            av_reason = None
            av_side = None
            if actual_avandra is not None:
                av_status = getattr(actual_avandra.execution, "status", None)
                av_score = getattr(actual_avandra.trap_info, "confidence_score", None)
                av_reason = getattr(actual_avandra.flags, "reason", None)
                av_side = getattr(actual_avandra.execution, "side", None)
            emit_diag(
                detected_count=1,
                accepted_count=0,
                state=str(setup.state),
                reason="STATE_NOT_EXECUTE_READY",
                symbol=str(symbol),
                reasons=list(getattr(setup, "reasons", []) or []),
                setup=setup,
            )
            decision_log(
                "[BLUEPRINT] symbol=%s no-signal: state=%s reasons=%s avandra_status=%s avandra_score=%s avandra_side=%s avandra_reason=%s",
                symbol,
                setup.state,
                ",".join(list(setup.reasons or [])[:6]) or "NONE",
                av_status,
                av_score,
                av_side,
                av_reason,
            )
            return [], setup

    probe_reject_reason = _entry_ready_d1_range_probe_reject_reason(
        setup=setup,
        result=actual_itee,
    )
    if probe_reject_reason:
        emit_diag(
            detected_count=1,
            accepted_count=0,
            state=str(setup.state),
            reason=probe_reject_reason,
            symbol=str(symbol),
            reasons=list(getattr(setup, "reasons", []) or []),
            setup=setup,
        )
        decision_log(
            "[BLUEPRINT] symbol=%s no-signal: d1-range probe entry blocked reason=%s bias=%s",
            symbol,
            probe_reject_reason,
            getattr(actual_itee.mtf_bias, "combined_bias", "UNKNOWN") if actual_itee is not None else "UNKNOWN",
        )
        return [], setup

    entry = _resolve_entry_from_setup(setup)
    sl = None if getattr(setup, "sl", None) is None else float(setup.sl)
    tp_values = list(getattr(setup, "tp", []) or [])
    tp_values = _augment_tp_candidates_with_wall_targets(setup=setup, tp_values=tp_values)
    side = setup_side
    strategy_cfg = cfg.get("strategy", {}) if isinstance(cfg, dict) else {}
    rr_floor = float(strategy_cfg.get("min_rr_quality_floor", 0.0) or 0.0)
    tp1 = _choose_runtime_tp(
        side=side,
        entry=None if entry is None else float(entry),
        sl=sl,
        tp_values=tp_values,
        min_rr_floor=rr_floor,
    )
    repaired = False
    sl, tp1, repaired = _try_repair_levels(
        side=side,
        entry=None if entry is None else float(entry),
        sl=sl,
        tp=tp1,
    )
    if repaired:
        decision_log(
            "[BLUEPRINT] symbol=%s repaired levels side=%s entry=%s sl=%s tp1=%s",
            symbol,
            side,
            entry,
            sl,
            tp1,
        )

    if entry is None or sl is None or tp1 is None or side not in {"BUY", "SELL"}:
        emit_diag(
            detected_count=1,
            accepted_count=0,
            state=str(setup.state),
            reason="INCOMPLETE_LEVELS",
            symbol=str(symbol),
            reasons=list(getattr(setup, "reasons", []) or []),
            setup=setup,
        )
        decision_log(
            "[BLUEPRINT] symbol=%s no-signal: incomplete levels side=%s entry=%s sl=%s tp1=%s",
            symbol,
            side,
            entry,
            sl,
            tp1,
        )
        return [], setup

    if not _levels_are_valid(side, float(entry), float(sl), float(tp1)):
        emit_diag(
            detected_count=1,
            accepted_count=0,
            state=str(setup.state),
            reason="INVALID_LEVELS",
            symbol=str(symbol),
            reasons=list(getattr(setup, "reasons", []) or []),
            setup=setup,
        )
        lg.warning(
            "[BLUEPRINT] symbol=%s invalid levels side=%s entry=%s sl=%s tp1=%s",
            symbol,
            side,
            entry,
            sl,
            tp1,
        )
        return [], setup

    signal = Signal(
        symbol=str(symbol),
        direction="buy" if side == "BUY" else "sell",
        entry_price=float(entry),
        sl=float(sl),
        tp=float(tp1),
        confidence_score=float(getattr(actual_avandra.trap_info, "confidence_score", 0.0) if actual_avandra is not None else 0.0),
        setup_type="BLUEPRINT",
        setup_level=float(entry),
        signal_idx=None,
        signal_time=(
            pd.to_datetime(bar_time, utc=True, errors="coerce")
            if bar_time is not None
            else datetime.fromtimestamp(int(setup.ts_utc), tz=timezone.utc)
        ),
    )
    setattr(signal, "signal_id", f"bp-{symbol}-{int(setup.ts_utc)}-{side.lower()}")
    setattr(signal, "size_factor", float(getattr(setup, "size_factor", 1.0) or 1.0))
    setattr(signal, "risk_scale_factor", float(getattr(setup, "size_factor", 1.0) or 1.0))
    setattr(signal, "blueprint_state", str(setup.state))
    setattr(signal, "blueprint_reasons", list(getattr(setup, "reasons", []) or []))
    setattr(signal, "blueprint_rr", getattr(setup, "rr", None))
    setattr(signal, "tp_targets", list(tp_values))
    setattr(signal, "entry_anchor_mode", str(entry_anchor_mode))
    if actual_avandra is not None:
        setattr(signal, "blueprint_killzone", str(actual_avandra.killzone))
    if actual_itee is not None:
        setattr(signal, "blueprint_bias", str(actual_itee.mtf_bias.combined_bias))
    stable_rearm_key = _build_blueprint_rearm_key(
        symbol=str(symbol),
        side=side,
        setup=setup,
        actual_itee=actual_itee,
        actual_avandra=actual_avandra,
        tick_size=getattr(bundle.meta, "tick_size", None),
    )
    if stable_rearm_key:
        setattr(signal, "rearm_key", stable_rearm_key)
        setattr(signal, "setup_family_key", stable_rearm_key)
    emitted_signal_snapshot = _build_emitted_signal_snapshot(signal)

    emit_diag(
        detected_count=1,
        accepted_count=1,
        state=str(setup.state),
        reason="SIGNAL_ACCEPTED",
        symbol=str(symbol),
        direction=str(side),
        reasons=list(getattr(setup, "reasons", []) or []),
        emitted_signal_snapshot=emitted_signal_snapshot,
        setup=setup,
    )

    decision_log(
        "[BLUEPRINT] symbol=%s signal=%s entry=%.5f sl=%.5f tp1=%.5f score=%.1f size_factor=%.2f",
        symbol,
        side,
        float(entry),
        float(sl),
        float(tp1),
        float(getattr(signal, "confidence_score", 0.0) or 0.0),
        float(getattr(signal, "risk_scale_factor", 1.0) or 1.0),
    )
    return [signal], setup


def generate_runtime_signals(
    *,
    symbol: str,
    frames_by_tf: Dict[str, pd.DataFrame],
    cfg: Dict[str, Any],
    symbol_info: Optional[Dict[str, Any]] = None,
    logger: Optional[logging.Logger] = None,
    bar_time: Optional[Any] = None,
) -> Tuple[List[Signal], Optional[Any]]:
    lg = logger or logging.getLogger(__name__)
    if not is_primary_strategy_enabled(cfg):
        _set_blueprint_diag(
            detected_count=0,
            accepted_count=0,
            state="DISABLED",
            reason="BLUEPRINT_DISABLED",
            symbol=str(symbol),
        )
        lg.warning("[BLUEPRINT] symbol=%s primary strategy disabled; legacy signal path is retired", symbol)
        return [], None
    bp_cfg = cfg.get("strategy_blueprint", {}) if isinstance(cfg, dict) else {}
    engine_version = str(bp_cfg.get("engine_version", "v1") or "v1").strip().lower()
    if engine_version == "v1":
        return generate_blueprint_signals(
            symbol=symbol,
            frames_by_tf=frames_by_tf,
            cfg=cfg,
            symbol_info=symbol_info,
            logger=lg,
            bar_time=bar_time,
        )

    from core.strategy_blueprint_v2.runtime import generate_blueprint_signals_v2
    from core.strategy_blueprint_v2.telemetry import build_shadow_diff

    if engine_version == "v2_active":
        try:
            v2_signals, v2_setup, v2_diag = generate_blueprint_signals_v2(
                symbol=symbol,
                frames_by_tf=frames_by_tf,
                cfg=cfg,
                symbol_info=symbol_info,
                logger=lg,
                bar_time=bar_time,
            )
        except Exception:
            record_exception(
                "core.strategy_blueprint.runtime_bridge.generate_runtime_signals",
                operation="generate_blueprint_signals_v2_active",
                logger=lg,
                symbol=str(symbol),
                timeframe="M15",
                recoverable=True,
            )
            _set_blueprint_diag(
                detected_count=0,
                accepted_count=0,
                state="ERROR",
                reason="BLUEPRINT_V2_EXCEPTION",
                symbol=str(symbol),
                engine_version="v2_active",
            )
            return [], None
        _set_blueprint_diag(
            detected_count=1 if v2_setup is not None else 0,
            accepted_count=len(v2_signals or []),
            state=str(getattr(v2_setup, "status", "NO_TRADE") or "NO_TRADE"),
            reason="SIGNAL_ACCEPTED" if v2_signals else ",".join(list(getattr(v2_setup, "reasons", []) or [])[:3]) or "NO_TRADE",
            symbol=str(symbol),
            engine_version="v2_active",
            fusion=v2_diag,
            module_snapshots=(v2_diag or {}).get("context", {}),
            orchestrator_snapshot=(v2_diag or {}).get("setup", {}),
            emitted_signal_snapshot=(v2_diag or {}).get("emitted_signal_snapshot", {}),
            final_decision_snapshot=(v2_diag or {}).get("setup", {}),
        )
        return v2_signals, v2_setup

    if engine_version == "v2_shadow":
        v1_signals, v1_setup = generate_blueprint_signals(
            symbol=symbol,
            frames_by_tf=frames_by_tf,
            cfg=cfg,
            symbol_info=symbol_info,
            logger=lg,
            bar_time=bar_time,
        )
        v1_diag = snapshot_blueprint_diagnostics() or {}
        try:
            v2_signals, v2_setup, v2_diag = generate_blueprint_signals_v2(
                symbol=symbol,
                frames_by_tf=frames_by_tf,
                cfg=cfg,
                symbol_info=symbol_info,
                logger=lg,
                bar_time=bar_time,
            )
            shadow_diff = build_shadow_diff(
                v1_signals=v1_signals,
                v2_signals=v2_signals,
                v1_state=str(getattr(v1_setup, "state", "") or ""),
                v2_setup=v2_setup,
            )
        except Exception:
            record_exception(
                "core.strategy_blueprint.runtime_bridge.generate_runtime_signals",
                operation="generate_blueprint_signals_v2_shadow",
                logger=lg,
                symbol=str(symbol),
                timeframe="M15",
                recoverable=True,
            )
            v2_signals, v2_setup, v2_diag = [], None, {"engine_version": "v2", "shadow_error": True}
            shadow_diff = {"shadow_error": True}
        merged = dict(v1_diag)
        merged["engine_version"] = "v2_shadow"
        merged["shadow_v1"] = v1_diag
        merged["shadow_v2"] = v2_diag
        merged["shadow_diff"] = shadow_diff
        _set_blueprint_diag(**merged)
        return v1_signals, v1_setup

    return generate_blueprint_signals(
        symbol=symbol,
        frames_by_tf=frames_by_tf,
        cfg=cfg,
        symbol_info=symbol_info,
        logger=lg,
        bar_time=bar_time,
    )


__all__ = [
    "build_data_bundle",
    "generate_blueprint_signals",
    "generate_runtime_signals",
    "is_primary_strategy_enabled",
    "module_toggle_enabled",
    "signal_effective_risk_percent",
    "slice_frames_to_time",
    "snapshot_blueprint_diagnostics",
]
