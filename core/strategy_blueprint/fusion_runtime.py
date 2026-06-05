"""Runtime entry for blueprint v2."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from core.avandra_v9.engine import analyze_avandra
from core.avandra_v9.models import AvandraResult
from core.exception_hygiene import record_exception
from core.itee.engine import analyze_itee
from core.itee.models import ITEEResult
from core.signal_models import Signal
from core.sl_finder_ghost.engine import compute_sl_package
from core.sl_finder_ghost.models import GhostSLResult
from core.strategy_blueprint.contracts import DataBundle
from core.strategy_blueprint.validation import sanitize_data_bundle
from core.wall_hunter.engine import analyze_4h_context
from core.wall_hunter.models import WallHunterResult

from .adapters import adapt_avandra, adapt_ghost, adapt_itee, adapt_wall
from .fusion_contracts import FusionContext, FusionDiagnostics, FusionSetup
from .fusion import fuse_context
from .fusion_telemetry import build_emitted_signal_snapshot

_MODULE_DICT_CACHE: Dict[Tuple[Any, ...], Tuple[Dict[str, Any], ...]] = {}
_MODULE_DICT_CACHE_MAX = 8192
_ITEE_RESULT_CACHE: Dict[Tuple[Any, ...], ITEEResult] = {}
_ITEE_RESULT_CACHE_MAX = 4096
_WALL_RESULT_CACHE: Dict[Tuple[Any, ...], WallHunterResult] = {}
_WALL_RESULT_CACHE_MAX = 4096


def _full_v2_diagnostics_enabled(cfg: Dict[str, Any]) -> bool:
    bp_cfg = cfg.get("strategy_blueprint", {}) if isinstance(cfg, dict) else {}
    if not isinstance(bp_cfg, dict):
        return True
    return bool(bp_cfg.get("candle_audit_enabled", True))


def _norm_timeframe(raw: Any) -> str:
    return str(raw or "").strip().upper()


def _candle_ts(raw: Any) -> int:
    try:
        return int(getattr(raw, "ts_utc", 0) or 0)
    except Exception:
        return 0


def _candle_close(raw: Any) -> float:
    try:
        return float(getattr(raw, "close", 0.0) or 0.0)
    except Exception:
        return 0.0


def _candle_volume(raw: Any) -> float:
    try:
        return float(getattr(raw, "volume", 0.0) or 0.0)
    except Exception:
        return 0.0


def _diag_float(value: Any) -> Optional[float]:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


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


def _parse_entry_zone_source(source: Any) -> tuple[str, str]:
    text = str(source or "").strip().upper()
    if text.startswith("AVANDRA_"):
        parts = [part for part in text.split("_") if part]
        tf_name = parts[1] if len(parts) >= 2 else "M15"
        kind_name = "_".join(parts[2:]) if len(parts) >= 3 else "ENTRY"
        return _identity_token(tf_name, "M15"), _identity_token(kind_name, "ENTRY")
    return _identity_token(text, "M15"), _identity_token(text, "ENTRY")


def _build_v2_rearm_key(
    *,
    symbol: str,
    side: str,
    setup: FusionSetup,
    actual_itee: Optional[ITEEResult],
    actual_avandra: Optional[AvandraResult],
    tick_size: Any,
) -> str:
    zone = getattr(setup, "entry_zone", None)
    if zone is None and not list(getattr(setup, "tp", []) or []):
        return ""
    zone_tf, zone_kind = _parse_entry_zone_source(getattr(zone, "source", None))
    mtf_bias = getattr(actual_itee, "mtf_bias", None) if actual_itee is not None else None
    av_metrics = getattr(actual_avandra, "metrics", None) if actual_avandra is not None else None
    primary_tp = None
    for candidate in list(getattr(setup, "tp", []) or []):
        if candidate is not None:
            primary_tp = candidate
            break
    primary_tp_source = "NONE"
    for source in list(getattr(setup, "tp_sources", []) or []):
        text = str(source or "").strip().upper()
        if text and text != "NONE":
            primary_tp_source = text
            break
    if primary_tp is not None:
        geometry_token = _identity_price(primary_tp, tick_size=tick_size)
    elif zone is not None:
        zone_top = getattr(zone, "top", None)
        zone_bottom = getattr(zone, "bottom", None)
        if zone_top is None and zone_bottom is None:
            return ""
        if zone_top is None:
            zone_top = zone_bottom
        if zone_bottom is None:
            zone_bottom = zone_top
        midpoint = (float(zone_top) + float(zone_bottom)) * 0.5
        geometry_token = _identity_price(midpoint, tick_size=tick_size)
    else:
        return ""
    return "|".join(
        [
            _identity_token(symbol, "UNKNOWN"),
            _identity_token(side, "NONE"),
            "BLUEPRINT_V2",
            zone_tf,
            zone_kind,
            _identity_token(str(getattr(setup, "regime_class", None) or "UNKNOWN"), "UNKNOWN"),
            _identity_token(primary_tp_source, "NONE"),
            geometry_token,
            _identity_token(getattr(av_metrics, "h4_zone", None), "UNKNOWN"),
            _identity_token(getattr(actual_avandra, "killzone", None), "NONE"),
            _identity_token(getattr(mtf_bias, "entry_reason", None), "UNKNOWN"),
            _identity_token(getattr(mtf_bias, "combined_bias", None), "UNKNOWN"),
        ]
    )


_ITEE_HINT_READY_REASONS = frozenset(
    {
        "TREND_ALIGNED",
        "H1_FLIP_CONFIRMED",
        "D1_RANGE_H4_H1_BULLISH",
        "D1_RANGE_H4_H1_BEARISH",
        "D1_H1_BULLISH_H4_RANGE",
        "D1_H1_BEARISH_H4_RANGE",
    }
)


def _itee_direction_hint_allowed(itee_ctx: Any) -> bool:
    permission = str(getattr(itee_ctx, "permission_state", "BLOCKED") or "BLOCKED").upper()
    side = str(getattr(itee_ctx, "allowed_side", "NONE") or "NONE").upper()
    if side not in {"BUY", "SELL"}:
        return False
    if permission == "ALLOWED":
        return True
    if permission != "CONDITIONAL":
        return False
    raw = getattr(itee_ctx, "raw", None)
    mtf = getattr(raw, "mtf_bias", None) if raw is not None else None
    if not bool(getattr(mtf, "entry_ready", False)):
        return False
    entry_reason = str(getattr(itee_ctx, "entry_reason", "") or "").strip().upper()
    return entry_reason in _ITEE_HINT_READY_REASONS


def _closed_only_candles(candles: List[Any], *, exclude_last: bool = True) -> List[Any]:
    seq = list(candles or [])
    if not exclude_last:
        return seq
    if len(seq) <= 1:
        return []
    return seq[:-1]


def _candles_signature(candles: List[Any]) -> Tuple[int, int, int, float, float]:
    if not candles:
        return (0, 0, 0, 0.0, 0.0)
    first = candles[0]
    last = candles[-1]
    return (
        int(len(candles)),
        int(_candle_ts(first)),
        int(_candle_ts(last)),
        float(_candle_close(last)),
        float(_candle_volume(last)),
    )


def _cache_get(cache: Dict[Tuple[Any, ...], Any], key: Tuple[Any, ...]) -> Optional[Any]:
    cached = cache.get(key)
    if cached is None:
        return None
    cache.pop(key, None)
    cache[key] = cached
    return cached


def _cache_put(cache: Dict[Tuple[Any, ...], Any], key: Tuple[Any, ...], value: Any, max_size: int) -> None:
    cache[key] = value
    while len(cache) > int(max_size):
        oldest = next(iter(cache))
        cache.pop(oldest, None)


def _module_dicts(candles: List[Any], *, cache_namespace: str) -> List[Dict[str, Any]]:
    key = (str(cache_namespace),) + _candles_signature(candles)
    cached = _cache_get(_MODULE_DICT_CACHE, key)
    if cached is not None:
        return list(cached)
    out: List[Dict[str, Any]] = []
    for candle in list(candles or []):
        row = {
            "time": int(getattr(candle, "ts_utc", 0) or 0),
            "timestamp": int(getattr(candle, "ts_utc", 0) or 0),
            "open": float(getattr(candle, "open", 0.0) or 0.0),
            "high": float(getattr(candle, "high", 0.0) or 0.0),
            "low": float(getattr(candle, "low", 0.0) or 0.0),
            "close": float(getattr(candle, "close", 0.0) or 0.0),
            "volume": float(getattr(candle, "volume", 0.0) or 0.0),
        }
        delta = getattr(candle, "delta", None)
        if delta is not None:
            row["delta"] = float(delta)
        out.append(row)
    _cache_put(_MODULE_DICT_CACHE, key, tuple(out), _MODULE_DICT_CACHE_MAX)
    return out


def _resolve_signal_bar_close_entry(frames_by_tf: Dict[str, pd.DataFrame], cfg: Dict[str, Any]) -> Optional[float]:
    strategy_cfg = cfg.get("strategy", {}) if isinstance(cfg, dict) else {}
    preferred = _norm_timeframe(strategy_cfg.get("entry_tf", "M15"))
    tried: List[str] = []
    for tf_name in (preferred, "M15", "H1", "H4", "D1"):
        tf = _norm_timeframe(tf_name)
        if tf in tried:
            continue
        tried.append(tf)
        frame = frames_by_tf.get(tf)
        if frame is None or frame.empty or "close" not in frame.columns:
            continue
        try:
            return float(frame["close"].iat[-1])
        except Exception:
            continue
    return None


def _ts_from_bundle(bundle: DataBundle) -> int:
    best = 0
    for candles in list((bundle.timeframes or {}).values()):
        if candles:
            best = max(best, int(getattr(candles[-1], "ts_utc", 0) or 0))
    return int(best)


def _actual_module_results(
    bundle: DataBundle,
    cfg: Dict[str, Any],
    *,
    logger: logging.Logger,
) -> Tuple[Optional[ITEEResult], Optional[AvandraResult], Optional[GhostSLResult], Optional[WallHunterResult]]:
    itee_cfg = cfg.get("itee", {}) if isinstance(cfg, dict) else {}
    av_cfg = cfg.get("avandra", {}) if isinstance(cfg, dict) else {}
    wall_cfg = cfg.get("wall_hunter", {}) if isinstance(cfg, dict) else {}

    d1_candles = list(bundle.timeframes.get("D1", []))
    h4_candles = list(bundle.timeframes.get("H4", []))
    h1_candles = list(bundle.timeframes.get("H1", []))
    m15_candles = list(bundle.timeframes.get("M15", []))
    itee_exclude_last = bool((itee_cfg or {}).get("exclude_last_candle", True))
    # ITEE و Wall Hunter باید فقط با شمع‌های بسته کار کنند (وقتی exclude_last_candle فعال است).
    itee_d1_candles = _closed_only_candles(d1_candles, exclude_last=itee_exclude_last)
    itee_h4_candles = _closed_only_candles(h4_candles, exclude_last=itee_exclude_last)
    itee_h1_candles = _closed_only_candles(h1_candles, exclude_last=itee_exclude_last)
    wall_h4_candles = _closed_only_candles(h4_candles, exclude_last=True)

    d1 = _module_dicts(itee_d1_candles, cache_namespace="ITEE_D1_CLOSED")
    h4 = _module_dicts(itee_h4_candles, cache_namespace="ITEE_H4_CLOSED")
    h1 = _module_dicts(itee_h1_candles, cache_namespace="ITEE_H1_CLOSED")
    m15 = _module_dicts(m15_candles, cache_namespace="M15")

    itee_actual: Optional[ITEEResult] = None
    av_actual: Optional[AvandraResult] = None
    ghost_actual: Optional[GhostSLResult] = None
    wall_actual: Optional[WallHunterResult] = None
    itee_direction_hint = "NONE"

    itee_min_candles = max(200, int((itee_cfg or {}).get("min_candles", 200) or 200))
    cfg_analysis_window = int((itee_cfg or {}).get("analysis_window", 0) or 0)
    cfg_recommended = int((itee_cfg or {}).get("recommended_candles", 0) or 0)
    if cfg_analysis_window > 0:
        itee_analysis_window = max(itee_min_candles, cfg_analysis_window)
    elif cfg_recommended > 0:
        itee_analysis_window = max(itee_min_candles, cfg_recommended)
    else:
        itee_analysis_window = max(itee_min_candles, 500)

    try:
        if d1 and h4 and h1:
            itee_key = (
                str(bundle.asset),
                int(itee_min_candles),
                int(itee_analysis_window),
                _candles_signature(itee_d1_candles),
                _candles_signature(itee_h4_candles),
                _candles_signature(itee_h1_candles),
            )
            itee_actual = _cache_get(_ITEE_RESULT_CACHE, itee_key)
            if itee_actual is None:
                itee_actual = analyze_itee(
                    d1,
                    h4,
                    h1,
                    min_candles=itee_min_candles,
                    exclude_last_candle=False,
                    analysis_window=itee_analysis_window,
                )
                _cache_put(_ITEE_RESULT_CACHE, itee_key, itee_actual, _ITEE_RESULT_CACHE_MAX)
            if itee_actual is not None:
                itee_ctx = adapt_itee(itee_actual)
                if _itee_direction_hint_allowed(itee_ctx):
                    itee_direction_hint = str(getattr(itee_ctx, "allowed_side", "NONE")).upper()
    except Exception:
        record_exception(
            "core.strategy_blueprint.fusion_runtime._actual_module_results",
            operation="analyze_itee",
            recoverable=True,
            logger=logger,
            symbol=str(bundle.asset),
        )

    try:
        if h4 and h1 and m15:
            av_set_ready_threshold = int((av_cfg or {}).get("set_ready_threshold", 70) or 70)
            av_a_plus_threshold = int((av_cfg or {}).get("a_plus_threshold", 90) or 90)
            av_actual = analyze_avandra(
                str(bundle.asset),
                h4,
                h1,
                m15,
                tehran_offset_minutes=int((av_cfg or {}).get("tehran_offset_minutes", 210) or 210),
                require_delta=bool((av_cfg or {}).get("require_delta", False)),
                exclude_last_candle=False,
                max_gap_intervals_h4=max(1, int((av_cfg or {}).get("max_gap_intervals_h4", 2) or 2)),
                max_gap_intervals_h1=max(1, int((av_cfg or {}).get("max_gap_intervals_h1", 2) or 2)),
                max_gap_intervals_m15=max(1, int((av_cfg or {}).get("max_gap_intervals_m15", 5) or 5)),
                set_ready_threshold=max(1, av_set_ready_threshold),
                a_plus_threshold=max(1, av_a_plus_threshold),
                direction_hint=itee_direction_hint,
            )
    except Exception:
        record_exception(
            "core.strategy_blueprint.fusion_runtime._actual_module_results",
            operation="analyze_avandra",
            recoverable=True,
            logger=logger,
            symbol=str(bundle.asset),
        )

    try:
        pip_size = float(getattr(bundle.meta, "pip_size", 0.0) or 0.0)
        wall_h4 = _module_dicts(wall_h4_candles, cache_namespace="WALL_H4_CLOSED")
        if wall_h4 and pip_size > 0:
            atr_mode = str((wall_cfg or {}).get("atr_mode", "TR")).upper()
            top_k_liquidity = max(1, int((wall_cfg or {}).get("top_k_liquidity", 10) or 10))
            pivot_range_min = float((wall_cfg or {}).get("pivot_range_min", 0.5) or 0.5)
            bos_buffer = float((wall_cfg or {}).get("bos_buffer", 0.1) or 0.1)
            fvg_merge_gap = float((wall_cfg or {}).get("fvg_merge_gap", 0.2) or 0.2)
            displacement_body_sum_lookahead = int((wall_cfg or {}).get("displacement_body_sum_lookahead", 3) or 3)
            displacement_body_sum_min = float((wall_cfg or {}).get("displacement_body_sum_min", 2.0) or 2.0)
            ob_body_ratio_min = float((wall_cfg or {}).get("ob_body_ratio_min", 0.25) or 0.25)
            volume_gate_mult = float((wall_cfg or {}).get("volume_gate_mult", 1.5) or 1.5)
            allow_equal_sweep = bool((wall_cfg or {}).get("allow_equal_sweep", False))
            wall_key = (
                str(bundle.asset),
                float(pip_size),
                str(atr_mode),
                int(top_k_liquidity),
                float(pivot_range_min),
                float(bos_buffer),
                float(fvg_merge_gap),
                int(displacement_body_sum_lookahead),
                float(displacement_body_sum_min),
                float(ob_body_ratio_min),
                float(volume_gate_mult),
                bool(allow_equal_sweep),
                _candles_signature(wall_h4_candles),
            )
            wall_actual = _cache_get(_WALL_RESULT_CACHE, wall_key)
            if wall_actual is None:
                wall_actual = analyze_4h_context(
                    wall_h4,
                    symbol=str(bundle.asset),
                    pip_size=float(pip_size),
                    atr_mode=atr_mode,
                    top_k_liquidity=top_k_liquidity,
                    pivot_range_min=pivot_range_min,
                    bos_buffer=bos_buffer,
                    fvg_merge_gap=fvg_merge_gap,
                    displacement_body_sum_lookahead=displacement_body_sum_lookahead,
                    displacement_body_sum_min=displacement_body_sum_min,
                    ob_body_ratio_min=ob_body_ratio_min,
                    volume_gate_mult=volume_gate_mult,
                    allow_equal_sweep=allow_equal_sweep,
                )
                _cache_put(_WALL_RESULT_CACHE, wall_key, wall_actual, _WALL_RESULT_CACHE_MAX)
    except Exception:
        record_exception(
            "core.strategy_blueprint.fusion_runtime._actual_module_results",
            operation="analyze_wall_hunter",
            recoverable=True,
            logger=logger,
            symbol=str(bundle.asset),
        )

    try:
        tick_size = float(getattr(bundle.meta, "tick_size", 0.0) or 0.0)
        entry = None
        if av_actual is not None:
            poi_zone = getattr(getattr(av_actual, "levels", None), "poi_zone", None)
            if poi_zone is not None:
                entry = float(poi_zone.midpoint())
            elif getattr(getattr(av_actual, "execution", None), "entry", None) is not None:
                entry = float(av_actual.execution.entry)
        if h4 and h1 and m15 and tick_size > 0 and entry is not None:
            ghost_actual = compute_sl_package(
                h4=h4,
                h1=h1,
                m15=m15,
                entry=float(entry),
                tick_size=float(tick_size),
                exclude_last_candle=False,
            )
    except Exception:
        record_exception(
            "core.strategy_blueprint.fusion_runtime._actual_module_results",
            operation="compute_ghost_sl",
            recoverable=True,
            logger=logger,
            symbol=str(bundle.asset),
        )

    return itee_actual, av_actual, ghost_actual, wall_actual


def _emit_signal(
    setup: FusionSetup,
    *,
    symbol: str,
    bar_time: Optional[Any],
    actual_itee: Optional[ITEEResult],
    actual_avandra: Optional[AvandraResult],
    tick_size: Any,
) -> Optional[Signal]:
    if str(setup.status or "").upper() != "EXECUTE_READY":
        return None
    if setup.entry is None or setup.sl is None or not setup.tp or setup.tp[0] is None:
        return None
    side = str(setup.side or "").upper()
    if side not in {"BUY", "SELL"}:
        return None
    signal = Signal(
        symbol=str(symbol),
        direction="buy" if side == "BUY" else "sell",
        entry_price=float(setup.entry),
        sl=float(setup.sl),
        tp=float(setup.tp[0]),
        confidence_score=float(setup.metadata.get("avandra_score", 0.0) or 0.0),
        setup_type="BLUEPRINT_V2",
        setup_level=float(setup.entry),
        signal_idx=None,
        signal_time=(
            pd.to_datetime(bar_time, utc=True, errors="coerce")
            if bar_time is not None
            else datetime.fromtimestamp(int(setup.ts_utc), tz=timezone.utc)
        ),
    )
    setattr(signal, "signal_id", f"bpv2-{symbol}-{int(setup.ts_utc)}-{side.lower()}")
    setattr(signal, "size_factor", float(setup.size_factor))
    setattr(signal, "risk_scale_factor", float(setup.size_factor))
    setattr(signal, "blueprint_state", str(setup.status))
    setattr(signal, "blueprint_reasons", list(setup.reasons or []))
    setattr(signal, "blueprint_rr", setup.rr)
    setattr(signal, "tp_targets", list(setup.tp or []))
    setattr(signal, "entry_anchor_mode", "FUSION_AVANDRA")
    setattr(signal, "blueprint_engine_version", "v2")
    setattr(signal, "sl_source", str(setup.sl_source))
    setattr(signal, "tp_sources", list(setup.tp_sources or []))
    stable_rearm_key = _build_v2_rearm_key(
        symbol=str(symbol),
        side=side,
        setup=setup,
        actual_itee=actual_itee,
        actual_avandra=actual_avandra,
        tick_size=tick_size,
    )
    if stable_rearm_key:
        setattr(signal, "rearm_key", stable_rearm_key)
        setattr(signal, "setup_family_key", stable_rearm_key)
    return signal


def generate_blueprint_signals_v2(
    *,
    symbol: str,
    frames_by_tf: Dict[str, pd.DataFrame],
    cfg: Dict[str, Any],
    symbol_info: Optional[Dict[str, Any]] = None,
    logger: Optional[logging.Logger] = None,
    bar_time: Optional[Any] = None,
) -> Tuple[List[Signal], FusionSetup, Dict[str, Any]]:
    from core.strategy_blueprint.data_bundle import build_data_bundle

    lg = logger or logging.getLogger(__name__)
    bp_cfg = cfg.get("strategy_blueprint", {}) if isinstance(cfg, dict) else {}
    entry_anchor_mode = str(bp_cfg.get("entry_anchor_mode", "SETUP_ENTRY") or "SETUP_ENTRY").strip().upper()
    bundle_entry_price = _resolve_signal_bar_close_entry(frames_by_tf, cfg) if entry_anchor_mode == "SIGNAL_BAR_CLOSE" else None
    bundle = build_data_bundle(
        symbol=str(symbol),
        frames_by_tf=frames_by_tf,
        cfg=cfg,
        symbol_info=symbol_info,
        entry_price=bundle_entry_price,
        exclude_last_unclosed=False,
    )
    clean = sanitize_data_bundle(bundle)
    ts_utc = _ts_from_bundle(clean)

    itee_actual, av_actual, ghost_actual, wall_actual = _actual_module_results(clean, cfg, logger=lg)
    context = FusionContext(
        symbol=str(symbol),
        ts_utc=int(ts_utc),
        itee=adapt_itee(itee_actual),
        avandra=adapt_avandra(av_actual),
        ghost=adapt_ghost(ghost_actual),
        wall=adapt_wall(wall_actual),
    )
    setup = fuse_context(context, rr_floor=1.0)
    signal = _emit_signal(
        setup,
        symbol=str(symbol),
        bar_time=bar_time,
        actual_itee=itee_actual,
        actual_avandra=av_actual,
        tick_size=getattr(clean.meta, "tick_size", None),
    )
    emitted_signal_snapshot = build_emitted_signal_snapshot(signal)
    if _full_v2_diagnostics_enabled(cfg):
        diagnostics = FusionDiagnostics(
            engine_version="v2",
            context=context,
            setup=setup,
            emitted_signal_snapshot=emitted_signal_snapshot,
            shadow_diff={},
        ).to_dict()
    else:
        diagnostics = {
            "engine_version": "v2",
            "context": {},
            "setup": setup.to_dict(),
            "emitted_signal_snapshot": emitted_signal_snapshot,
            "shadow_diff": {},
        }
    return ([signal] if signal is not None else []), setup, diagnostics
