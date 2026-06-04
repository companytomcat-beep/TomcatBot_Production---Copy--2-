"""End-to-end historical backtest runner for TomcatBot.

Features:
- Fetches real historical data from MT5 for the last N months (default: 3).
- Runs signal generation, risk sizing, duplicate guards, and open-trade management.
- Produces rich analytics report and full trade ledger with detailed fields.

Usage:
  python backtest/run_backtest.py --months 3 --timeframe H4
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import MetaTrader5 as mt5
import pandas as pd
from dotenv import load_dotenv

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(THIS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core import config_loader
from core.mtf_utils import (
    attach_trend_state,
    compute_entry_structure_df,
    compute_required_mtf_bar_counts,
    compute_unified_timeframe_requirements,
)
from core.order_validation import (
    MODIFY_REJECTED_AFTER_FILL,
    SPREAD_FLOOR_ADJUSTED,
    pip_size_for_symbol,
    resolve_max_spread_points,
    reanchor_levels_to_fill,
    spread_price_to_points,
    validate_levels,
    validate_levels_relative_to_fill,
    validate_rr_floor,
    widen_levels_for_spread_floor,
)
from core.position_sizing import (
    MIN_VOLUME_EXCEEDS_RISK_CAP,
    ROUNDED_TO_MIN_VOLUME,
    VOLUME_BELOW_MIN,
    compute_volume,
)
from core.signal_dedup import (
    apply_signal_dedup,
    atr_from_frame,
    get_setup_invalidation_reason,
    make_signal_key,
    serialize_signal_key,
)
from core.portfolio_risk import (
    PORTFOLIO_RISK_OK,
    bump_portfolio_risk_reject_stats,
    evaluate_portfolio_risk,
)
from core.symbol_profiles import build_symbol_cfg_map
from core.exception_hygiene import (
    merge_exception_counters_into,
    record_exception,
    reset_exception_counters,
)
from core.strategy_blueprint.runtime_bridge import (
    generate_runtime_signals,
    signal_effective_risk_percent,
    slice_frames_to_time,
    snapshot_blueprint_diagnostics,
)
from core.strategy_blueprint.telemetry import build_candle_audit_row, build_stage_trace_rows
from core.colored_logger import emit_signal_event, install_signal_console_coloring, level_from_name
from core.regime_gate import bump_regime_gate_reject_stats, evaluate_regime_gate
from backtest.collision_logger import (
    get_collision_rows,
    classify_collision_type,
    log_collision_event,
    reset_collision_events,
    save_collision_report,
    summarize_collision_events,
)
from backtest.collision_sensitivity import (
    compute_collision_sensitivity,
    save_collision_sensitivity_csv,
    save_collision_sensitivity_summary,
)
from execution_layer.trade_guardian import manage_open_positions
from core.volatility_analyzer import analyze_volatility
from data_layers.market_fetcher import ensure_volume


TIMEFRAME_MAP = {
    "M15": mt5.TIMEFRAME_M15,
    "H1": mt5.TIMEFRAME_H1,
    "H4": mt5.TIMEFRAME_H4,
    "D1": mt5.TIMEFRAME_D1,
}


def _compute_true_range_series(df: Optional[pd.DataFrame]) -> pd.Series:
    if df is None or df.empty:
        return pd.Series(dtype=float)
    try:
        high = pd.to_numeric(df.get("high"), errors="coerce")
        low = pd.to_numeric(df.get("low"), errors="coerce")
        close = pd.to_numeric(df.get("close"), errors="coerce")
        prev = close.shift(1)
        return pd.concat(
            [
                (high - low).abs(),
                (high - prev).abs(),
                (low - prev).abs(),
            ],
            axis=1,
        ).max(axis=1)
    except Exception:
        return pd.Series(dtype=float)


def _compute_atr_series_from_tr(tr: pd.Series, period: int) -> pd.Series:
    if tr is None or tr.empty:
        return pd.Series(dtype=float)
    return tr.rolling(window=max(2, int(period)), min_periods=1).mean()


def _compute_regime_series_from_tr(tr: pd.Series, atr_series: pd.Series) -> pd.Series:
    if tr is None or tr.empty or atr_series is None or atr_series.empty:
        return pd.Series(dtype=object)
    avg_atr = atr_series.expanding(min_periods=1).mean()
    ratio = (atr_series / avg_atr.replace(0.0, pd.NA)).fillna(1.0)
    tr_mean = tr.expanding(min_periods=1).mean()
    tr_std = tr.expanding(min_periods=2).std(ddof=1).fillna(0.0)
    regime = pd.Series("NORMAL", index=atr_series.index, dtype=object)
    regime.loc[ratio < 0.7] = "QUIET"
    regime.loc[ratio > 1.3] = "VOLATILE"
    regime.loc[(tr_mean > 0) & (tr_std > (3.0 * tr_mean))] = "EXTREME"
    return regime


def _build_entry_runtime_metrics(df: Optional[pd.DataFrame]) -> Dict[str, Any]:
    tr = _compute_true_range_series(df)
    atr_default = _compute_atr_series_from_tr(tr, period=14)
    return {
        "tr": tr,
        "atr_cache": {14: atr_default} if not atr_default.empty else {},
        "regime_cache": {14: _compute_regime_series_from_tr(tr, atr_default)} if not atr_default.empty else {},
    }


def _bundle_runtime_atr(bundle: Dict[str, Any], idx: int, period: int) -> float:
    metrics = bundle.get("runtime_metrics")
    if not isinstance(metrics, dict):
        return 0.0
    atr_cache = metrics.setdefault("atr_cache", {})
    period_key = max(2, int(period))
    atr_series = atr_cache.get(period_key)
    if atr_series is None:
        atr_series = _compute_atr_series_from_tr(metrics.get("tr"), period=period_key)
        atr_cache[period_key] = atr_series
    try:
        val = float(atr_series.iat[int(idx)])
        return val if math.isfinite(val) and val > 0 else 0.0
    except Exception:
        return 0.0


def _bundle_runtime_regime(bundle: Dict[str, Any], idx: int, *, atr_window: int = 14) -> str:
    metrics = bundle.get("runtime_metrics")
    if not isinstance(metrics, dict):
        return "NORMAL"
    regime_cache = metrics.setdefault("regime_cache", {})
    window_key = max(2, int(atr_window))
    regime_series = regime_cache.get(window_key)
    if regime_series is None:
        atr_series = metrics.setdefault("atr_cache", {}).get(window_key)
        if atr_series is None:
            atr_series = _compute_atr_series_from_tr(metrics.get("tr"), period=window_key)
            metrics.setdefault("atr_cache", {})[window_key] = atr_series
        regime_series = _compute_regime_series_from_tr(metrics.get("tr"), atr_series)
        regime_cache[window_key] = regime_series
    try:
        raw = regime_series.iat[int(idx)]
        val = str(raw).strip().upper()
        return val if val else "NORMAL"
    except Exception:
        return "NORMAL"

COLLISION_POLICY_SL_FIRST = "SL_FIRST"
COLLISION_POLICY_TP_FIRST = "TP_FIRST"
COLLISION_POLICY_OPEN_DISTANCE = "OPEN_DISTANCE"
COLLISION_POLICIES = {
    COLLISION_POLICY_SL_FIRST,
    COLLISION_POLICY_TP_FIRST,
    COLLISION_POLICY_OPEN_DISTANCE,
}


def _run_subprocess(cmd: List[str], *, cwd: Optional[str] = None, timeout_sec: int = 120) -> Dict[str, Any]:
    try:
        started = time.time()
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            text=True,
            capture_output=True,
            timeout=max(1, int(timeout_sec)),
            check=False,
        )
        elapsed = round((time.time() - started), 3)
        return {
            "ok": bool(proc.returncode == 0),
            "returncode": int(proc.returncode),
            "elapsed_sec": elapsed,
            "stdout": str(proc.stdout or "").strip(),
            "stderr": str(proc.stderr or "").strip(),
            "cmd": list(cmd),
        }
    except Exception as exc:
        return {
            "ok": False,
            "returncode": -1,
            "elapsed_sec": 0.0,
            "stdout": "",
            "stderr": str(exc),
            "cmd": list(cmd),
        }


def _find_previous_report_path(output_root: str, current_report_path: str) -> Optional[str]:
    try:
        root = os.path.abspath(output_root)
        current_abs = os.path.abspath(current_report_path)
        if not os.path.isdir(root):
            return None
        candidates: List[Tuple[float, str]] = []
        for name in os.listdir(root):
            run_dir = os.path.join(root, name)
            if not os.path.isdir(run_dir):
                continue
            rp = os.path.join(run_dir, "backtest_report.json")
            if not os.path.isfile(rp):
                continue
            rp_abs = os.path.abspath(rp)
            if rp_abs == current_abs:
                continue
            try:
                mt = os.path.getmtime(rp_abs)
            except Exception:
                mt = 0.0
            candidates.append((mt, rp_abs))
        if not candidates:
            return None
        candidates.sort(key=lambda x: x[0], reverse=True)
        return str(candidates[0][1])
    except Exception:
        return None


def _run_post_backtest_analytics(
    *,
    report_path: str,
    run_dir: str,
    output_root: str,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    lg = logger or logging.getLogger(__name__)
    py = sys.executable or "python"
    tools_dir = os.path.join(PROJECT_ROOT, "tools")
    runtime_reports_dir = os.path.join(PROJECT_ROOT, "runtime", "reports")
    os.makedirs(runtime_reports_dir, exist_ok=True)
    os.makedirs(run_dir, exist_ok=True)

    cmds: List[Tuple[str, List[str]]] = [
        (
            "release_gate",
            [
                py,
                os.path.join(tools_dir, "release_gate_check.py"),
                "--report",
                report_path,
            ],
        ),
        (
            "oos_gate",
            [
                py,
                os.path.join(tools_dir, "check_oos_walk_forward.py"),
                "--report",
                report_path,
            ],
        ),
        (
            "execution_audit_digest",
            [
                py,
                os.path.join(tools_dir, "build_execution_audit_digest.py"),
                "--output-root",
                output_root,
                "--runs",
                "20",
            ],
        ),
        (
            "daily_reject_digest",
            [
                py,
                os.path.join(tools_dir, "daily_reject_digest.py"),
                "--days",
                "7",
            ],
        ),
        (
            "dashboard_alert_snapshot",
            [
                py,
                os.path.join(tools_dir, "build_alert_snapshot.py"),
                "--report",
                report_path,
            ],
        ),
    ]

    prev_report = _find_previous_report_path(output_root, report_path)
    if prev_report:
        cmds.append(
            (
                "shadow_live_divergence",
                [
                    py,
                    os.path.join(tools_dir, "compare_shadow_live_reports.py"),
                    "--shadow-report",
                    prev_report,
                    "--live-report",
                    report_path,
                ],
            )
        )

    results: Dict[str, Any] = {}
    for name, cmd in cmds:
        res = _run_subprocess(cmd, cwd=PROJECT_ROOT, timeout_sec=180)
        results[name] = res
        if bool(res.get("ok", False)):
            lg.info("[POST-BACKTEST] %s ok (%.2fs)", name, float(res.get("elapsed_sec", 0.0)))
        else:
            lg.warning(
                "[POST-BACKTEST] %s failed rc=%s err=%s",
                name,
                res.get("returncode"),
                (res.get("stderr") or res.get("stdout") or "")[:300],
            )

    out_path = os.path.join(run_dir, "post_backtest_analytics.json")
    try:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                    "report_path": report_path,
                    "previous_report_path": prev_report,
                    "results": results,
                },
                f,
                indent=2,
                ensure_ascii=False,
            )
        results["_snapshot_path"] = out_path
    except Exception as exc:
        lg.warning("[POST-BACKTEST] failed to write snapshot: %s", exc)
    return results


def _normalize_collision_policy(value: Any) -> str:
    raw = str(value or "").strip().upper()
    if raw in COLLISION_POLICIES:
        return raw
    return COLLISION_POLICY_SL_FIRST


@dataclass
class PendingOrder:
    symbol: str
    side: str
    signal_time: datetime
    execute_time: datetime
    signal_entry: float
    signal_sl: float
    signal_tp: float
    rr_ratio: float
    confidence: float
    source_bar_index: int
    signal_key: str
    setup_family_key: str
    setup_type: str
    setup_level_bucket: int
    risk_percent: float = 0.0


def _normalize_setup_type(value: Any) -> str:
    raw = str(value or "GENERIC").strip().upper()
    return raw or "GENERIC"


def _normalize_setup_level_bucket(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _make_setup_family_key(
    *,
    symbol: str,
    side: str,
    setup_type: Any,
    entry_price: Any,
    atr_value: Any,
    bucket_atr_mult: Any,
) -> str:
    sym = str(symbol or "").strip().upper()
    direction = str(side or "").strip().upper()
    setup = _normalize_setup_type(setup_type)
    try:
        entry = float(entry_price)
    except (TypeError, ValueError):
        entry = 0.0
    try:
        atr = abs(float(atr_value))
    except (TypeError, ValueError):
        atr = 0.0
    try:
        bucket_mult = abs(float(bucket_atr_mult))
    except (TypeError, ValueError):
        bucket_mult = 0.25
    if bucket_mult <= 0:
        bucket_mult = 0.25
    bucket_size = atr * bucket_mult
    if bucket_size <= 0:
        bucket_size = max(abs(entry) * 1e-4, 1e-6)
    bucket = int(math.floor(float(entry) / float(bucket_size)))
    return f"{sym}|{direction}|{setup}|{bucket}"


def _resolve_signal_setup_family_key(
    signal: Any,
    *,
    symbol: str,
    side: str,
    setup_type: Any,
    entry_price: Any,
    atr_value: Any,
    bucket_atr_mult: Any,
) -> str:
    explicit = str(getattr(signal, "setup_family_key", "") or "").strip()
    if explicit:
        return explicit
    return _make_setup_family_key(
        symbol=symbol,
        side=side,
        setup_type=setup_type,
        entry_price=entry_price,
        atr_value=atr_value,
        bucket_atr_mult=bucket_atr_mult,
    )


def _position_matches_setup_family(
    position: Dict[str, Any],
    *,
    setup_family_key: str = "",
    signal_key: str = "",
    setup_type: Any = None,
    setup_level_bucket: Any = 0,
) -> bool:
    pos_family = str(position.get("setup_family_key", "") or "").strip()
    cand_family = str(setup_family_key or "").strip()
    if pos_family and cand_family:
        return pos_family == cand_family
    pos_key = str(position.get("signal_key", "") or "").strip()
    cand_key = str(signal_key or "").strip()
    if pos_key and cand_key:
        return pos_key == cand_key
    pos_type = _normalize_setup_type(position.get("setup_type"))
    cand_type = _normalize_setup_type(setup_type)
    pos_bucket = _normalize_setup_level_bucket(position.get("setup_level_bucket"))
    cand_bucket = _normalize_setup_level_bucket(setup_level_bucket)
    return pos_type == cand_type and pos_bucket == cand_bucket


def _pending_order_matches_setup_family(
    order: PendingOrder,
    *,
    setup_family_key: str = "",
    signal_key: str = "",
    setup_type: Any = None,
    setup_level_bucket: Any = 0,
) -> bool:
    return _position_matches_setup_family(
        {
            "setup_family_key": getattr(order, "setup_family_key", ""),
            "signal_key": getattr(order, "signal_key", ""),
            "setup_type": getattr(order, "setup_type", ""),
            "setup_level_bucket": getattr(order, "setup_level_bucket", 0),
        },
        setup_family_key=setup_family_key,
        signal_key=signal_key,
        setup_type=setup_type,
        setup_level_bucket=setup_level_bucket,
    )


def _coerce_positive_float(value: Any, default: float = 0.0) -> float:
    try:
        v = float(value)
        if not math.isfinite(v):
            return float(default)
        return float(v)
    except Exception:
        return float(default)


def _coerce_non_negative_float(value: Any) -> Optional[float]:
    try:
        v = float(value)
        if not math.isfinite(v) or v < 0:
            return None
        return float(v)
    except Exception:
        return None


def _normalize_symbol_cost_map(raw: Any) -> Dict[str, float]:
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, float] = {}
    for k, v in raw.items():
        try:
            sym = str(k or "").strip().upper()
            if not sym:
                continue
            fv = float(v)
            if not math.isfinite(fv):
                continue
            out[sym] = float(fv)
        except Exception:
            continue
    return out


def _resolve_backtest_spread_inputs(
    *,
    symbol: str,
    symbol_meta: Optional[Dict[str, Any]],
    spread_points_default: float = 0.0,
    spread_points_by_symbol: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    info = symbol_meta if isinstance(symbol_meta, dict) else {}
    sym_u = str(symbol or "").strip().upper()
    point = _coerce_non_negative_float(info.get("point"))
    tick_size = _coerce_non_negative_float(info.get("tick_size"))
    unit = point if point is not None and point > 0 else tick_size
    cfg_map = spread_points_by_symbol if isinstance(spread_points_by_symbol, dict) else {}

    if sym_u and sym_u in cfg_map:
        points = _coerce_non_negative_float(cfg_map.get(sym_u))
        if points is not None:
            spread_price = float(points * unit) if unit is not None and unit > 0 else None
            return {
                "spread_price": spread_price,
                "spread_points": float(points),
                "spread_source": "backtest_symbol_override",
            }

    default_points = _coerce_non_negative_float(spread_points_default)
    if default_points is not None and default_points > 0:
        spread_price = float(default_points * unit) if unit is not None and unit > 0 else None
        return {
            "spread_price": spread_price,
            "spread_points": float(default_points),
            "spread_source": "backtest_default",
        }

    spread_source = str(info.get("spread_source") or "").strip().lower()
    if spread_source == "live_snapshot":
        return {
            "spread_price": None,
            "spread_points": None,
            "spread_source": "ignored_live_snapshot",
        }

    spread_price = _coerce_non_negative_float(info.get("spread_price"))
    spread_points = _coerce_non_negative_float(info.get("spread_points"))
    if spread_points is None and spread_price is not None:
        spread_points = _coerce_non_negative_float(
            spread_price_to_points(
                spread_price,
                point=point,
                tick_size=tick_size,
            )
        )
    if spread_price is None and spread_points is not None and unit is not None and unit > 0:
        spread_price = float(spread_points * unit)
    return {
        "spread_price": spread_price,
        "spread_points": spread_points,
        "spread_source": spread_source or "symbol_info",
    }


def _build_guardian_position_from_open_position(pos: Dict[str, Any]) -> Dict[str, Any]:
    """Map broker open-position payload to trade_guardian input payload."""
    return {
        "symbol": pos.get("symbol"),
        "type": str(pos.get("type", "")).lower(),
        "entry": pos.get("entry_price"),
        "entry_price": pos.get("entry_price"),
        "sl": pos.get("sl"),
        "tp": pos.get("tp"),
        "initial_sl": pos.get("initial_sl"),
        "position_ticket": pos.get("ticket"),
        "volume": pos.get("volume_open"),
        "partial_taken": pos.get("partial_taken", False),
        "entry_time": pos.get("entry_time"),
        "signal_time": pos.get("signal_time"),
        "entry_bar_index": pos.get("entry_bar_index"),
        "_tm_initial_risk": pos.get("_tm_initial_risk"),
        "_tm_last_sl_update_bar": pos.get("_tm_last_sl_update_bar"),
        "_tm_last_trailing_step": pos.get("_tm_last_trailing_step"),
        "_tm_last_sl_update_reason": pos.get("_tm_last_sl_update_reason"),
    }


class BacktestBroker:
    """In-memory broker simulator for backtest execution and accounting."""

    def __init__(
        self,
        symbol_info: Dict[str, Dict[str, Any]],
        initial_balance: float,
        cost_cfg: Optional[Dict[str, Any]] = None,
        collision_policy: str = COLLISION_POLICY_SL_FIRST,
        simulate_bid_ask_fills: bool = True,
        spread_aware_stop_triggers: bool = True,
        gap_exit_at_open: bool = True,
        spread_points_default: float = 0.0,
        spread_points_by_symbol: Optional[Dict[str, float]] = None,
    ):
        self.symbol_info = symbol_info
        self.initial_balance = float(initial_balance)
        self.balance = float(initial_balance)
        self._ticket_seq = 1
        self.open_positions: Dict[str, Dict[str, Any]] = {}
        self.closed_trades: List[Dict[str, Any]] = []
        self.management_events: List[Dict[str, Any]] = []
        self._context_time: Optional[datetime] = None
        self._context_symbol: Optional[str] = None
        self._context_price: Optional[float] = None
        self._context_bar_index: Optional[int] = None
        self._context_high: Optional[float] = None
        self._context_low: Optional[float] = None
        self.max_open_positions_observed = 0
        self._collision_policy = _normalize_collision_policy(collision_policy)
        self._collision_resolved_counts = {"SL": 0, "TP": 0}
        self._simulate_bid_ask_fills = bool(simulate_bid_ask_fills)
        self._spread_aware_stop_triggers = bool(spread_aware_stop_triggers)
        self._gap_exit_at_open = bool(gap_exit_at_open)
        self._gap_exit_counts = {"SL": 0, "TP": 0}
        self._spread_points_default = _coerce_positive_float(spread_points_default, 0.0)
        self._spread_points_by_symbol = _normalize_symbol_cost_map(spread_points_by_symbol)
        ccfg = dict(cost_cfg or {})
        self._commission_per_lot_per_side = _coerce_positive_float(
            ccfg.get("commission_per_lot_per_side"), 0.0
        )
        self._commission_per_lot_per_side_by_symbol = _normalize_symbol_cost_map(
            ccfg.get("commission_per_lot_per_side_by_symbol")
        )
        self._slippage_points = _coerce_positive_float(ccfg.get("slippage_points"), 0.0)
        self._slippage_points_by_symbol = _normalize_symbol_cost_map(
            ccfg.get("slippage_points_by_symbol")
        )
        self._swap_per_lot_per_day_buy = _coerce_positive_float(
            ccfg.get("swap_per_lot_per_day_buy"), 0.0
        )
        self._swap_per_lot_per_day_sell = _coerce_positive_float(
            ccfg.get("swap_per_lot_per_day_sell"), 0.0
        )
        self._swap_per_lot_per_day_buy_by_symbol = _normalize_symbol_cost_map(
            ccfg.get("swap_per_lot_per_day_buy_by_symbol")
        )
        self._swap_per_lot_per_day_sell_by_symbol = _normalize_symbol_cost_map(
            ccfg.get("swap_per_lot_per_day_sell_by_symbol")
        )

    @property
    def collision_policy(self) -> str:
        return str(self._collision_policy)

    @property
    def collision_resolved_to_sl(self) -> int:
        return int(self._collision_resolved_counts.get("SL", 0))

    @property
    def collision_resolved_to_tp(self) -> int:
        return int(self._collision_resolved_counts.get("TP", 0))

    @property
    def gap_exit_stop_loss_count(self) -> int:
        return int(self._gap_exit_counts.get("SL", 0))

    @property
    def gap_exit_take_profit_count(self) -> int:
        return int(self._gap_exit_counts.get("TP", 0))

    def get_backtest_spread_inputs(self, symbol: str) -> Dict[str, Any]:
        return _resolve_backtest_spread_inputs(
            symbol=symbol,
            symbol_meta=self.symbol_info.get(symbol, {}) or {},
            spread_points_default=self._spread_points_default,
            spread_points_by_symbol=self._spread_points_by_symbol,
        )

    def _spread_price(self, symbol: str) -> float:
        spread_meta = self.get_backtest_spread_inputs(symbol)
        spread_price = spread_meta.get("spread_price")
        return float(spread_price) if spread_price is not None else 0.0

    def _half_spread(self, symbol: str) -> float:
        return float(self._spread_price(symbol)) * 0.5

    def _entry_fill_price_from_mid(self, *, symbol: str, side: str, mid_open: float) -> float:
        if not self._simulate_bid_ask_fills:
            return float(mid_open)
        hs = self._half_spread(symbol)
        s = str(side or "").strip().upper()
        if s == "BUY":
            return float(mid_open) + hs
        if s == "SELL":
            return float(mid_open) - hs
        return float(mid_open)

    def _mark_exit_price_from_mid(self, *, symbol: str, side: str, mid_price: float) -> float:
        if not self._simulate_bid_ask_fills:
            return float(mid_price)
        hs = self._half_spread(symbol)
        s = str(side or "").strip().upper()
        if s == "BUY":
            return float(mid_price) - hs
        if s == "SELL":
            return float(mid_price) + hs
        return float(mid_price)

    def _trigger_levels_for_mid(
        self,
        *,
        symbol: str,
        side: str,
        sl: Optional[float],
        tp: Optional[float],
    ) -> Tuple[Optional[float], Optional[float]]:
        if (not self._spread_aware_stop_triggers) or ((sl is None) and (tp is None)):
            return (float(sl) if sl is not None else None, float(tp) if tp is not None else None)
        hs = self._half_spread(symbol)
        s = str(side or "").strip().upper()
        sl_mid = float(sl) if sl is not None else None
        tp_mid = float(tp) if tp is not None else None
        if s == "BUY":
            if sl_mid is not None:
                sl_mid = sl_mid + hs
            if tp_mid is not None:
                tp_mid = tp_mid + hs
        elif s == "SELL":
            if sl_mid is not None:
                sl_mid = sl_mid - hs
            if tp_mid is not None:
                tp_mid = tp_mid - hs
        return sl_mid, tp_mid

    def _gap_exit_decision(
        self,
        *,
        symbol: str,
        side: str,
        bar_open_mid: float,
        sl: Optional[float],
        tp: Optional[float],
    ) -> Tuple[bool, Optional[float], Optional[str], Optional[str]]:
        if not self._gap_exit_at_open:
            return False, None, None, None
        if sl is None and tp is None:
            return False, None, None, None
        s = str(side or "").strip().upper()
        open_exec = self._mark_exit_price_from_mid(
            symbol=str(symbol or ""),
            side=s,
            mid_price=float(bar_open_mid),
        )
        sl_val = float(sl) if sl is not None else None
        tp_val = float(tp) if tp is not None else None
        if s == "BUY":
            if sl_val is not None and open_exec <= sl_val:
                return True, float(open_exec), "stop_loss_gap_open", "SL"
            if tp_val is not None and open_exec >= tp_val:
                return True, float(open_exec), "take_profit_gap_open", "TP"
        elif s == "SELL":
            if sl_val is not None and open_exec >= sl_val:
                return True, float(open_exec), "stop_loss_gap_open", "SL"
            if tp_val is not None and open_exec <= tp_val:
                return True, float(open_exec), "take_profit_gap_open", "TP"
        return False, None, None, None

    def _resolve_collision_exit(
        self,
        *,
        side: str,
        sl: Optional[float],
        tp: Optional[float],
        close: float,
        bar_open: Optional[float],
    ) -> Tuple[float, str]:
        sl_val = float(sl) if sl is not None else None
        tp_val = float(tp) if tp is not None else None
        if sl_val is None and tp_val is None:
            return float(close), "sl_and_tp_hit_no_levels"

        policy = self._collision_policy
        chosen: Optional[str] = None
        reason = "sl_and_tp_hit_sl_first"

        if policy == COLLISION_POLICY_TP_FIRST and tp_val is not None:
            chosen = "TP"
            reason = "sl_and_tp_hit_tp_first"
        elif policy == COLLISION_POLICY_OPEN_DISTANCE and sl_val is not None and tp_val is not None:
            if bar_open is None:
                chosen = "SL"
                reason = "sl_and_tp_hit_open_distance_ambiguous_sl_first"
            else:
                d_sl = abs(float(bar_open) - float(sl_val))
                d_tp = abs(float(tp_val) - float(bar_open))
                if abs(d_sl - d_tp) <= 1e-12:
                    chosen = "SL"
                    reason = "sl_and_tp_hit_open_distance_ambiguous_sl_first"
                elif d_tp < d_sl:
                    chosen = "TP"
                    reason = "sl_and_tp_hit_open_distance_tp"
                else:
                    chosen = "SL"
                    reason = "sl_and_tp_hit_open_distance_sl"

        if chosen is None:
            if sl_val is not None:
                chosen = "SL"
                reason = "sl_and_tp_hit_sl_first"
            elif tp_val is not None:
                chosen = "TP"
                reason = "sl_and_tp_hit_tp_fallback"
            else:
                chosen = "SL"
                reason = "sl_and_tp_hit_sl_first"

        self._collision_resolved_counts[chosen] = int(self._collision_resolved_counts.get(chosen, 0)) + 1
        if chosen == "TP":
            return float(tp_val if tp_val is not None else close), reason
        return float(sl_val if sl_val is not None else close), reason

    def _symbol_cost(self, symbol: str, default_value: float, overrides: Dict[str, float]) -> float:
        sym = str(symbol or "").strip().upper()
        if sym in overrides:
            return float(overrides[sym])
        return float(default_value)

    def _value_per_point_per_lot(self, symbol: str) -> float:
        info = self.symbol_info.get(symbol, {})
        tick_value = info.get("tick_value")
        tick_size = info.get("tick_size") or info.get("point")
        point = info.get("point")
        try:
            tv = float(tick_value)
            ts = float(tick_size)
            pt = float(point)
            if ts > 0 and pt > 0 and math.isfinite(tv):
                return float(tv * (pt / ts))
        except Exception:
            pass
        return 0.0

    def _slippage_cost(self, symbol: str, volume: float) -> float:
        points = self._symbol_cost(symbol, self._slippage_points, self._slippage_points_by_symbol)
        if points <= 0:
            return 0.0
        vpp = self._value_per_point_per_lot(symbol)
        if vpp <= 0:
            return 0.0
        return float(points * vpp * max(0.0, float(volume)))

    def _commission_cost(self, symbol: str, volume: float) -> float:
        per_lot = self._symbol_cost(
            symbol,
            self._commission_per_lot_per_side,
            self._commission_per_lot_per_side_by_symbol,
        )
        if per_lot <= 0:
            return 0.0
        return float(per_lot * max(0.0, float(volume)))

    def _swap_per_lot_per_day(self, symbol: str, side: str) -> float:
        s = str(side or "").strip().upper()
        if s == "BUY":
            return self._symbol_cost(
                symbol,
                self._swap_per_lot_per_day_buy,
                self._swap_per_lot_per_day_buy_by_symbol,
            )
        return self._symbol_cost(
            symbol,
            self._swap_per_lot_per_day_sell,
            self._swap_per_lot_per_day_sell_by_symbol,
        )

    def get_account_balance(self) -> float:
        return float(self.balance)

    def get_symbol_info(self, symbol: str) -> Dict[str, Any]:
        return dict(self.symbol_info.get(symbol, {}))

    def get_symbol_point(self, symbol: str) -> Optional[float]:
        info = self.symbol_info.get(symbol, {})
        point = info.get("point")
        return float(point) if point is not None else None

    def get_symbol_tick_value(self, symbol: str) -> Optional[float]:
        info = self.symbol_info.get(symbol, {})
        tick_val = info.get("tick_value")
        return float(tick_val) if tick_val is not None else None

    def normalize_volume(self, symbol: str, raw_volume: float) -> Optional[float]:
        info = self.symbol_info.get(symbol, {})
        if raw_volume is None:
            return None
        vmin = info.get("volume_min")
        vstep = info.get("volume_step")
        vmax = info.get("volume_max")
        try:
            raw = float(raw_volume)
        except Exception:
            return None
        if raw <= 0:
            return None
        if vmin is not None and raw < float(vmin):
            return None
        if vstep is not None and float(vstep) > 0:
            steps = math.floor(raw / float(vstep))
            vol = steps * float(vstep)
        else:
            vol = round(raw, 2)
        if vmin is not None and vol < float(vmin):
            vol = float(vmin)
        if vmax is not None and vol > float(vmax):
            vol = float(vmax)
        if vol <= 0:
            return None
        return float(round(vol, 8))

    def check_open_positions(self, symbol: str) -> bool:
        return any(p["symbol"] == symbol for p in self.open_positions.values())

    def check_open_position_side(self, symbol: str, action: str) -> bool:
        target = str(action).upper()
        return any(
            p["symbol"] == symbol and str(p["type"]).upper() == target
            for p in self.open_positions.values()
        )

    def get_open_positions(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        vals = list(self.open_positions.values())
        if symbol is None:
            return [dict(v) for v in vals]
        return [dict(v) for v in vals if v.get("symbol") == symbol]

    def compute_entry_fill_price(self, symbol: str, side: str, mid_open: float) -> float:
        return self._entry_fill_price_from_mid(symbol=symbol, side=side, mid_open=mid_open)

    def compute_mark_exit_price(self, symbol: str, side: str, mid_price: float) -> float:
        return self._mark_exit_price_from_mid(symbol=symbol, side=side, mid_price=mid_price)

    def modify_position(self, position_ticket: int, sl=None, tp=None, deviation: int = 20, reason: Optional[str] = None) -> Dict[str, Any]:
        _ = deviation
        key = str(position_ticket)
        pos = self.open_positions.get(key)
        if pos is None:
            return {"success": False, "error": "ticket_not_found"}
        old_sl = pos.get("sl")
        old_tp = pos.get("tp")
        new_sl = float(sl) if sl is not None else None
        new_tp = float(tp) if tp is not None else None

        pos["sl"] = new_sl
        pos["tp"] = new_tp
        pos["sltp_modifications"] = int(pos.get("sltp_modifications", 0)) + 1

        side = str(pos.get("type", "")).upper()
        entry = float(pos.get("entry_price"))
        reason_norm = str(reason).strip().upper() if reason is not None else ""
        if old_sl is not None and new_sl is not None:
            if reason_norm == "BE":
                pos["breakeven_applied"] = True
                pos["be_updates_count"] = int(pos.get("be_updates_count", 0)) + 1
            elif reason_norm == "TRAILING":
                pos["trail_updates_count"] = int(pos.get("trail_updates_count", 0)) + 1
            else:
                if side == "BUY":
                    if old_sl < entry <= new_sl:
                        pos["breakeven_applied"] = True
                        pos["be_updates_count"] = int(pos.get("be_updates_count", 0)) + 1
                    elif new_sl > old_sl:
                        pos["trail_updates_count"] = int(pos.get("trail_updates_count", 0)) + 1
                elif side == "SELL":
                    if old_sl > entry >= new_sl:
                        pos["breakeven_applied"] = True
                        pos["be_updates_count"] = int(pos.get("be_updates_count", 0)) + 1
                    elif new_sl < old_sl:
                        pos["trail_updates_count"] = int(pos.get("trail_updates_count", 0)) + 1
        if reason_norm in ("BE", "TRAILING"):
            pos["last_sl_update_reason"] = reason_norm

        self.management_events.append(
            {
                "time": _to_iso(self._context_time),
                "ticket": key,
                "symbol": pos.get("symbol"),
                "event": "modify_position",
                "event_type": (
                    "BREAKEVEN_UPDATE"
                    if reason_norm == "BE"
                    else (
                        "TRAILING_UPDATE"
                        if reason_norm == "TRAILING"
                        else (
                            "TIME_MGMT_PROTECT_UPDATE"
                            if reason_norm == "TIME_MGMT_PROTECT"
                            else "MODIFY_POSITION"
                        )
                    )
                ),
                "reason": reason_norm if reason_norm else None,
                "old_sl": old_sl,
                "new_sl": new_sl,
                "old_tp": old_tp,
                "new_tp": new_tp,
            }
        )
        return {"success": True, "ticket": key}

    def set_bar_context(
        self,
        symbol: str,
        bar_time: datetime,
        close_price: float,
        bar_index: int,
        bar_high: Optional[float] = None,
        bar_low: Optional[float] = None,
    ) -> None:
        self._context_symbol = symbol
        self._context_time = bar_time
        self._context_price = float(close_price)
        self._context_bar_index = int(bar_index)
        self._context_high = float(bar_high) if bar_high is not None else None
        self._context_low = float(bar_low) if bar_low is not None else None

    def open_trade(
        self,
        symbol: str,
        side: str,
        entry_price: float,
        volume: float,
        sl: Optional[float],
        tp: Optional[float],
        signal_time: datetime,
        entry_time: datetime,
        risk_percent: float,
        confidence: float,
        source_bar_index: int,
        entry_bar_index: Optional[int] = None,
        signal_key: str = "",
        setup_family_key: str = "",
        setup_type: str = "GENERIC",
        setup_level_bucket: int = 0,
    ) -> Dict[str, Any]:
        ticket = str(self._ticket_seq)
        self._ticket_seq += 1
        balance_before = float(self.balance)
        risk_amount = balance_before * (float(risk_percent) / 100.0)
        commission_entry = self._commission_cost(symbol, float(volume))
        slippage_entry_cost = self._slippage_cost(symbol, float(volume))
        entry_cost_total = float(commission_entry + slippage_entry_cost)
        if entry_cost_total > 0:
            self.balance = float(self.balance) - float(entry_cost_total)
        pos = {
            "ticket": ticket,
            "symbol": symbol,
            "type": str(side).upper(),
            "entry_price": float(entry_price),
            "volume_initial": float(volume),
            "volume_open": float(volume),
            "sl": float(sl) if sl is not None else None,
            "tp": float(tp) if tp is not None else None,
            "initial_sl": float(sl) if sl is not None else None,
            "initial_tp": float(tp) if tp is not None else None,
            "signal_time": signal_time,
            "entry_time": entry_time,
            "signal_bar_index": int(source_bar_index),
            "entry_bar_index": int(entry_bar_index if entry_bar_index is not None else source_bar_index),
            "confidence_score": float(confidence),
            "signal_key": str(signal_key or ""),
            "setup_family_key": str(setup_family_key or signal_key or ""),
            "setup_type": _normalize_setup_type(setup_type),
            "setup_level_bucket": _normalize_setup_level_bucket(setup_level_bucket),
            "risk_percent": float(risk_percent),
            "risk_amount_at_entry": float(risk_amount),
            "balance_before_entry": balance_before,
            "commission_entry_total": float(commission_entry),
            "slippage_entry_total": float(slippage_entry_cost),
            "entry_cost_total": float(entry_cost_total),
            "sltp_modifications": 0,
            "trail_updates_count": 0,
            "be_updates_count": 0,
            "breakeven_applied": False,
            "partial_taken": False,
            "partial_events": [],
            "close_events": [],
            "mfe_price": 0.0,
            "mae_price": 0.0,
            "last_sl_update_reason": None,
        }
        self.open_positions[ticket] = pos
        self.max_open_positions_observed = max(self.max_open_positions_observed, len(self.open_positions))
        return {"success": True, "ticket": ticket, "position": dict(pos)}

    def _pnl_for_move(self, symbol: str, side: str, entry_price: float, exit_price: float, volume: float) -> float:
        info = self.symbol_info.get(symbol, {})
        tick_value = info.get("tick_value")
        tick_size = info.get("tick_size") or info.get("point")
        if tick_value is None or tick_size is None or float(tick_size) <= 0:
            raw = (float(exit_price) - float(entry_price)) * float(volume)
            return raw if str(side).upper() == "BUY" else -raw
        if str(side).upper() == "BUY":
            move = float(exit_price) - float(entry_price)
        else:
            move = float(entry_price) - float(exit_price)
        ticks = move / float(tick_size)
        return float(ticks) * float(tick_value) * float(volume)

    def close_position(
        self,
        position_ticket: int,
        symbol: str,
        volume: Optional[float] = None,
        position_type: Optional[str] = None,
        deviation: int = 20,
        price: Optional[float] = None,
        close_time: Optional[datetime] = None,
        reason: Optional[str] = None,
        close_bar_index: Optional[int] = None,
    ) -> Dict[str, Any]:
        _ = (deviation, symbol, position_type)
        key = str(position_ticket)
        pos = self.open_positions.get(key)
        if pos is None:
            return {"success": False, "error": "ticket_not_found"}

        close_price = float(price) if price is not None else float(self._context_price if self._context_price is not None else pos["entry_price"])
        when = close_time if close_time is not None else (self._context_time or datetime.now(timezone.utc))
        bar_index = int(close_bar_index) if close_bar_index is not None else int(self._context_bar_index if self._context_bar_index is not None else pos.get("entry_bar_index", 0))

        vol_open = float(pos.get("volume_open", 0.0))
        close_vol = vol_open if volume is None else min(vol_open, max(0.0, float(volume)))
        if close_vol <= 0:
            return {"success": False, "error": "invalid_close_volume"}

        pnl = self._pnl_for_move(
            symbol=pos["symbol"],
            side=pos["type"],
            entry_price=float(pos["entry_price"]),
            exit_price=close_price,
            volume=close_vol,
        )
        gross_pnl = float(pnl)
        close_commission = self._commission_cost(str(pos.get("symbol") or ""), close_vol)
        close_slippage_cost = self._slippage_cost(str(pos.get("symbol") or ""), close_vol)
        entry_time = pos.get("entry_time")
        days_held = 0
        if isinstance(entry_time, datetime) and isinstance(when, datetime):
            try:
                days_held = max(0, (when.date() - entry_time.date()).days)
            except Exception:
                days_held = 0
        swap_per_lot = self._swap_per_lot_per_day(str(pos.get("symbol") or ""), str(pos.get("type") or ""))
        swap_cost = float(swap_per_lot * float(close_vol) * float(days_held))
        net_close_pnl = float(gross_pnl - close_commission - close_slippage_cost - swap_cost)
        self.balance = float(self.balance) + float(net_close_pnl)

        close_reason = reason
        if close_reason is None:
            close_reason = "partial_close" if close_vol < vol_open else "manual_close"
        evt = {
            "time": when,
            "price": close_price,
            "volume": close_vol,
            "gross_pnl": gross_pnl,
            "commission": float(close_commission),
            "slippage_cost": float(close_slippage_cost),
            "swap_cost": float(swap_cost),
            "pnl": float(net_close_pnl),
            "reason": close_reason,
            "bar_index": bar_index,
        }
        pos["close_events"].append(evt)
        pos["volume_open"] = vol_open - close_vol

        if pos["volume_open"] > 1e-12:
            pos["partial_taken"] = True
            pos["partial_events"].append(dict(evt))
            return {
                "success": True,
                "partial": True,
                "ticket": key,
                "closed_volume": close_vol,
                "gross_pnl": gross_pnl,
                "pnl": float(net_close_pnl),
            }

        all_events = list(pos.get("close_events", []))
        volume_closed_total = sum(float(e.get("volume", 0.0)) for e in all_events)
        gross_pnl_total = sum(float(e.get("gross_pnl", e.get("pnl", 0.0)) or 0.0) for e in all_events)
        close_commission_total = sum(float(e.get("commission", 0.0) or 0.0) for e in all_events)
        close_slippage_total = sum(float(e.get("slippage_cost", 0.0) or 0.0) for e in all_events)
        swap_total = sum(float(e.get("swap_cost", 0.0) or 0.0) for e in all_events)
        commission_total = float(pos.get("commission_entry_total", 0.0) or 0.0) + close_commission_total
        slippage_total = float(pos.get("slippage_entry_total", 0.0) or 0.0) + close_slippage_total
        total_costs = float(commission_total + slippage_total + swap_total)
        pnl_total = float(gross_pnl_total - total_costs)
        exit_event = all_events[-1] if all_events else evt
        entry_time = pos.get("entry_time")
        exit_time = exit_event.get("time")
        if isinstance(entry_time, datetime) and isinstance(exit_time, datetime):
            duration_hours = (exit_time - entry_time).total_seconds() / 3600.0
        else:
            duration_hours = 0.0
        duration_bars = int(exit_event.get("bar_index", 0)) - int(pos.get("entry_bar_index", 0))

        risk_amount = float(pos.get("risk_amount_at_entry", 0.0) or 0.0)
        rr_realized = (pnl_total / risk_amount) if risk_amount > 0 else None

        final = {
            "ticket": key,
            "symbol": pos["symbol"],
            "side": pos["type"],
            "signal_time": pos.get("signal_time"),
            "entry_time": pos.get("entry_time"),
            "exit_time": exit_time,
            "entry_price": float(pos.get("entry_price")),
            "exit_price": float(exit_event.get("price")),
            "initial_sl": pos.get("initial_sl"),
            "initial_tp": pos.get("initial_tp"),
            "final_sl": pos.get("sl"),
            "final_tp": pos.get("tp"),
            "risk_percent": float(pos.get("risk_percent", 0.0) or 0.0),
            "risk_amount_at_entry": risk_amount,
            "balance_before_entry": float(pos.get("balance_before_entry", 0.0) or 0.0),
            "balance_after_close": float(self.balance),
            "volume_initial": float(pos.get("volume_initial", 0.0) or 0.0),
            "volume_closed_total": float(volume_closed_total),
            "commission_total": float(commission_total),
            "slippage_total": float(slippage_total),
            "swap_total": float(swap_total),
            "total_costs": float(total_costs),
            "partial_events_count": int(len(pos.get("partial_events", []))),
            "partial_events": pos.get("partial_events", []),
            "close_events": all_events,
            "trail_updates_count": int(pos.get("trail_updates_count", 0) or 0),
            "be_updates_count": int(pos.get("be_updates_count", 0) or 0),
            "sltp_modifications": int(pos.get("sltp_modifications", 0) or 0),
            "breakeven_applied": bool(pos.get("breakeven_applied", False)),
            "last_sl_update_reason": pos.get("last_sl_update_reason"),
            "confidence_score": float(pos.get("confidence_score", 0.0) or 0.0),
            "gross_pnl": float(gross_pnl_total),
            "net_pnl": float(pnl_total),
            "exit_reason": str(exit_event.get("reason")),
            "duration_hours": float(duration_hours),
            "duration_bars": int(duration_bars),
            "entry_bar_index": int(pos.get("entry_bar_index", 0)),
            "exit_bar_index": int(exit_event.get("bar_index", 0)),
            "mfe_price": float(pos.get("mfe_price", 0.0) or 0.0),
            "mae_price": float(pos.get("mae_price", 0.0) or 0.0),
            "rr_realized": float(rr_realized) if rr_realized is not None else None,
        }
        reason_norm = str(exit_event.get("reason") or "").strip().lower()
        collision_detected = reason_norm.startswith("sl_and_tp_hit_")
        context_matches_trade = bool(self._context_symbol == pos.get("symbol") and self._context_time == exit_time)
        candle_high = self._context_high if context_matches_trade else None
        candle_low = self._context_low if context_matches_trade else None
        collision_type = classify_collision_type(
            direction=str(pos.get("type", "")),
            sl=pos.get("sl"),
            tp=pos.get("tp"),
            candle_high=candle_high,
            candle_low=candle_low,
            collision_detected=collision_detected,
        )
        log_collision_event(
            trade_id=key,
            symbol=str(pos.get("symbol", "")),
            candle_timestamp=_to_iso(exit_time),
            entry_price=pos.get("entry_price"),
            sl_price=pos.get("sl"),
            tp_price=pos.get("tp"),
            candle_high=candle_high,
            candle_low=candle_low,
            collision_detected=collision_detected,
            collision_type=collision_type,
        )
        self.closed_trades.append(final)
        self.open_positions.pop(key, None)
        return {
            "success": True,
            "partial": False,
            "ticket": key,
            "closed_volume": close_vol,
            "gross_pnl": float(gross_pnl_total),
            "pnl": float(pnl_total),
        }

    def process_bar(self, symbol: str, bar: pd.Series, bar_time: datetime, bar_index: int) -> None:
        open_price = float(bar["open"])
        high = float(bar["high"])
        low = float(bar["low"])
        close = float(bar["close"])
        self.set_bar_context(
            symbol=symbol,
            bar_time=bar_time,
            close_price=close,
            bar_index=bar_index,
            bar_high=high,
            bar_low=low,
        )

        tickets = [k for k, p in self.open_positions.items() if p.get("symbol") == symbol]
        for ticket in tickets:
            pos = self.open_positions.get(ticket)
            if pos is None:
                continue
            side = str(pos.get("type", "")).upper()
            entry = float(pos.get("entry_price"))
            sl = pos.get("sl")
            tp = pos.get("tp")
            gap_hit, gap_exit_price, gap_reason, gap_kind = self._gap_exit_decision(
                symbol=symbol,
                side=side,
                bar_open_mid=open_price,
                sl=sl,
                tp=tp,
            )
            if gap_hit and gap_exit_price is not None and gap_reason is not None:
                if gap_kind in ("SL", "TP"):
                    self._gap_exit_counts[str(gap_kind)] = int(self._gap_exit_counts.get(str(gap_kind), 0)) + 1
                self.close_position(
                    position_ticket=int(ticket),
                    symbol=symbol,
                    volume=None,
                    price=float(gap_exit_price),
                    close_time=bar_time,
                    reason=str(gap_reason),
                    close_bar_index=bar_index,
                )
                continue
            if side == "BUY":
                high_exec = self._mark_exit_price_from_mid(symbol=symbol, side=side, mid_price=high)
                low_exec = self._mark_exit_price_from_mid(symbol=symbol, side=side, mid_price=low)
                favorable = max(0.0, high_exec - entry)
                adverse = max(0.0, entry - low_exec)
            else:
                low_exec = self._mark_exit_price_from_mid(symbol=symbol, side=side, mid_price=low)
                high_exec = self._mark_exit_price_from_mid(symbol=symbol, side=side, mid_price=high)
                favorable = max(0.0, entry - low_exec)
                adverse = max(0.0, high_exec - entry)
            pos["mfe_price"] = max(float(pos.get("mfe_price", 0.0) or 0.0), favorable)
            pos["mae_price"] = max(float(pos.get("mae_price", 0.0) or 0.0), adverse)

            trig_sl, trig_tp = self._trigger_levels_for_mid(symbol=symbol, side=side, sl=sl, tp=tp)
            sl_hit = False
            tp_hit = False
            if side == "BUY":
                if trig_sl is not None and low <= float(trig_sl):
                    sl_hit = True
                if trig_tp is not None and high >= float(trig_tp):
                    tp_hit = True
            else:
                if trig_sl is not None and high >= float(trig_sl):
                    sl_hit = True
                if trig_tp is not None and low <= float(trig_tp):
                    tp_hit = True

            if not sl_hit and not tp_hit:
                continue
            if sl_hit and tp_hit:
                exit_price, reason = self._resolve_collision_exit(
                    side=side,
                    sl=sl,
                    tp=tp,
                    close=close,
                    bar_open=open_price,
                )
            elif sl_hit:
                exit_price = float(sl) if sl is not None else close
                reason = "stop_loss"
            else:
                exit_price = float(tp) if tp is not None else close
                reason = "take_profit"
            self.close_position(
                position_ticket=int(ticket),
                symbol=symbol,
                volume=None,
                price=exit_price,
                close_time=bar_time,
                reason=reason,
                close_bar_index=bar_index,
            )

    def mark_to_market_equity(self, last_prices: Dict[str, float]) -> float:
        equity = float(self.balance)
        for pos in self.open_positions.values():
            sym = pos.get("symbol")
            if sym not in last_prices:
                continue
            mark = self._mark_exit_price_from_mid(
                symbol=str(sym or ""),
                side=str(pos.get("type", "")),
                mid_price=float(last_prices[sym]),
            )
            pnl = self._pnl_for_move(
                symbol=sym,
                side=str(pos.get("type", "")),
                entry_price=float(pos.get("entry_price")),
                exit_price=mark,
                volume=float(pos.get("volume_open", 0.0) or 0.0),
            )
            equity += float(pnl)
        return float(equity)


def _to_iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if isinstance(dt, datetime):
        return dt.isoformat()
    try:
        return str(dt)
    except Exception:
        return None


def _resolve_risk_percent(cfg: dict) -> float:
    try:
        risk_cfg = cfg.get("risk", {}) if isinstance(cfg, dict) else {}
        raw = float(risk_cfg.get("risk_percent", 1.0))
        mode = str(risk_cfg.get("risk_percent_mode", "percent")).strip().lower()
        if mode == "fraction":
            raw = raw * 100.0
        return raw if raw > 0 else 1.0
    except Exception:
        return 1.0


def _resolve_pip_size(symbol: str, sym_meta: Dict[str, Any]) -> Optional[float]:
    pip_size = pip_size_for_symbol(symbol)
    if pip_size is not None and pip_size > 0:
        return float(pip_size)
    try:
        point = sym_meta.get("point")
        if point is not None and float(point) > 0:
            return float(point)
    except Exception:
        return None
    return None


def _compute_actual_risk_amount(
    *,
    entry_price: float,
    sl_price: float,
    volume: float,
    tick_size: Optional[float],
    tick_value: Optional[float],
) -> float:
    try:
        dist = abs(float(entry_price) - float(sl_price))
        vol = float(volume)
    except Exception:
        return 0.0
    if dist <= 0 or vol <= 0:
        return 0.0
    try:
        ts = float(tick_size) if tick_size is not None else None
        tv = float(tick_value) if tick_value is not None else None
    except Exception:
        ts = None
        tv = None
    if ts is not None and ts > 0 and tv is not None and tv > 0:
        return float((dist / ts) * tv * vol)
    return float(dist * vol)


def _safe_pct(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return float(numerator) / float(denominator) * 100.0


def _safe_run_id(raw: Any) -> str:
    txt = str(raw or "").strip()
    if not txt:
        return ""
    cleaned = re.sub(r"[^0-9A-Za-z._-]+", "_", txt)
    cleaned = cleaned.strip("._-")
    return cleaned[:96]


def _parse_utc_range_input(raw: Any, *, field_name: str, end_of_day_for_date: bool) -> datetime:
    txt = str(raw or "").strip()
    if not txt:
        raise ValueError(f"Missing {field_name}")
    date_only = bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", txt))
    try:
        if date_only:
            base = datetime.strptime(txt, "%Y-%m-%d")
            if end_of_day_for_date:
                base = base.replace(hour=23, minute=59, second=59, microsecond=999999)
            return base.replace(tzinfo=timezone.utc)
        parsed = datetime.fromisoformat(txt.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Invalid {field_name}: {txt}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    else:
        parsed = parsed.astimezone(timezone.utc)
    return parsed


def _resolve_requested_backtest_range(args: argparse.Namespace) -> Dict[str, Any]:
    start_raw = str(getattr(args, "start", "") or "").strip()
    end_raw = str(getattr(args, "end", "") or "").strip()
    label_raw = str(getattr(args, "label", "") or "").strip()
    window_id_raw = str(getattr(args, "window_id", "") or "").strip()
    exact_requested = bool(start_raw or end_raw)
    if exact_requested:
        if not start_raw or not end_raw:
            raise ValueError("Both --start and --end are required when using exact date range.")
        start_utc = _parse_utc_range_input(start_raw, field_name="--start", end_of_day_for_date=False)
        end_utc = _parse_utc_range_input(end_raw, field_name="--end", end_of_day_for_date=True)
        if start_utc > end_utc:
            raise ValueError("--start must be earlier than or equal to --end.")
        inclusive_days = max(1, int((end_utc.date() - start_utc.date()).days) + 1)
        return {
            "start_utc": start_utc,
            "end_utc": end_utc,
            "days_effective": inclusive_days,
            "range_unit": "day",
            "range_value": inclusive_days,
            "range_source": "exact",
            "window_id": _safe_run_id(window_id_raw or label_raw),
            "window_label": label_raw,
        }

    end_utc = datetime.now(timezone.utc)
    days_arg = getattr(args, "days", None)
    days_effective: Optional[int] = None
    try:
        if days_arg is not None and str(days_arg).strip() != "":
            days_effective = max(1, int(days_arg))
    except Exception:
        days_effective = None
    if days_effective is not None:
        start_utc = end_utc - timedelta(days=int(days_effective))
        return {
            "start_utc": start_utc,
            "end_utc": end_utc,
            "days_effective": int(days_effective),
            "range_unit": "day",
            "range_value": int(days_effective),
            "range_source": "relative_days",
            "window_id": _safe_run_id(window_id_raw or label_raw),
            "window_label": label_raw,
        }

    months_effective = max(1, int(getattr(args, "months", 1) or 1))
    start_utc = end_utc - timedelta(days=int(months_effective * 30))
    return {
        "start_utc": start_utc,
        "end_utc": end_utc,
        "days_effective": None,
        "range_unit": "month",
        "range_value": int(months_effective),
        "range_source": "relative_months",
        "window_id": _safe_run_id(window_id_raw or label_raw),
        "window_label": label_raw,
    }


def _position_unrealized_r_at_price(pos: Dict[str, Any], current_price: float) -> Optional[float]:
    try:
        entry = float(pos.get("entry_price"))
        side = str(pos.get("type", "")).upper()
        initial_sl = pos.get("initial_sl")
        if initial_sl is None:
            initial_sl = pos.get("sl")
        if initial_sl is None:
            return None
        risk_dist = abs(float(entry) - float(initial_sl))
        if risk_dist <= 0:
            return None
        if side == "BUY":
            move = float(current_price) - float(entry)
        elif side == "SELL":
            move = float(entry) - float(current_price)
        else:
            return None
        return float(move / risk_dist)
    except (TypeError, ValueError):
        return None


def _write_progress_payload(progress_file: str, payload: Dict[str, Any]) -> None:
    if not progress_file:
        return
    try:
        p = os.path.abspath(str(progress_file))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = f"{p}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2, default=str)
        os.replace(tmp, p)
    except Exception:
        # Progress reporting must never break the backtest run.
        return


def _trade_execution_audit_summary_path(*, run_dir: str) -> str:
    return os.path.join(run_dir, "trade_execution_audit_summary.md")


def _build_trade_execution_audit_summary_md(
    *,
    run_id: str,
    run_dir: str,
    audit_df: pd.DataFrame,
) -> str:
    if audit_df is None or audit_df.empty:
        return "\n".join(
            [
                "# Trade Execution Audit Summary",
                "",
                f"- Run ID: `{run_id}`",
                f"- Run directory: `{run_dir}`",
                "- No rows in `trade_execution_audit.csv` (no executed trades).",
            ]
        )

    df = audit_df.copy()
    for col in [
        "sl_distance_price",
        "tp_distance_price",
        "sl_distance_pips",
        "tp_distance_pips",
        "spread_at_entry",
        "signal_entry",
        "fill_price_open",
    ]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    tol = (df["signal_entry"].abs() * 1e-7).fillna(0.0)
    tol = tol.where(tol > 1e-8, 1e-8)
    fill_diff = (df["fill_price_open"] - df["signal_entry"]).abs()
    fill_mismatch = (fill_diff > tol).fillna(False)

    spread_ge_30pct_sl = (df["spread_at_entry"] >= (0.30 * df["sl_distance_price"])).fillna(False)
    sl_lt_2x_spread = (df["sl_distance_price"] < (2.0 * df["spread_at_entry"])).fillna(False)
    tp_lt_sl = (df["tp_distance_price"] < df["sl_distance_price"]).fillna(False)

    lines = [
        "# Trade Execution Audit Summary",
        "",
        f"- Run ID: `{run_id}`",
        f"- Run directory: `{run_dir}`",
        f"- Rows (executed trades audited): `{len(df)}`",
        "",
        "## Required Metrics",
        "",
        f"- mean sl_distance_pips: `{float(df['sl_distance_pips'].mean(skipna=True)):.6f}`",
        f"- median sl_distance_pips: `{float(df['sl_distance_pips'].median(skipna=True)):.6f}`",
        f"- min sl_distance_pips: `{float(df['sl_distance_pips'].min(skipna=True)):.6f}`",
        "",
        f"- mean tp_distance_pips: `{float(df['tp_distance_pips'].mean(skipna=True)):.6f}`",
        "",
        f"- mean spread_at_entry: `{float(df['spread_at_entry'].mean(skipna=True)):.6f}`",
        "",
        f"- percentage where spread >= 30% of sl_distance: `{_safe_pct(int(spread_ge_30pct_sl.sum()), len(df)):.2f}%`",
        f"- percentage where sl_distance < spread * 2: `{_safe_pct(int(sl_lt_2x_spread.sum()), len(df)):.2f}%`",
        f"- percentage where tp_distance < sl_distance: `{_safe_pct(int(tp_lt_sl.sum()), len(df)):.2f}%`",
        f"- percentage where fill_price_open != signal_entry: `{_safe_pct(int(fill_mismatch.sum()), len(df)):.2f}%`",
    ]
    return "\n".join(lines)


def _resolve_max_open_trades(cfg: dict) -> int:
    try:
        risk_cfg = cfg.get("risk", {}) if isinstance(cfg, dict) else {}
        return max(1, int(risk_cfg.get("max_open_trades", 5)))
    except Exception:
        return 5


def _resolve_mt5_credentials(cfg: Dict[str, Any], base_dir: str) -> Tuple[str, str, str]:
    env_path = os.path.join(base_dir, ".env")
    load_dotenv(dotenv_path=env_path, override=False)

    secrets = cfg.get("secrets", {}) if isinstance(cfg, dict) else {}
    mt5_cfg = cfg.get("mt5", {}) if isinstance(cfg, dict) else {}

    login = os.getenv("MT5_LOGIN") or secrets.get("MT5_LOGIN") or mt5_cfg.get("login")
    password = os.getenv("MT5_PASSWORD") or secrets.get("MT5_PASSWORD") or mt5_cfg.get("password")
    server = os.getenv("MT5_SERVER") or secrets.get("MT5_SERVER") or mt5_cfg.get("server")
    if not login or not password or not server:
        raise RuntimeError("MT5 credentials missing. Set MT5_LOGIN/MT5_PASSWORD/MT5_SERVER in .env")
    return str(login), str(password), str(server)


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


def _build_drawdown_stats(equity_curve: pd.DataFrame) -> Dict[str, Any]:
    if equity_curve is None or equity_curve.empty:
        return {
            "max_drawdown_abs": 0.0,
            "max_drawdown_pct": 0.0,
            "max_drawdown_start": None,
            "max_drawdown_end": None,
        }
    eq = equity_curve["equity"].astype(float)
    peak = eq.cummax()
    dd = eq - peak
    dd_pct = dd / peak.replace(0, pd.NA)
    min_idx = int(dd.idxmin())
    max_dd_abs = float(dd.iloc[min_idx])
    max_dd_pct = float(dd_pct.iloc[min_idx]) if pd.notna(dd_pct.iloc[min_idx]) else 0.0
    pre = peak.iloc[: min_idx + 1]
    peak_val = float(pre.max())
    start_idx = int(pre[pre == peak_val].index[0]) if not pre.empty else min_idx
    return {
        "max_drawdown_abs": abs(max_dd_abs),
        "max_drawdown_pct": abs(max_dd_pct) * 100.0,
        "max_drawdown_start": _to_iso(equity_curve.iloc[start_idx]["time"]),
        "max_drawdown_end": _to_iso(equity_curve.iloc[min_idx]["time"]),
    }


def _streaks(pnls: List[float]) -> Dict[str, int]:
    max_win = 0
    max_loss = 0
    cur_win = 0
    cur_loss = 0
    for p in pnls:
        if p > 0:
            cur_win += 1
            cur_loss = 0
        elif p < 0:
            cur_loss += 1
            cur_win = 0
        else:
            cur_win = 0
            cur_loss = 0
        max_win = max(max_win, cur_win)
        max_loss = max(max_loss, cur_loss)
    return {"max_consecutive_wins": max_win, "max_consecutive_losses": max_loss}


def _compute_trade_metrics_for_slice(trades_df: pd.DataFrame) -> Dict[str, Any]:
    if trades_df is None or trades_df.empty:
        return {
            "total_trades": 0,
            "wins": 0,
            "losses": 0,
            "breakeven": 0,
            "win_rate_pct": 0.0,
            "net_profit": 0.0,
            "gross_profit": 0.0,
            "gross_loss": 0.0,
            "profit_factor": None,
            "expectancy_per_trade": 0.0,
            "max_drawdown_abs": 0.0,
            "max_drawdown_pct": 0.0,
        }

    closed = trades_df.copy()
    closed["net_pnl"] = pd.to_numeric(closed.get("net_pnl"), errors="coerce").fillna(0.0)
    if "exit_time" in closed.columns:
        closed["exit_time"] = pd.to_datetime(closed["exit_time"], utc=True, errors="coerce")
        closed = closed.sort_values("exit_time").reset_index(drop=True)

    total = int(len(closed))
    wins = int((closed["net_pnl"] > 0).sum())
    losses = int((closed["net_pnl"] < 0).sum())
    breakeven = int((closed["net_pnl"] == 0).sum())
    gross_profit = float(closed.loc[closed["net_pnl"] > 0, "net_pnl"].sum())
    gross_loss = float(closed.loc[closed["net_pnl"] < 0, "net_pnl"].sum())
    net_profit = float(closed["net_pnl"].sum())
    profit_factor = (gross_profit / abs(gross_loss)) if gross_loss < 0 else None
    win_rate = (wins / total * 100.0) if total else 0.0
    expectancy = (net_profit / total) if total else 0.0

    pnl_curve = closed["net_pnl"].cumsum() if total else pd.Series([], dtype=float)
    if total:
        peak = pnl_curve.cummax()
        dd = pnl_curve - peak
        dd_pct = dd / peak.replace(0, pd.NA)
        max_dd_abs = abs(float(dd.min()))
        dd_pct_min = dd_pct.min()
        max_dd_pct = abs(float(dd_pct_min)) * 100.0 if pd.notna(dd_pct_min) else 0.0
    else:
        max_dd_abs = 0.0
        max_dd_pct = 0.0

    return {
        "total_trades": total,
        "wins": wins,
        "losses": losses,
        "breakeven": breakeven,
        "win_rate_pct": win_rate,
        "net_profit": net_profit,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "profit_factor": profit_factor,
        "expectancy_per_trade": expectancy,
        "max_drawdown_abs": max_dd_abs,
        "max_drawdown_pct": max_dd_pct,
    }


def _compute_temporal_validation(
    trades_df: pd.DataFrame,
    oos_ratio: float,
    walk_forward_folds: int,
) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "oos_ratio": float(oos_ratio),
        "walk_forward_folds": int(walk_forward_folds),
        "oos": {
            "enabled": False,
            "split_time_utc": None,
            "in_sample": _compute_trade_metrics_for_slice(pd.DataFrame()),
            "out_of_sample": _compute_trade_metrics_for_slice(pd.DataFrame()),
        },
        "walk_forward": {
            "enabled": False,
            "folds": [],
            "summary": {
                "fold_count": 0,
                "mean_test_profit_factor": None,
                "median_test_profit_factor": None,
                "mean_test_expectancy": 0.0,
                "total_test_trades": 0,
            },
        },
    }
    if trades_df is None or trades_df.empty or "exit_time" not in trades_df.columns:
        return result

    closed = trades_df.copy()
    closed["exit_time"] = pd.to_datetime(closed["exit_time"], utc=True, errors="coerce")
    closed = closed.dropna(subset=["exit_time"]).sort_values("exit_time").reset_index(drop=True)
    if closed.empty:
        return result

    start_time = closed["exit_time"].iloc[0]
    end_time = closed["exit_time"].iloc[-1]
    if not isinstance(start_time, pd.Timestamp) or not isinstance(end_time, pd.Timestamp):
        return result
    if end_time <= start_time:
        return result

    oos_ratio_safe = float(min(max(float(oos_ratio), 0.0), 0.95))
    if oos_ratio_safe > 0.0:
        split_time = start_time + ((end_time - start_time) * float(1.0 - oos_ratio_safe))
        in_sample = closed[closed["exit_time"] <= split_time].copy()
        out_sample = closed[closed["exit_time"] > split_time].copy()
        result["oos"] = {
            "enabled": True,
            "split_time_utc": _to_iso(split_time.to_pydatetime()),
            "in_sample": _compute_trade_metrics_for_slice(in_sample),
            "out_of_sample": _compute_trade_metrics_for_slice(out_sample),
        }

    folds_safe = max(0, int(walk_forward_folds))
    if folds_safe >= 2:
        boundaries = [start_time + ((end_time - start_time) * (i / folds_safe)) for i in range(0, folds_safe + 1)]
        fold_rows: List[Dict[str, Any]] = []
        test_pf_values: List[float] = []
        test_expectancy_values: List[float] = []
        total_test_trades = 0
        for i in range(1, len(boundaries)):
            test_start = boundaries[i - 1]
            test_end = boundaries[i]
            train_df = closed[closed["exit_time"] < test_start].copy()
            if i == len(boundaries) - 1:
                test_df = closed[(closed["exit_time"] >= test_start) & (closed["exit_time"] <= test_end)].copy()
            else:
                test_df = closed[(closed["exit_time"] >= test_start) & (closed["exit_time"] < test_end)].copy()
            train_metrics = _compute_trade_metrics_for_slice(train_df)
            test_metrics = _compute_trade_metrics_for_slice(test_df)
            fold_row = {
                "fold": i,
                "train_start_utc": _to_iso(start_time.to_pydatetime()),
                "train_end_utc": _to_iso(test_start.to_pydatetime()),
                "test_start_utc": _to_iso(test_start.to_pydatetime()),
                "test_end_utc": _to_iso(test_end.to_pydatetime()),
                "train_trades": int(train_metrics["total_trades"]),
                "test_trades": int(test_metrics["total_trades"]),
                "train_profit_factor": train_metrics["profit_factor"],
                "test_profit_factor": test_metrics["profit_factor"],
                "train_win_rate_pct": train_metrics["win_rate_pct"],
                "test_win_rate_pct": test_metrics["win_rate_pct"],
                "train_expectancy": train_metrics["expectancy_per_trade"],
                "test_expectancy": test_metrics["expectancy_per_trade"],
                "train_net_profit": train_metrics["net_profit"],
                "test_net_profit": test_metrics["net_profit"],
                "test_max_drawdown_pct": test_metrics["max_drawdown_pct"],
            }
            fold_rows.append(fold_row)
            total_test_trades += int(test_metrics["total_trades"])
            pf = test_metrics["profit_factor"]
            if pf is not None and math.isfinite(float(pf)):
                test_pf_values.append(float(pf))
            test_expectancy_values.append(float(test_metrics["expectancy_per_trade"]))

        mean_pf = (sum(test_pf_values) / len(test_pf_values)) if test_pf_values else None
        median_pf = None
        if test_pf_values:
            pf_ser = pd.Series(test_pf_values, dtype=float)
            median_pf = float(pf_ser.median())
        mean_expectancy = (sum(test_expectancy_values) / len(test_expectancy_values)) if test_expectancy_values else 0.0
        result["walk_forward"] = {
            "enabled": True,
            "folds": fold_rows,
            "summary": {
                "fold_count": int(len(fold_rows)),
                "mean_test_profit_factor": float(mean_pf) if mean_pf is not None else None,
                "median_test_profit_factor": float(median_pf) if median_pf is not None else None,
                "mean_test_expectancy": float(mean_expectancy),
                "total_test_trades": int(total_test_trades),
            },
        }
    return result


def _accumulate_blueprint_stage_profile(runtime_stats: Dict[str, Any], bp_diag: Dict[str, Any]) -> None:
    if not isinstance(runtime_stats, dict) or not isinstance(bp_diag, dict):
        return
    profile = runtime_stats.get("blueprint_stage_profile", {})
    if not isinstance(profile, dict):
        profile = {}
    stage_trace = list(bp_diag.get("stage_trace", []) or [])
    if not stage_trace:
        runtime_stats["blueprint_stage_profile"] = profile
        return

    runtime_stats["blueprint_generation_calls"] = int(runtime_stats.get("blueprint_generation_calls", 0) or 0) + 1
    total_elapsed = float(bp_diag.get("generation_elapsed_ms", 0.0) or 0.0)
    runtime_stats["blueprint_generation_elapsed_ms_total"] = float(
        runtime_stats.get("blueprint_generation_elapsed_ms_total", 0.0) or 0.0
    ) + total_elapsed
    runtime_stats["blueprint_generation_elapsed_ms_max"] = max(
        float(runtime_stats.get("blueprint_generation_elapsed_ms_max", 0.0) or 0.0),
        total_elapsed,
    )
    calls = int(runtime_stats.get("blueprint_generation_calls", 0) or 0)
    runtime_stats["blueprint_generation_elapsed_ms_avg"] = (
        float(runtime_stats.get("blueprint_generation_elapsed_ms_total", 0.0) or 0.0) / float(calls)
        if calls > 0
        else 0.0
    )

    for stage in stage_trace:
        if not isinstance(stage, dict):
            continue
        stage_name = str(stage.get("stage") or "").strip() or "UNKNOWN"
        stage_status = str(stage.get("status") or "").strip() or "UNKNOWN"
        elapsed_ms = float(stage.get("elapsed_ms", 0.0) or 0.0)
        node = profile.get(stage_name, {})
        if not isinstance(node, dict):
            node = {}
        node["count"] = int(node.get("count", 0) or 0) + 1
        node["total_elapsed_ms"] = float(node.get("total_elapsed_ms", 0.0) or 0.0) + elapsed_ms
        node["max_elapsed_ms"] = max(float(node.get("max_elapsed_ms", 0.0) or 0.0), elapsed_ms)
        node["avg_elapsed_ms"] = float(node["total_elapsed_ms"]) / float(node["count"])
        status_hist = node.get("status_histogram", {})
        if not isinstance(status_hist, dict):
            status_hist = {}
        status_hist[stage_status] = int(status_hist.get(stage_status, 0) or 0) + 1
        node["status_histogram"] = status_hist
        profile[stage_name] = node
    runtime_stats["blueprint_stage_profile"] = profile


def _build_report(
    trades_df: pd.DataFrame,
    equity_curve_df: pd.DataFrame,
    cfg: Dict[str, Any],
    runtime_stats: Dict[str, Any],
    run_meta: Dict[str, Any],
    temporal_validation: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if trades_df is None:
        trades_df = pd.DataFrame()
    closed = trades_df.copy()

    total = int(len(closed))
    wins = int((closed["net_pnl"] > 0).sum()) if total else 0
    losses = int((closed["net_pnl"] < 0).sum()) if total else 0
    breakeven = int((closed["net_pnl"] == 0).sum()) if total else 0
    gross_profit = float(closed.loc[closed["net_pnl"] > 0, "net_pnl"].sum()) if total else 0.0
    gross_loss = float(closed.loc[closed["net_pnl"] < 0, "net_pnl"].sum()) if total else 0.0
    net_profit = float(closed["net_pnl"].sum()) if total else 0.0
    profit_factor = (gross_profit / abs(gross_loss)) if gross_loss < 0 else None
    win_rate = (wins / total * 100.0) if total else 0.0
    avg_trade = (net_profit / total) if total else 0.0
    avg_win = float(closed.loc[closed["net_pnl"] > 0, "net_pnl"].mean()) if wins else 0.0
    avg_loss = float(closed.loc[closed["net_pnl"] < 0, "net_pnl"].mean()) if losses else 0.0
    expectancy = avg_trade
    rr_mean = float(closed["rr_realized"].dropna().mean()) if total and "rr_realized" in closed.columns else 0.0
    total_commission = float(closed["commission_total"].sum()) if total and "commission_total" in closed.columns else 0.0
    total_slippage = float(closed["slippage_total"].sum()) if total and "slippage_total" in closed.columns else 0.0
    total_swap = float(closed["swap_total"].sum()) if total and "swap_total" in closed.columns else 0.0
    total_costs = float(closed["total_costs"].sum()) if total and "total_costs" in closed.columns else (total_commission + total_slippage + total_swap)
    gross_before_costs = float(closed["gross_pnl"].sum()) if total and "gross_pnl" in closed.columns else net_profit + total_costs

    durations = closed["duration_hours"].astype(float) if total else pd.Series([], dtype=float)
    duration_stats = {
        "avg_hours": float(durations.mean()) if total else 0.0,
        "median_hours": float(durations.median()) if total else 0.0,
        "min_hours": float(durations.min()) if total else 0.0,
        "max_hours": float(durations.max()) if total else 0.0,
        "p90_hours": float(durations.quantile(0.9)) if total else 0.0,
    }

    streak_stats = _streaks(list(closed["net_pnl"].astype(float))) if total else {"max_consecutive_wins": 0, "max_consecutive_losses": 0}
    drawdown_stats = _build_drawdown_stats(equity_curve_df)

    symbol_perf = []
    if total:
        grouped = closed.groupby("symbol")
        for symbol, g in grouped:
            s_total = int(len(g))
            s_wins = int((g["net_pnl"] > 0).sum())
            s_losses = int((g["net_pnl"] < 0).sum())
            s_net = float(g["net_pnl"].sum())
            s_gp = float(g.loc[g["net_pnl"] > 0, "net_pnl"].sum())
            s_gl = float(g.loc[g["net_pnl"] < 0, "net_pnl"].sum())
            s_pf = (s_gp / abs(s_gl)) if s_gl < 0 else None
            symbol_perf.append(
                {
                    "symbol": symbol,
                    "trades": s_total,
                    "wins": s_wins,
                    "losses": s_losses,
                    "win_rate_pct": (s_wins / s_total * 100.0) if s_total else 0.0,
                    "net_pnl": s_net,
                    "gross_profit": s_gp,
                    "gross_loss": s_gl,
                    "profit_factor": s_pf,
                    "avg_pnl": float(g["net_pnl"].mean()) if s_total else 0.0,
                    "avg_duration_hours": float(g["duration_hours"].mean()) if s_total else 0.0,
                    "avg_rr_realized": float(g["rr_realized"].dropna().mean()) if s_total else 0.0,
                    "total_volume_closed": float(g["volume_closed_total"].sum()) if "volume_closed_total" in g else 0.0,
                }
            )
        symbol_perf = sorted(symbol_perf, key=lambda x: x["net_pnl"], reverse=True)

    side_perf: List[Dict[str, Any]] = []
    if total and "side" in closed.columns:
        grouped_side = closed.groupby("side")
        for side_name, g in grouped_side:
            s_total = int(len(g))
            s_wins = int((g["net_pnl"] > 0).sum())
            s_losses = int((g["net_pnl"] < 0).sum())
            s_net = float(g["net_pnl"].sum())
            s_gp = float(g.loc[g["net_pnl"] > 0, "net_pnl"].sum())
            s_gl = float(g.loc[g["net_pnl"] < 0, "net_pnl"].sum())
            s_pf = (s_gp / abs(s_gl)) if s_gl < 0 else None
            side_perf.append(
                {
                    "side": str(side_name),
                    "trades": s_total,
                    "wins": s_wins,
                    "losses": s_losses,
                    "win_rate_pct": (s_wins / s_total * 100.0) if s_total else 0.0,
                    "net_pnl": s_net,
                    "gross_profit": s_gp,
                    "gross_loss": s_gl,
                    "profit_factor": s_pf,
                    "avg_pnl": float(g["net_pnl"].mean()) if s_total else 0.0,
                    "avg_rr_realized": float(g["rr_realized"].dropna().mean()) if s_total else 0.0,
                }
            )
        side_perf = sorted(side_perf, key=lambda x: x.get("net_pnl", 0.0), reverse=True)

    exit_reason_counts = {}
    if total and "exit_reason" in closed.columns:
        counts = closed["exit_reason"].value_counts(dropna=False)
        exit_reason_counts = {str(k): int(v) for k, v in counts.items()}
    avg_rr_by_exit_reason: Dict[str, float] = {}
    if total and "exit_reason" in closed.columns and "rr_realized" in closed.columns:
        rr_grp = closed.groupby("exit_reason")["rr_realized"].mean()
        avg_rr_by_exit_reason = {
            str(k): float(v)
            for k, v in rr_grp.items()
            if pd.notna(v)
        }
    avg_duration_by_exit_reason: Dict[str, float] = {}
    if total and "exit_reason" in closed.columns and "duration_hours" in closed.columns:
        dur_grp = closed.groupby("exit_reason")["duration_hours"].mean()
        avg_duration_by_exit_reason = {
            str(k): float(v)
            for k, v in dur_grp.items()
            if pd.notna(v)
        }

    exits_due_to_be = 0
    exits_due_to_trailing = 0
    if total and "exit_reason" in closed.columns:
        exit_reason_lc = closed["exit_reason"].astype(str).str.lower()
        sl_like = (
            exit_reason_lc.eq("stop_loss")
            | exit_reason_lc.eq("sl_and_tp_hit_sl_first")
            | exit_reason_lc.eq("sl_and_tp_hit_open_distance_sl")
            | exit_reason_lc.eq("sl_and_tp_hit_open_distance_ambiguous_sl_first")
            | exit_reason_lc.eq("sl_and_tp_hit_tp_fallback")
        )
        trail_col = closed["trail_updates_count"].astype(int) if "trail_updates_count" in closed.columns else pd.Series([0] * total)
        be_col = closed["breakeven_applied"].astype(bool) if "breakeven_applied" in closed.columns else pd.Series([False] * total)
        be_updates_col = closed["be_updates_count"].astype(int) if "be_updates_count" in closed.columns else pd.Series([0] * total)
        exits_due_to_trailing = int((sl_like & (trail_col > 0)).sum())
        exits_due_to_be = int((sl_like & (trail_col <= 0) & (be_col | (be_updates_col > 0))).sum())

    volume_mismatch = 0
    if total:
        diff = (closed["volume_initial"].astype(float) - closed["volume_closed_total"].astype(float)).abs()
        volume_mismatch = int((diff > 1e-8).sum())

    management = {
        "trades_with_partial": int((closed["partial_events_count"].astype(int) > 0).sum()) if total else 0,
        "total_partial_events": int(closed["partial_events_count"].astype(int).sum()) if total else 0,
        "total_trailing_updates": int(closed["trail_updates_count"].astype(int).sum()) if total else 0,
        "total_be_updates": int(closed["be_updates_count"].astype(int).sum()) if total and "be_updates_count" in closed.columns else 0,
        "trades_with_breakeven": int(closed["breakeven_applied"].astype(bool).sum()) if total else 0,
        "total_sltp_modifications": int(closed["sltp_modifications"].astype(int).sum()) if total else 0,
        "volume_integrity_mismatches": volume_mismatch,
        "volume_integrity_ok": volume_mismatch == 0,
        "exits_due_to_be": exits_due_to_be,
        "exits_due_to_trailing": exits_due_to_trailing,
    }

    risk_section = {
        "configured_risk_percent": float(runtime_stats.get("risk_percent", 0.0)),
        "configured_max_open_trades": int(runtime_stats.get("max_open_trades", 0)),
        "max_open_positions_observed": int(runtime_stats.get("max_open_positions_observed", 0)),
        "max_open_limit_breached": bool(runtime_stats.get("max_open_positions_observed", 0) > runtime_stats.get("max_open_trades", 0)),
        "duplicate_signal_blocks": int(runtime_stats.get("duplicate_signal_blocks", 0)),
        "max_open_blocks": int(runtime_stats.get("max_open_blocks", 0)),
        "portfolio_risk_blocks": int(runtime_stats.get("portfolio_risk_blocks", 0)),
        "portfolio_risk_reasons": dict(runtime_stats.get("portfolio_risk_reasons", {}) or {}),
        "portfolio_risk_blocks_by_symbol": dict(runtime_stats.get("portfolio_risk_blocks_by_symbol", {}) or {}),
        "orders_skipped_rr_quality": int(runtime_stats.get("orders_skipped_rr_quality", 0) or 0),
        "rr_quality_reasons": dict(runtime_stats.get("rr_quality_reasons", {}) or {}),
        "rr_quality_guard_enabled": bool(runtime_stats.get("rr_quality_guard_enabled", False)),
        "rr_quality_floor": float(runtime_stats.get("rr_quality_floor", 0.0) or 0.0),
        "signals_generated_by_side": dict(runtime_stats.get("signals_generated_by_side", {}) or {}),
        "signals_scheduled_by_side": dict(runtime_stats.get("signals_scheduled_by_side", {}) or {}),
        "orders_executed_by_side": dict(runtime_stats.get("orders_executed_by_side", {}) or {}),
    }

    summary = {
        "initial_balance": float(run_meta.get("initial_balance", 0.0)),
        "final_balance": float(run_meta.get("final_balance", 0.0)),
        "net_profit": net_profit,
        "net_profit_pct": ((float(run_meta.get("final_balance", 0.0)) - float(run_meta.get("initial_balance", 0.0))) / float(run_meta.get("initial_balance", 1.0)) * 100.0)
        if float(run_meta.get("initial_balance", 0.0)) > 0
        else 0.0,
        "total_trades": total,
        "wins": wins,
        "losses": losses,
        "breakeven": breakeven,
        "win_rate_pct": win_rate,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "profit_factor": profit_factor,
        "expectancy_per_trade": expectancy,
        "avg_trade_pnl": avg_trade,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "avg_rr_realized": rr_mean,
        "gross_before_costs": gross_before_costs,
        "total_costs": total_costs,
        "total_commission": total_commission,
        "total_slippage": total_slippage,
        "total_swap": total_swap,
        "collision_resolution_policy": str(
            runtime_stats.get("collision_resolution_policy", run_meta.get("collision_resolution_policy", COLLISION_POLICY_SL_FIRST))
        ),
        "collision_resolved_to_sl": int(runtime_stats.get("collision_resolved_to_sl", 0) or 0),
        "collision_resolved_to_tp": int(runtime_stats.get("collision_resolved_to_tp", 0) or 0),
    }

    report = {
        "run_metadata": run_meta,
        "summary": summary,
        "temporal_validation": temporal_validation or {},
        "drawdown": drawdown_stats,
        "durations": duration_stats,
        "streaks": streak_stats,
        "risk_controls": risk_section,
        "management": management,
        "runtime_flow_stats": runtime_stats,
        "orders_auto_adjusted_spread_floor": int(runtime_stats.get("orders_auto_adjusted_spread_floor", 0) or 0),
        "duplicate_signal_blocks_dedup": int(runtime_stats.get("duplicate_signal_blocks_dedup", 0) or 0),
        "setups_invalidated_count": int(runtime_stats.get("setups_invalidated_count", 0) or 0),
        "invalidation_reasons": dict(runtime_stats.get("invalidation_reasons", {}) or {}),
        "spread_rejects_count": int(runtime_stats.get("spread_rejects_count", 0) or 0),
        "spread_rejects_by_symbol": dict(runtime_stats.get("spread_rejects_by_symbol", {}) or {}),
        "news_filter_unavailable_count": int(runtime_stats.get("news_filter_unavailable_count", 0) or 0),
        "news_filter_blocks_count": int(runtime_stats.get("news_filter_blocks_count", 0) or 0),
        "news_filter_disabled_count": int(runtime_stats.get("news_filter_disabled_count", 0) or 0),
        "news_cache_hits": int(runtime_stats.get("news_cache_hits", 0) or 0),
        "news_cache_misses": int(runtime_stats.get("news_cache_misses", 0) or 0),
        "news_fetch_failures": int(runtime_stats.get("news_fetch_failures", 0) or 0),
        "exceptions_caught_count": int(runtime_stats.get("exceptions_caught_count", 0) or 0),
        "exceptions_by_location": dict(runtime_stats.get("exceptions_by_location", {}) or {}),
        "invalid_levels_reasons": dict(runtime_stats.get("invalid_levels_reasons", {}) or {}),
        "risk_calc_reasons": dict(runtime_stats.get("risk_calc_reasons", {}) or {}),
        "orders_skipped_rr_quality": int(runtime_stats.get("orders_skipped_rr_quality", 0) or 0),
        "rr_quality_reasons": dict(runtime_stats.get("rr_quality_reasons", {}) or {}),
        "rr_quality_guard_enabled": bool(runtime_stats.get("rr_quality_guard_enabled", False)),
        "rr_quality_floor": float(runtime_stats.get("rr_quality_floor", 0.0) or 0.0),
        "sizing_roundups_count": int(runtime_stats.get("sizing_roundups_count", 0) or 0),
        "sizing_roundup_reasons": dict(runtime_stats.get("sizing_roundup_reasons", {}) or {}),
        "exit_reason_counts": exit_reason_counts,
        "exits_due_to_be": exits_due_to_be,
        "exits_due_to_trailing": exits_due_to_trailing,
        "trailing_updates_count": int(management.get("total_trailing_updates", 0) or 0),
        "avg_rr_by_exit_reason": avg_rr_by_exit_reason,
        "time_mgmt_close_count": int(runtime_stats.get("time_mgmt_close_count", 0) or 0),
        "time_mgmt_close_reasons": dict(runtime_stats.get("time_mgmt_close_reasons", {}) or {}),
        "time_mgmt_protected_count": int(runtime_stats.get("time_mgmt_protected_count", 0) or 0),
        "collision_resolution_policy": str(
            runtime_stats.get("collision_resolution_policy", run_meta.get("collision_resolution_policy", COLLISION_POLICY_SL_FIRST))
        ),
        "collision_resolved_to_sl": int(runtime_stats.get("collision_resolved_to_sl", 0) or 0),
        "collision_resolved_to_tp": int(runtime_stats.get("collision_resolved_to_tp", 0) or 0),
        "post_fill_reanchor_count": int(runtime_stats.get("post_fill_reanchor_count", 0) or 0),
        "post_fill_invalid_levels_count": int(runtime_stats.get("post_fill_invalid_levels_count", 0) or 0),
        "post_fill_modify_attempts": int(runtime_stats.get("post_fill_modify_attempts", 0) or 0),
        "post_fill_modify_failures": int(runtime_stats.get("post_fill_modify_failures", 0) or 0),
        "post_fill_force_close_count": int(runtime_stats.get("post_fill_force_close_count", 0) or 0),
        "portfolio_risk_blocks": int(runtime_stats.get("portfolio_risk_blocks", 0) or 0),
        "portfolio_risk_reasons": dict(runtime_stats.get("portfolio_risk_reasons", {}) or {}),
        "portfolio_risk_blocks_by_symbol": dict(runtime_stats.get("portfolio_risk_blocks_by_symbol", {}) or {}),
        "orders_skipped_portfolio_risk": int(runtime_stats.get("orders_skipped_portfolio_risk", 0) or 0),
        "regime_gate_blocks": int(runtime_stats.get("regime_gate_blocks", 0) or 0),
        "regime_gate_reasons": dict(runtime_stats.get("regime_gate_reasons", {}) or {}),
        "regime_gate_regime_counts": dict(runtime_stats.get("regime_gate_regime_counts", {}) or {}),
        "regime_gate_blocks_by_symbol": dict(runtime_stats.get("regime_gate_blocks_by_symbol", {}) or {}),
        "signals_generated_by_side": dict(runtime_stats.get("signals_generated_by_side", {}) or {}),
        "signals_scheduled_by_side": dict(runtime_stats.get("signals_scheduled_by_side", {}) or {}),
        "orders_executed_by_side": dict(runtime_stats.get("orders_executed_by_side", {}) or {}),
        "avg_duration_by_exit_reason": avg_duration_by_exit_reason,
        "symbol_performance": symbol_perf,
        "side_performance": side_perf,
    }
    return report


def _serialize_trade_rows(trades: List[Dict[str, Any]]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for t in trades:
        row = dict(t)
        row["signal_time"] = _to_iso(row.get("signal_time"))
        row["entry_time"] = _to_iso(row.get("entry_time"))
        row["exit_time"] = _to_iso(row.get("exit_time"))
        row["partial_events_json"] = json.dumps(
            [
                {
                    "time": _to_iso(e.get("time")),
                    "price": e.get("price"),
                    "volume": e.get("volume"),
                    "gross_pnl": e.get("gross_pnl"),
                    "commission": e.get("commission"),
                    "slippage_cost": e.get("slippage_cost"),
                    "swap_cost": e.get("swap_cost"),
                    "pnl": e.get("pnl"),
                    "reason": e.get("reason"),
                    "bar_index": e.get("bar_index"),
                }
                for e in (row.get("partial_events") or [])
            ],
            ensure_ascii=False,
        )
        row["close_events_json"] = json.dumps(
            [
                {
                    "time": _to_iso(e.get("time")),
                    "price": e.get("price"),
                    "volume": e.get("volume"),
                    "gross_pnl": e.get("gross_pnl"),
                    "commission": e.get("commission"),
                    "slippage_cost": e.get("slippage_cost"),
                    "swap_cost": e.get("swap_cost"),
                    "pnl": e.get("pnl"),
                    "reason": e.get("reason"),
                    "bar_index": e.get("bar_index"),
                }
                for e in (row.get("close_events") or [])
            ],
            ensure_ascii=False,
        )
        row.pop("partial_events", None)
        row.pop("close_events", None)
        rows.append(row)
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def run_backtest(args: argparse.Namespace) -> Dict[str, Any]:
    reset_exception_counters()
    reset_collision_events()
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg_path_raw = str(getattr(args, "config_path", "") or "").strip()
    cfg_path = os.path.abspath(os.path.expanduser(cfg_path_raw)) if cfg_path_raw else None
    cfg = config_loader.config.load(cfg_path) or {}
    tf_cfg = config_loader.resolve_timeframes(cfg)
    args.timeframe = str(tf_cfg.get("entry_tf") or "M15").upper()

    symbols = args.symbols.split(",") if args.symbols else list(cfg.get("symbols", []))
    symbols = [s.strip().upper() for s in symbols if str(s).strip()]
    if not symbols:
        raise RuntimeError("No symbols configured/provided for backtest.")

    login, password, server = _resolve_mt5_credentials(cfg, base_dir=base_dir)
    login_val = int(login) if str(login).isdigit() else login
    if not mt5.initialize(login=login_val, password=password, server=server):
        raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")

    try:
        account = mt5.account_info()
        account_balance = float(getattr(account, "balance", 0.0)) if account is not None else 0.0

        range_info = _resolve_requested_backtest_range(args)
        start_utc = range_info["start_utc"]
        end_utc = range_info["end_utc"]
        days_effective = range_info["days_effective"]
        range_unit_effective = str(range_info["range_unit"])
        range_value_effective = int(range_info["range_value"])
        range_source_effective = str(range_info["range_source"])
        window_id_effective = str(range_info.get("window_id") or "")
        window_label_effective = str(range_info.get("window_label") or "")
        run_id = _safe_run_id(getattr(args, "run_id", ""))
        if not run_id:
            run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        output_root = args.output_dir or os.path.join(base_dir, "backtest", "output")
        run_dir = os.path.join(output_root, run_id)
        raw_data_dir = os.path.join(run_dir, "raw_data")
        os.makedirs(run_dir, exist_ok=True)
        progress_file = str(getattr(args, "progress_file", "") or "").strip()
        progress_state = {"pct": -1.0, "stage": "", "ts": 0.0}

        def report_progress(
            pct: float,
            stage: str,
            message: str,
            *,
            extra: Optional[Dict[str, Any]] = None,
            force: bool = False,
        ) -> None:
            nonlocal progress_state
            pct_c = max(0.0, min(100.0, float(pct)))
            stage_s = str(stage or "").strip().lower()
            now_ts = time.time()
            should_emit = bool(force)
            if not should_emit:
                if stage_s != str(progress_state.get("stage", "")):
                    should_emit = True
                elif abs(pct_c - float(progress_state.get("pct", -1.0))) >= 0.5:
                    should_emit = True
                elif now_ts - float(progress_state.get("ts", 0.0)) >= 2.0:
                    should_emit = True
            if not should_emit:
                return
            payload: Dict[str, Any] = {
                "ok": True,
                "run_id": str(run_id),
                "run_dir": str(run_dir),
                "progress_pct": round(pct_c, 2),
                "stage": stage_s,
                "message": str(message or ""),
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            }
            if isinstance(extra, dict) and extra:
                payload["meta"] = dict(extra)
            _write_progress_payload(progress_file, payload)
            progress_state = {"pct": pct_c, "stage": stage_s, "ts": now_ts}

        report_progress(
            1.0,
            "init",
            "Backtest initialized",
            extra={
                "months": int(getattr(args, "months", 1) or 1),
                "days": int(days_effective) if days_effective is not None else None,
                "range_unit": str(range_unit_effective),
                "range_value": int(range_value_effective),
                "timeframe": str(args.timeframe),
                "symbols_requested": list(symbols),
            },
            force=True,
        )

        fetch_tf_cfg = dict(tf_cfg)
        report_progress(8.0, "fetch", "Fetching historical candles")
        build_frames_out = _build_symbol_frames(
            symbols=symbols,
            tf_cfg=fetch_tf_cfg,
            start_utc=start_utc,
            end_utc=end_utc,
            output_data_dir=raw_data_dir,
            full_cfg=cfg,
        )
        if isinstance(build_frames_out, tuple) and len(build_frames_out) >= 5:
            (
                symbol_frames,
                sym_info,
                primary_timeframe,
                shared_tf_data,
                unified_tf_requirements,
            ) = build_frames_out[:5]
        else:
            symbol_frames, sym_info, primary_timeframe = build_frames_out
            shared_tf_data = {}
            unified_tf_requirements = compute_unified_timeframe_requirements(cfg if isinstance(cfg, dict) else {})
        report_progress(16.0, "fetch", "Historical candles fetched")
        if not symbol_frames:
            raise RuntimeError("No historical data fetched. Check symbols/connection.")

        symbols = [s for s in symbols if s in symbol_frames]
        if not symbols:
            raise RuntimeError("No symbols with usable historical data.")
        symbol_cfg_map = build_symbol_cfg_map(cfg if isinstance(cfg, dict) else {}, symbols)

        initial_balance = float(args.initial_balance) if args.initial_balance is not None else (account_balance if account_balance > 0 else 10000.0)

        risk_percent = _resolve_risk_percent(cfg)
        max_open_trades = _resolve_max_open_trades(cfg)
        risk_cfg = cfg.get("risk", {}) if isinstance(cfg, dict) else {}
        cost_cfg = {
            "commission_per_lot_per_side": risk_cfg.get("commission_per_lot_per_side", 0.0),
            "commission_per_lot_per_side_by_symbol": risk_cfg.get("commission_per_lot_per_side_by_symbol", {}),
            "slippage_points": risk_cfg.get("slippage_points", 0.0),
            "slippage_points_by_symbol": risk_cfg.get("slippage_points_by_symbol", {}),
            "swap_per_lot_per_day_buy": risk_cfg.get("swap_per_lot_per_day_buy", 0.0),
            "swap_per_lot_per_day_sell": risk_cfg.get("swap_per_lot_per_day_sell", 0.0),
            "swap_per_lot_per_day_buy_by_symbol": risk_cfg.get("swap_per_lot_per_day_buy_by_symbol", {}),
            "swap_per_lot_per_day_sell_by_symbol": risk_cfg.get("swap_per_lot_per_day_sell_by_symbol", {}),
        }
        try:
            max_lot_cap_cfg = float(risk_cfg.get("max_lot_cap", 1.0))
            min_volume_policy_cfg = str(risk_cfg.get("min_volume_policy", "REJECT")).strip().upper()
            max_risk_mult_rounding_cfg = float(risk_cfg.get("max_risk_multiplier_when_rounding", 1.2))
            max_spread_cfg = float(risk_cfg.get("max_spread", 0.0))
            min_sl_spread_ratio_cfg = float(risk_cfg.get("min_sl_spread_ratio", 0.0))
            auto_adjust_sl_for_spread_cfg = bool(risk_cfg.get("auto_adjust_sl_for_spread", False))
        except Exception:
            max_lot_cap_cfg = 1.0
            min_volume_policy_cfg = "REJECT"
            max_risk_mult_rounding_cfg = 1.2
            max_spread_cfg = 0.0
            min_sl_spread_ratio_cfg = 0.0
            auto_adjust_sl_for_spread_cfg = False
        execution_cfg = cfg.get("execution", {}) if isinstance(cfg, dict) else {}
        trail_atr_multiplier = float(execution_cfg.get("trail_atr_multiplier", 0.2))
        atr_window = int(execution_cfg.get("atr_window", 14))
        partial_tp_pct = float(execution_cfg.get("partial_tp_pct", 0.5))
        partial_rr = float(execution_cfg.get("partial_rr", 2.0))
        be_enabled = bool(execution_cfg.get("be_enabled", True))
        be_trigger_rr = float(execution_cfg.get("be_trigger_rr", 1.0))
        be_offset_ticks = int(execution_cfg.get("be_offset_ticks", 0))
        trailing_enabled = bool(execution_cfg.get("trailing_enabled", True))
        trailing_start_rr = float(execution_cfg.get("trailing_start_rr", 0.0))
        trailing_step_rr = float(execution_cfg.get("trailing_step_rr", 0.0))
        time_mgmt_cfg = {
            "time_mgmt_enabled": bool(execution_cfg.get("time_mgmt_enabled", False)),
            "time_mgmt_entry_tf_only": bool(execution_cfg.get("time_mgmt_entry_tf_only", True)),
            "time_mgmt_grace_bars": int(execution_cfg.get("time_mgmt_grace_bars", 12)),
            "time_mgmt_protection_bars": int(execution_cfg.get("time_mgmt_protection_bars", 24)),
            "time_mgmt_hard_bars": int(execution_cfg.get("time_mgmt_hard_bars", 48)),
            "time_mgmt_allow_loss_exit": bool(execution_cfg.get("time_mgmt_allow_loss_exit", False)),
            "time_mgmt_max_loss_r_multiple": float(execution_cfg.get("time_mgmt_max_loss_r_multiple", 0.2)),
            "time_mgmt_min_progress_r": float(execution_cfg.get("time_mgmt_min_progress_r", 0.2)),
        }
        verbose_management_logs = bool(execution_cfg.get("verbose_management_logs", False))
        strategy_cfg = cfg.get("strategy", {}) if isinstance(cfg, dict) else {}
        backtest_disable_news_filter = bool(strategy_cfg.get("backtest_disable_news_filter", True))
        if backtest_disable_news_filter:
            strategy_cfg["news_filter_enabled"] = False
            if isinstance(cfg, dict):
                cfg.setdefault("strategy", {})
                if isinstance(cfg.get("strategy"), dict):
                    cfg["strategy"]["news_filter_enabled"] = False
            logging.info("Backtest news filter disabled by config (strategy.backtest_disable_news_filter=true)")
        dedup_enabled = bool(strategy_cfg.get("signal_dedup_enabled", False))
        dedup_cooldown_bars = max(1, int(strategy_cfg.get("signal_dedup_cooldown_bars", 12)))
        dedup_bucket_atr_mult = float(strategy_cfg.get("signal_dedup_atr_bucket_mult", 0.25))
        setup_invalidation_enabled = bool(strategy_cfg.get("setup_invalidation_enabled", False))
        setup_invalidation_move_atr_mult = float(strategy_cfg.get("setup_invalidation_move_atr_mult", 1.5))
        setup_invalidation_apply_on_scheduled_market_orders = bool(
            strategy_cfg.get("setup_invalidation_apply_on_scheduled_market_orders", True)
        )
        rr_quality_guard_enabled = bool(strategy_cfg.get("rr_quality_guard_enabled", False))
        min_rr_quality_floor = float(strategy_cfg.get("min_rr_quality_floor", 0.0) or 0.0)
        logging_cfg = cfg.get("logging", {}) if isinstance(cfg, dict) else {}
        signal_log_enabled = bool(logging_cfg.get("signal_detect_log_enabled", False))
        signal_log_level = level_from_name(logging_cfg.get("signal_detect_log_min_level", "DEBUG"), default=logging.DEBUG)
        if signal_log_enabled:
            install_signal_console_coloring()
        backtest_cfg = cfg.get("backtest", {}) if isinstance(cfg, dict) else {}
        if not isinstance(backtest_cfg, dict):
            backtest_cfg = {}
        post_backtest_analytics_enabled = bool(backtest_cfg.get("post_backtest_analytics_enabled", True))
        if bool(getattr(args, "skip_post_backtest", False)):
            post_backtest_analytics_enabled = False
        strategy_blueprint_cfg = cfg.get("strategy_blueprint", {}) if isinstance(cfg, dict) else {}
        if not isinstance(strategy_blueprint_cfg, dict):
            strategy_blueprint_cfg = {}
        stage_trace_enabled = bool(
            getattr(args, "stage_trace", False)
            or backtest_cfg.get("stage_trace_enabled", False)
            or strategy_blueprint_cfg.get("stage_trace_enabled", False)
        )
        runtime_profile_enabled = bool(
            getattr(args, "runtime_profile", False)
            or backtest_cfg.get("runtime_profile_enabled", False)
            or strategy_blueprint_cfg.get("runtime_profile_enabled", False)
            or stage_trace_enabled
        )
        candle_audit_enabled = bool(
            strategy_blueprint_cfg.get("candle_audit_enabled", True)
        )

        def _apply_blueprint_diag_flags(target_cfg: Any) -> None:
            if not isinstance(target_cfg, dict):
                return
            bp_node = target_cfg.setdefault("strategy_blueprint", {})
            if not isinstance(bp_node, dict):
                bp_node = {}
                target_cfg["strategy_blueprint"] = bp_node
            bp_node["stage_trace_enabled"] = bool(stage_trace_enabled)
            bp_node["runtime_profile_enabled"] = bool(runtime_profile_enabled)
            bp_node["candle_audit_enabled"] = bool(candle_audit_enabled)

        _apply_blueprint_diag_flags(cfg)
        for _sym_cfg in symbol_cfg_map.values():
            _apply_blueprint_diag_flags(_sym_cfg)
        oos_ratio_cfg = backtest_cfg.get("oos_ratio", 0.3)
        wf_folds_cfg = backtest_cfg.get("walk_forward_folds", 4)
        collision_policy_cfg = backtest_cfg.get("collision_resolution_policy", COLLISION_POLICY_SL_FIRST)
        simulate_bid_ask_fills_cfg = bool(backtest_cfg.get("simulate_bid_ask_fills", True))
        spread_aware_stop_triggers_cfg = bool(backtest_cfg.get("spread_aware_stop_triggers", True))
        gap_exit_at_open_cfg = bool(backtest_cfg.get("gap_exit_at_open", True))
        spread_points_default_cfg = _coerce_positive_float(backtest_cfg.get("spread_points_default", 0.0), 0.0)
        spread_points_by_symbol_cfg = _normalize_symbol_cost_map(backtest_cfg.get("spread_points_by_symbol"))
        try:
            oos_ratio = float(args.oos_ratio) if args.oos_ratio is not None else float(oos_ratio_cfg)
        except Exception:
            oos_ratio = 0.3
        try:
            walk_forward_folds = int(args.walk_forward_folds) if args.walk_forward_folds is not None else int(wf_folds_cfg)
        except Exception:
            walk_forward_folds = 4
        collision_policy = _normalize_collision_policy(
            args.collision_policy if getattr(args, "collision_policy", None) is not None else collision_policy_cfg
        )
        oos_ratio = float(min(max(oos_ratio, 0.0), 0.95))
        walk_forward_folds = max(0, int(walk_forward_folds))
        broker = BacktestBroker(
            symbol_info=sym_info,
            initial_balance=initial_balance,
            cost_cfg=cost_cfg,
            collision_policy=collision_policy,
            simulate_bid_ask_fills=simulate_bid_ask_fills_cfg,
            spread_aware_stop_triggers=spread_aware_stop_triggers_cfg,
            gap_exit_at_open=gap_exit_at_open_cfg,
            spread_points_default=spread_points_default_cfg,
            spread_points_by_symbol=spread_points_by_symbol_cfg,
        )

        time_index: Dict[datetime, List[Tuple[str, int]]] = {}
        for symbol in symbols:
            df = symbol_frames[symbol]["df_entry"]
            for idx, t in enumerate(df["time"].tolist()):
                py_t = t.to_pydatetime() if hasattr(t, "to_pydatetime") else t
                if py_t.tzinfo is None:
                    py_t = py_t.replace(tzinfo=timezone.utc)
                time_index.setdefault(py_t, []).append((symbol, idx))
        timeline_all = sorted(time_index.keys())
        timeline = [t for t in timeline_all if t >= start_utc]
        if not timeline:
            # Synthetic/unit-test fixtures may not overlap requested period; keep
            # historical timeline to preserve deterministic test behavior.
            timeline = list(timeline_all)
        if not timeline:
            raise RuntimeError("Timeline is empty after loading historical data.")
        total_symbol_bars = 0
        for t in timeline:
            total_symbol_bars += int(len(time_index.get(t, [])))
        total_symbol_bars = max(1, int(total_symbol_bars))
        processed_symbol_bars = 0
        report_progress(
            20.0,
            "simulate",
            "Starting simulation loop",
            extra={"timeline_bars": int(len(timeline)), "symbol_bars": int(total_symbol_bars)},
        )

        pending_orders: List[PendingOrder] = []
        signal_dedup_state_by_symbol: Dict[str, Dict[Tuple[str, str, str, str, int], int]] = {}
        last_close_by_symbol: Dict[str, float] = {}
        last_bar_index_by_symbol: Dict[str, int] = {}
        equity_rows: List[Dict[str, Any]] = []
        trade_execution_audit_rows: List[Dict[str, Any]] = []
        strategy_stage_trace_rows: List[Dict[str, Any]] = []
        blueprint_candle_audit_rows: List[Dict[str, Any]] = []
        runtime_stats = {
            "risk_percent": risk_percent,
            "max_open_trades": max_open_trades,
            "bars_processed": 0,
            "signals_generated": 0,
            "signals_generated_by_side": {},
            "signals_generated_by_symbol": {},
            "signals_scheduled": 0,
            "signals_scheduled_by_side": {},
            "signals_scheduled_by_symbol": {},
            "duplicate_signal_blocks": 0,
            "duplicate_signal_block_reasons": {},
            "duplicate_signal_blocks_by_symbol": {},
            "duplicate_signal_blocks_dedup": 0,
            "max_open_blocks": 0,
            "orders_executed": 0,
            "orders_executed_by_side": {},
            "orders_executed_by_symbol": {},
            "orders_skipped_invalid_levels": 0,
            "orders_skipped_risk_calc": 0,
            "orders_auto_adjusted_spread_floor": 0,
            "invalid_levels_reasons": {},
            "risk_calc_reasons": {},
            "sizing_roundups_count": 0,
            "sizing_roundup_reasons": {},
            "orders_skipped_duplicate_open": 0,
            "orders_skipped_duplicate_open_reasons": {},
            "orders_skipped_duplicate_open_by_symbol": {},
            "orders_skipped_max_open": 0,
            "orders_skipped_portfolio_risk": 0,
            "orders_skipped_no_next_bar": 0,
            "orders_skipped_rr_quality": 0,
            "setups_invalidated_count": 0,
            "invalidation_reasons": {},
            "rr_quality_reasons": {},
            "rr_quality_guard_enabled": bool(rr_quality_guard_enabled),
            "rr_quality_floor": float(min_rr_quality_floor),
            "collision_resolution_policy": str(collision_policy),
            "collision_resolved_to_sl": 0,
            "collision_resolved_to_tp": 0,
            "simulate_bid_ask_fills": bool(simulate_bid_ask_fills_cfg),
            "spread_aware_stop_triggers": bool(spread_aware_stop_triggers_cfg),
            "gap_exit_at_open": bool(gap_exit_at_open_cfg),
            "spread_points_default": float(spread_points_default_cfg),
            "spread_points_by_symbol": dict(spread_points_by_symbol_cfg),
            "spread_rejects_count": 0,
            "spread_rejects_by_symbol": {},
            "news_filter_unavailable_count": 0,
            "news_filter_blocks_count": 0,
            "news_filter_disabled_count": 0,
            "news_cache_hits": 0,
            "news_cache_misses": 0,
            "news_fetch_failures": 0,
            "exceptions_caught_count": 0,
            "exceptions_by_location": {},
            "portfolio_risk_blocks": 0,
            "portfolio_risk_reasons": {},
            "portfolio_risk_blocks_by_symbol": {},
            "regime_gate_blocks": 0,
            "regime_gate_reasons": {},
            "regime_gate_regime_counts": {},
            "regime_gate_blocks_by_symbol": {},
            "sweep_candidates_found": 0,
            "sweep_candidates_buy_found": 0,
            "sweep_candidates_sell_found": 0,
            "sweep_candidates_rejected_reason": {},
            "time_mgmt_close_count": 0,
            "time_mgmt_close_reasons": {},
            "time_mgmt_protected_count": 0,
            "post_fill_reanchor_count": 0,
            "post_fill_invalid_levels_count": 0,
            "post_fill_modify_attempts": 0,
            "post_fill_modify_failures": 0,
            "post_fill_force_close_count": 0,
            "gap_exit_stop_loss_count": 0,
            "gap_exit_take_profit_count": 0,
            "blueprint_detected_count": 0,
            "blueprint_accepted_count": 0,
            "blueprint_reject_count": 0,
            "blueprint_reason_histogram": {},
            "blueprint_state_histogram": {},
            "blueprint_funnel_by_symbol": {},
            "blueprint_stage_trace_enabled": bool(stage_trace_enabled),
            "blueprint_runtime_profile_enabled": bool(runtime_profile_enabled),
            "blueprint_stage_profile": {},
            "blueprint_generation_calls": 0,
            "blueprint_generation_elapsed_ms_total": 0.0,
            "blueprint_generation_elapsed_ms_max": 0.0,
            "blueprint_generation_elapsed_ms_avg": 0.0,
            "itee_cache_hits": 0,
            "itee_cache_misses": 0,
        }
        symbol_runtime_cfg_cache: Dict[str, Dict[str, Any]] = {}

        def _runtime_cfg_for_symbol(symbol: str) -> Dict[str, Any]:
            sym_key = str(symbol).upper()
            cached = symbol_runtime_cfg_cache.get(sym_key)
            if cached is not None:
                return cached
            cfg_symbol = symbol_cfg_map.get(sym_key, cfg if isinstance(cfg, dict) else {})
            strategy_cfg_symbol = cfg_symbol.get("strategy", {}) if isinstance(cfg_symbol, dict) else {}
            risk_cfg_symbol = cfg_symbol.get("risk", {}) if isinstance(cfg_symbol, dict) else {}
            execution_cfg_symbol = cfg_symbol.get("execution", {}) if isinstance(cfg_symbol, dict) else {}
            raw_scale_in_conf = strategy_cfg_symbol.get("scale_in_min_confidence", 85.0)
            raw_scale_in_bars = strategy_cfg_symbol.get("scale_in_min_bars_since_last_entry", 8)
            runtime_cfg = {
                "cfg_symbol": cfg_symbol,
                "strategy_cfg_symbol": strategy_cfg_symbol,
                "risk_cfg_symbol": risk_cfg_symbol,
                "execution_cfg_symbol": execution_cfg_symbol,
                "dedup_enabled_symbol": bool(strategy_cfg_symbol.get("signal_dedup_enabled", dedup_enabled)),
                "dedup_cooldown_bars_symbol": max(
                    1,
                    int(strategy_cfg_symbol.get("signal_dedup_cooldown_bars", dedup_cooldown_bars)),
                ),
                "max_same_symbol_side_positions": max(
                    1,
                    int(strategy_cfg_symbol.get("max_same_symbol_side_positions", 1) or 1),
                ),
                "max_pending_same_symbol_side_orders": max(
                    1,
                    int(strategy_cfg_symbol.get("max_pending_same_symbol_side_orders", 1) or 1),
                ),
                "scale_in_min_confidence": 85.0 if raw_scale_in_conf is None else float(raw_scale_in_conf),
                "scale_in_min_bars_since_last_entry": max(0, int(8 if raw_scale_in_bars is None else raw_scale_in_bars)),
                "scale_in_require_existing_profit": bool(
                    strategy_cfg_symbol.get("scale_in_require_existing_profit", False)
                ),
                "scale_in_min_unrealized_r": float(
                    strategy_cfg_symbol.get("scale_in_min_unrealized_r", 0.0) or 0.0
                ),
                "dedup_bucket_atr_mult_symbol": float(
                    strategy_cfg_symbol.get("signal_dedup_atr_bucket_mult", dedup_bucket_atr_mult)
                ),
                "setup_invalidation_enabled_symbol": bool(
                    strategy_cfg_symbol.get("setup_invalidation_enabled", setup_invalidation_enabled)
                ),
                "setup_invalidation_move_atr_mult_symbol": float(
                    strategy_cfg_symbol.get("setup_invalidation_move_atr_mult", setup_invalidation_move_atr_mult)
                ),
                "setup_invalidation_apply_market_symbol": bool(
                    strategy_cfg_symbol.get(
                        "setup_invalidation_apply_on_scheduled_market_orders",
                        setup_invalidation_apply_on_scheduled_market_orders,
                    )
                ),
                "rr_quality_guard_enabled_symbol": bool(
                    strategy_cfg_symbol.get("rr_quality_guard_enabled", rr_quality_guard_enabled)
                ),
                "min_rr_quality_floor_symbol": float(
                    strategy_cfg_symbol.get("min_rr_quality_floor", min_rr_quality_floor) or 0.0
                ),
                "max_lot_cap_cfg_symbol": float(risk_cfg_symbol.get("max_lot_cap", max_lot_cap_cfg) or max_lot_cap_cfg),
                "min_volume_policy_cfg_symbol": str(
                    risk_cfg_symbol.get("min_volume_policy", min_volume_policy_cfg)
                ).strip().upper(),
                "max_risk_mult_rounding_cfg_symbol": float(
                    risk_cfg_symbol.get("max_risk_multiplier_when_rounding", max_risk_mult_rounding_cfg)
                    or max_risk_mult_rounding_cfg
                ),
                "max_spread_cfg_symbol": float(risk_cfg_symbol.get("max_spread", max_spread_cfg) or 0.0),
                "min_sl_spread_ratio_cfg_symbol": float(
                    risk_cfg_symbol.get("min_sl_spread_ratio", min_sl_spread_ratio_cfg) or 0.0
                ),
                "auto_adjust_sl_for_spread_cfg_symbol": bool(
                    risk_cfg_symbol.get("auto_adjust_sl_for_spread", auto_adjust_sl_for_spread_cfg)
                ),
                "atr_window_symbol": int(execution_cfg_symbol.get("atr_window", atr_window)),
                "risk_percent_symbol": _resolve_risk_percent(cfg_symbol if isinstance(cfg_symbol, dict) else {}),
                "trail_atr_multiplier_symbol": float(
                    execution_cfg_symbol.get("trail_atr_multiplier", trail_atr_multiplier)
                ),
                "partial_tp_pct_symbol": float(execution_cfg_symbol.get("partial_tp_pct", partial_tp_pct)),
                "partial_rr_symbol": float(execution_cfg_symbol.get("partial_rr", partial_rr)),
                "be_enabled_symbol": bool(execution_cfg_symbol.get("be_enabled", be_enabled)),
                "be_trigger_rr_symbol": float(execution_cfg_symbol.get("be_trigger_rr", be_trigger_rr)),
                "be_offset_ticks_symbol": int(execution_cfg_symbol.get("be_offset_ticks", be_offset_ticks)),
                "trailing_enabled_symbol": bool(execution_cfg_symbol.get("trailing_enabled", trailing_enabled)),
                "trailing_start_rr_symbol": float(
                    execution_cfg_symbol.get("trailing_start_rr", trailing_start_rr)
                ),
                "trailing_step_rr_symbol": float(execution_cfg_symbol.get("trailing_step_rr", trailing_step_rr)),
                "time_mgmt_cfg_symbol": {
                    "time_mgmt_enabled": bool(
                        execution_cfg_symbol.get("time_mgmt_enabled", time_mgmt_cfg.get("time_mgmt_enabled", False))
                    ),
                    "time_mgmt_entry_tf_only": bool(
                        execution_cfg_symbol.get(
                            "time_mgmt_entry_tf_only", time_mgmt_cfg.get("time_mgmt_entry_tf_only", True)
                        )
                    ),
                    "time_mgmt_grace_bars": int(
                        execution_cfg_symbol.get("time_mgmt_grace_bars", time_mgmt_cfg.get("time_mgmt_grace_bars", 12))
                    ),
                    "time_mgmt_protection_bars": int(
                        execution_cfg_symbol.get(
                            "time_mgmt_protection_bars", time_mgmt_cfg.get("time_mgmt_protection_bars", 24)
                        )
                    ),
                    "time_mgmt_hard_bars": int(
                        execution_cfg_symbol.get("time_mgmt_hard_bars", time_mgmt_cfg.get("time_mgmt_hard_bars", 48))
                    ),
                    "time_mgmt_allow_loss_exit": bool(
                        execution_cfg_symbol.get(
                            "time_mgmt_allow_loss_exit", time_mgmt_cfg.get("time_mgmt_allow_loss_exit", False)
                        )
                    ),
                    "time_mgmt_max_loss_r_multiple": float(
                        execution_cfg_symbol.get(
                            "time_mgmt_max_loss_r_multiple",
                            time_mgmt_cfg.get("time_mgmt_max_loss_r_multiple", 0.2),
                        )
                    ),
                    "time_mgmt_min_progress_r": float(
                        execution_cfg_symbol.get(
                            "time_mgmt_min_progress_r", time_mgmt_cfg.get("time_mgmt_min_progress_r", 0.2)
                        )
                    ),
                },
                "verbose_management_logs_symbol": bool(
                    execution_cfg_symbol.get("verbose_management_logs", verbose_management_logs)
                ),
            }
            symbol_runtime_cfg_cache[sym_key] = runtime_cfg
            return runtime_cfg

        for bar_time in timeline:
            bars = sorted(time_index.get(bar_time, []), key=lambda x: x[0])
            for symbol, idx in bars:
                bundle = symbol_frames[symbol]
                df = bundle["df_entry"]
                bar = df.iloc[idx]
                sym_runtime_cfg = _runtime_cfg_for_symbol(symbol)
                cfg_symbol = sym_runtime_cfg["cfg_symbol"]
                strategy_cfg_symbol = sym_runtime_cfg["strategy_cfg_symbol"]
                risk_cfg_symbol = sym_runtime_cfg["risk_cfg_symbol"]
                dedup_enabled_symbol = bool(sym_runtime_cfg["dedup_enabled_symbol"])
                dedup_cooldown_bars_symbol = int(sym_runtime_cfg["dedup_cooldown_bars_symbol"])
                max_same_symbol_side_positions = int(sym_runtime_cfg["max_same_symbol_side_positions"])
                max_pending_same_symbol_side_orders = int(sym_runtime_cfg["max_pending_same_symbol_side_orders"])
                scale_in_min_confidence = float(sym_runtime_cfg["scale_in_min_confidence"])
                scale_in_min_bars_since_last_entry = int(sym_runtime_cfg["scale_in_min_bars_since_last_entry"])
                scale_in_require_existing_profit = bool(sym_runtime_cfg["scale_in_require_existing_profit"])
                scale_in_min_unrealized_r = float(sym_runtime_cfg["scale_in_min_unrealized_r"])
                dedup_bucket_atr_mult_symbol = float(sym_runtime_cfg["dedup_bucket_atr_mult_symbol"])
                setup_invalidation_enabled_symbol = bool(sym_runtime_cfg["setup_invalidation_enabled_symbol"])
                setup_invalidation_move_atr_mult_symbol = float(
                    sym_runtime_cfg["setup_invalidation_move_atr_mult_symbol"]
                )
                setup_invalidation_apply_market_symbol = bool(
                    sym_runtime_cfg["setup_invalidation_apply_market_symbol"]
                )
                rr_quality_guard_enabled_symbol = bool(sym_runtime_cfg["rr_quality_guard_enabled_symbol"])
                min_rr_quality_floor_symbol = float(sym_runtime_cfg["min_rr_quality_floor_symbol"])
                max_lot_cap_cfg_symbol = float(sym_runtime_cfg["max_lot_cap_cfg_symbol"])
                min_volume_policy_cfg_symbol = str(sym_runtime_cfg["min_volume_policy_cfg_symbol"])
                max_risk_mult_rounding_cfg_symbol = float(sym_runtime_cfg["max_risk_mult_rounding_cfg_symbol"])
                max_spread_cfg_symbol = float(sym_runtime_cfg["max_spread_cfg_symbol"])
                min_sl_spread_ratio_cfg_symbol = float(sym_runtime_cfg["min_sl_spread_ratio_cfg_symbol"])
                auto_adjust_sl_for_spread_cfg_symbol = bool(sym_runtime_cfg["auto_adjust_sl_for_spread_cfg_symbol"])
                atr_window_symbol = int(sym_runtime_cfg["atr_window_symbol"])
                risk_percent_symbol = float(sym_runtime_cfg["risk_percent_symbol"])
                bar_open_mid = float(bar["open"])
                atr_for_setup_invalidation = _bundle_runtime_atr(bundle, idx, period=atr_window_symbol)
                trend_state_now = str(bar.get("trend_state", "NEUTRAL")).strip().upper()
                due = [o for o in pending_orders if o.symbol == symbol and o.execute_time == bar_time]
                if not due:
                    continue
                for order in due:
                    side = order.side.upper()
                    open_price = broker.compute_entry_fill_price(symbol=symbol, side=side, mid_open=bar_open_mid)
                    reason_codes: List[str] = []
                    post_fill_reanchor_applied = False
                    inv_reason = get_setup_invalidation_reason(
                        direction=side,
                        setup_entry=float(order.signal_entry),
                    current_price=float(open_price),
                    atr_value=float(atr_for_setup_invalidation),
                    max_move_atr_mult=float(setup_invalidation_move_atr_mult_symbol),
                    trend_state=trend_state_now,
                    enabled=bool(setup_invalidation_enabled_symbol and setup_invalidation_apply_market_symbol),
                )
                    if inv_reason:
                        runtime_stats["setups_invalidated_count"] += 1
                        inv_hist = runtime_stats.get("invalidation_reasons", {})
                        inv_hist[str(inv_reason)] = int(inv_hist.get(str(inv_reason), 0)) + 1
                        runtime_stats["invalidation_reasons"] = inv_hist
                        broker.management_events.append(
                            {
                                "time": _to_iso(bar_time),
                                "symbol": symbol,
                                "event": "SETUP_INVALIDATED",
                                "event_type": "SETUP_INVALIDATED",
                                "reason": str(inv_reason),
                                "key": str(order.signal_key),
                                "cooldown_remaining": 0,
                                "direction": side,
                                "signal_time": _to_iso(order.signal_time),
                                "execute_time": _to_iso(order.execute_time),
                            }
                        )
                        continue
                    if len(broker.open_positions) >= max_open_trades:
                        runtime_stats["orders_skipped_max_open"] += 1
                        continue
                    open_same_side_positions = [
                        _p
                        for _p in list(broker.open_positions.values())
                        if str(_p.get("symbol", "")) == str(symbol) and str(_p.get("type", "")).upper() == str(side).upper()
                    ]
                    same_family_positions = [
                        _p
                        for _p in open_same_side_positions
                        if _position_matches_setup_family(
                            _p,
                            setup_family_key=str(getattr(order, "setup_family_key", "") or ""),
                            signal_key=str(order.signal_key),
                            setup_type=order.setup_type,
                            setup_level_bucket=order.setup_level_bucket,
                        )
                    ]
                    open_same_side_count = len(same_family_positions)
                    if open_same_side_count >= int(max_same_symbol_side_positions):
                        runtime_stats["orders_skipped_duplicate_open"] += 1
                        dup_hist = runtime_stats.get("orders_skipped_duplicate_open_reasons", {})
                        dup_hist["OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT"] = int(
                            dup_hist.get("OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT", 0)
                        ) + 1
                        runtime_stats["orders_skipped_duplicate_open_reasons"] = dup_hist
                        dup_sym = runtime_stats.get("orders_skipped_duplicate_open_by_symbol", {})
                        dup_sym[str(symbol)] = int(dup_sym.get(str(symbol), 0) or 0) + 1
                        runtime_stats["orders_skipped_duplicate_open_by_symbol"] = dup_sym
                        broker.management_events.append(
                            {
                                "time": _to_iso(bar_time),
                                "symbol": symbol,
                                "event": "ORDER_BLOCK",
                                "event_type": "ORDER_BLOCK",
                                "reason": "OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT",
                                "direction": side,
                                "detail": json.dumps(
                                    {
                                        "open_same_family_count": int(open_same_side_count),
                                        "limit": int(max_same_symbol_side_positions),
                                        "signal_key": str(order.signal_key),
                                        "setup_type": str(order.setup_type),
                                        "setup_level_bucket": int(order.setup_level_bucket),
                                    },
                                    ensure_ascii=False,
                                ),
                            }
                        )
                        continue
                    if open_same_side_count > 0 and int(max_same_symbol_side_positions) > 1:
                        if bool(scale_in_require_existing_profit):
                            best_unrealized_r: Optional[float] = None
                            for _p in same_family_positions:
                                r_now = _position_unrealized_r_at_price(_p, float(open_price))
                                if r_now is None:
                                    continue
                                best_unrealized_r = r_now if best_unrealized_r is None else max(best_unrealized_r, r_now)
                            if best_unrealized_r is None or float(best_unrealized_r) < float(scale_in_min_unrealized_r):
                                runtime_stats["orders_skipped_duplicate_open"] += 1
                                dup_hist = runtime_stats.get("orders_skipped_duplicate_open_reasons", {})
                                dup_hist["OPEN_POSITION_SCALEIN_NOT_IN_PROFIT"] = int(
                                    dup_hist.get("OPEN_POSITION_SCALEIN_NOT_IN_PROFIT", 0)
                                ) + 1
                                runtime_stats["orders_skipped_duplicate_open_reasons"] = dup_hist
                                dup_sym = runtime_stats.get("orders_skipped_duplicate_open_by_symbol", {})
                                dup_sym[str(symbol)] = int(dup_sym.get(str(symbol), 0) or 0) + 1
                                runtime_stats["orders_skipped_duplicate_open_by_symbol"] = dup_sym
                                continue
                        order_conf = float(getattr(order, "confidence", 0.0) or 0.0)
                        if order_conf < float(scale_in_min_confidence):
                            runtime_stats["orders_skipped_duplicate_open"] += 1
                            dup_hist = runtime_stats.get("orders_skipped_duplicate_open_reasons", {})
                            dup_hist["OPEN_POSITION_SCALEIN_LOW_CONFIDENCE"] = int(
                                dup_hist.get("OPEN_POSITION_SCALEIN_LOW_CONFIDENCE", 0)
                            ) + 1
                            runtime_stats["orders_skipped_duplicate_open_reasons"] = dup_hist
                            dup_sym = runtime_stats.get("orders_skipped_duplicate_open_by_symbol", {})
                            dup_sym[str(symbol)] = int(dup_sym.get(str(symbol), 0) or 0) + 1
                            runtime_stats["orders_skipped_duplicate_open_by_symbol"] = dup_sym
                            continue
                        latest_entry_bar_index: Optional[int] = None
                        for _p in same_family_positions:
                            try:
                                eb = int(_p.get("entry_bar_index"))
                            except (TypeError, ValueError):
                                continue
                            latest_entry_bar_index = eb if latest_entry_bar_index is None else max(latest_entry_bar_index, eb)
                        source_idx = None
                        try:
                            source_idx = int(getattr(order, "source_bar_index", None))
                        except (TypeError, ValueError):
                            source_idx = None
                        if (
                            latest_entry_bar_index is not None
                            and source_idx is not None
                            and int(scale_in_min_bars_since_last_entry) > 0
                            and (int(source_idx) - int(latest_entry_bar_index)) < int(scale_in_min_bars_since_last_entry)
                        ):
                            runtime_stats["orders_skipped_duplicate_open"] += 1
                            dup_hist = runtime_stats.get("orders_skipped_duplicate_open_reasons", {})
                            dup_hist["OPEN_POSITION_SCALEIN_COOLDOWN"] = int(
                                dup_hist.get("OPEN_POSITION_SCALEIN_COOLDOWN", 0)
                            ) + 1
                            runtime_stats["orders_skipped_duplicate_open_reasons"] = dup_hist
                            dup_sym = runtime_stats.get("orders_skipped_duplicate_open_by_symbol", {})
                            dup_sym[str(symbol)] = int(dup_sym.get(str(symbol), 0) or 0) + 1
                            runtime_stats["orders_skipped_duplicate_open_by_symbol"] = dup_sym
                            continue
                    pending_for_risk = [o for o in pending_orders if o is not order]
                    pr_ok, pr_reason, pr_ctx = evaluate_portfolio_risk(
                        candidate_symbol=symbol,
                        candidate_direction=side,
                        candidate_risk_percent=float(getattr(order, "risk_percent", risk_percent) or risk_percent),
                        open_positions=list(broker.open_positions.values()),
                        pending_orders=pending_for_risk,
                        risk_cfg=risk_cfg_symbol,
                    )
                    if not pr_ok:
                        runtime_stats["orders_skipped_portfolio_risk"] = int(
                            runtime_stats.get("orders_skipped_portfolio_risk", 0)
                        ) + 1
                        bump_portfolio_risk_reject_stats(runtime_stats, pr_reason, symbol)
                        broker.management_events.append(
                            {
                                "time": _to_iso(bar_time),
                                "symbol": symbol,
                                "event": "PORTFOLIO_RISK_BLOCK",
                                "event_type": "PORTFOLIO_RISK_BLOCK",
                                "reason": str(pr_reason),
                                "direction": side,
                                "signal_time": _to_iso(order.signal_time),
                                "execute_time": _to_iso(order.execute_time),
                                "detail": json.dumps(pr_ctx, ensure_ascii=False),
                            }
                        )
                        continue

                    sl = float(order.signal_sl)
                    rr = float(order.rr_ratio) if order.rr_ratio and order.rr_ratio > 0 else 2.0
                    sym_meta = broker.get_symbol_info(symbol) or {}
                    tick_size = sym_meta.get("tick_size") or sym_meta.get("point")
                    point = sym_meta.get("point")
                    try:
                        min_stop_points_cfg = int(risk_cfg_symbol.get("min_stop_points", 10))
                    except Exception:
                        min_stop_points_cfg = 10
                    try:
                        cfg_min_stop_price = (float(point) * float(min_stop_points_cfg)) if point is not None else None
                    except Exception:
                        cfg_min_stop_price = None
                    broker_stop_price = sym_meta.get("stops_level_price")
                    freeze_level_price = sym_meta.get("freeze_level_price")
                    spread_meta = broker.get_backtest_spread_inputs(symbol)
                    spread_price = spread_meta.get("spread_price")
                    spread_points = spread_meta.get("spread_points")
                    max_spread_points_cfg = resolve_max_spread_points(
                        symbol,
                        risk_cfg_symbol,
                        point=point,
                        tick_size=tick_size,
                    )
                    min_stop_distance = None
                    if cfg_min_stop_price is not None and broker_stop_price is not None:
                        min_stop_distance = max(float(cfg_min_stop_price), float(broker_stop_price))
                    elif cfg_min_stop_price is not None:
                        min_stop_distance = float(cfg_min_stop_price)
                    elif broker_stop_price is not None:
                        min_stop_distance = float(broker_stop_price)
                    if abs(float(open_price) - float(order.signal_entry)) > max(1e-8, abs(float(order.signal_entry)) * 1e-7):
                        runtime_stats["post_fill_reanchor_count"] = int(runtime_stats.get("post_fill_reanchor_count", 0)) + 1
                    re_sl, re_tp = reanchor_levels_to_fill(
                        side,
                        signal_entry=float(order.signal_entry),
                        signal_sl=float(order.signal_sl),
                        signal_tp=float(order.signal_tp),
                        fill_price=float(open_price),
                    )
                    if re_sl is not None and re_tp is not None:
                        tol = max(1e-8, abs(float(order.signal_entry)) * 1e-7)
                        if abs(float(re_sl) - float(order.signal_sl)) > tol or abs(float(re_tp) - float(order.signal_tp)) > tol:
                            post_fill_reanchor_applied = True
                            reason_codes.append("POST_FILL_REANCHORED")
                            broker.management_events.append(
                                {
                                    "time": _to_iso(bar_time),
                                    "symbol": symbol,
                                    "event": "POST_FILL_LEVELS_MODIFIED",
                                    "event_type": "POST_FILL_LEVELS_MODIFIED",
                                    "reason_code": "POST_FILL_REANCHORED",
                                    "direction": side,
                                    "signal_entry": float(order.signal_entry),
                                    "fill_price_open": float(open_price),
                                    "sl": float(re_sl),
                                    "tp": float(re_tp),
                                }
                            )
                        sl = float(re_sl)
                        tp = float(re_tp)
                    elif side == "BUY":
                        risk_dist = abs(open_price - sl)
                        tp = open_price + (risk_dist * rr)
                    else:
                        risk_dist = abs(sl - open_price)
                        tp = open_price - (risk_dist * rr)

                    is_levels_ok, levels_reason, norm_sl, norm_tp = validate_levels(
                        symbol=symbol,
                        direction=side,
                        entry_price=open_price,
                        sl=sl,
                        tp=tp,
                        spread=spread_price,
                        spread_points=spread_points,
                        tick_size=tick_size,
                        min_stop_distance=min_stop_distance,
                        freeze_level=freeze_level_price,
                        max_spread=max_spread_cfg_symbol if (max_spread_cfg_symbol > 0 and (max_spread_points_cfg is None or max_spread_points_cfg <= 0)) else None,
                        max_spread_points=max_spread_points_cfg,
                        min_sl_spread_ratio=min_sl_spread_ratio_cfg_symbol if min_sl_spread_ratio_cfg_symbol > 0 else None,
                    )
                    if not is_levels_ok:
                        if (
                            auto_adjust_sl_for_spread_cfg_symbol
                            and str(levels_reason) == "SL_TOO_CLOSE_FOR_SPREAD"
                            and min_sl_spread_ratio_cfg_symbol > 0
                        ):
                            adj_sl, adj_tp, _ = widen_levels_for_spread_floor(
                                direction=side,
                                entry_price=float(open_price),
                                sl=float(sl),
                                tp=float(tp),
                                spread=spread_price,
                                min_sl_spread_ratio=min_sl_spread_ratio_cfg_symbol,
                                tick_size=tick_size,
                            )
                            if adj_sl is not None and adj_tp is not None:
                                adj_ok, adj_reason, adj_norm_sl, adj_norm_tp = validate_levels(
                                    symbol=symbol,
                                    direction=side,
                                    entry_price=open_price,
                                    sl=float(adj_sl),
                                    tp=float(adj_tp),
                                    spread=spread_price,
                                    spread_points=spread_points,
                                    tick_size=tick_size,
                                    min_stop_distance=min_stop_distance,
                                    freeze_level=freeze_level_price,
                                    max_spread=max_spread_cfg_symbol if (max_spread_cfg_symbol > 0 and (max_spread_points_cfg is None or max_spread_points_cfg <= 0)) else None,
                                    max_spread_points=max_spread_points_cfg,
                                    min_sl_spread_ratio=min_sl_spread_ratio_cfg_symbol if min_sl_spread_ratio_cfg_symbol > 0 else None,
                                )
                                if adj_ok:
                                    is_levels_ok = True
                                    levels_reason = SPREAD_FLOOR_ADJUSTED
                                    norm_sl = adj_norm_sl if adj_norm_sl is not None else float(adj_sl)
                                    norm_tp = adj_norm_tp if adj_norm_tp is not None else float(adj_tp)
                                    runtime_stats["orders_auto_adjusted_spread_floor"] = int(
                                        runtime_stats.get("orders_auto_adjusted_spread_floor", 0) or 0
                                    ) + 1
                                    reason_codes.append(SPREAD_FLOOR_ADJUSTED)
                                    broker.management_events.append(
                                        {
                                            "time": _to_iso(bar_time),
                                            "symbol": symbol,
                                            "event": "LEVELS_SPREAD_FLOOR_ADJUSTED",
                                            "event_type": "LEVELS_SPREAD_FLOOR_ADJUSTED",
                                            "reason_code": SPREAD_FLOOR_ADJUSTED,
                                            "direction": side,
                                            "signal_entry": float(order.signal_entry),
                                            "fill_price_open": float(open_price),
                                            "sl": float(norm_sl),
                                            "tp": float(norm_tp),
                                        }
                                    )
                                else:
                                    levels_reason = str(adj_reason)
                        if not is_levels_ok:
                            runtime_stats["orders_skipped_invalid_levels"] += 1
                            hist = runtime_stats.get("invalid_levels_reasons", {})
                            hist[str(levels_reason)] = int(hist.get(str(levels_reason), 0)) + 1
                            runtime_stats["invalid_levels_reasons"] = hist
                            if signal_log_enabled:
                                emit_signal_event(
                                    logging.getLogger(__name__),
                                    level=signal_log_level,
                                    event="SIGNAL_REJECTED",
                                    symbol=symbol,
                                    direction=side,
                                    message=(
                                        f"event=SIGNAL_REJECTED | symbol={symbol} | direction={side} | "
                                        f"tf={primary_timeframe} | reason=INVALID_LEVELS_{levels_reason}"
                                    ),
                                    extra={"signal_reason": f"INVALID_LEVELS_{levels_reason}", "signal_tf": str(primary_timeframe)},
                                )
                            if str(levels_reason) == "SPREAD_TOO_HIGH":
                                runtime_stats["spread_rejects_count"] = int(runtime_stats.get("spread_rejects_count", 0)) + 1
                                sp_hist = runtime_stats.get("spread_rejects_by_symbol", {})
                                sp_hist[str(symbol)] = int(sp_hist.get(str(symbol), 0)) + 1
                                runtime_stats["spread_rejects_by_symbol"] = sp_hist
                            continue
                    sl = float(norm_sl) if norm_sl is not None else sl
                    tp = float(norm_tp) if norm_tp is not None else tp
                    side_ok, side_reason = validate_levels_relative_to_fill(side, open_price, sl, tp)
                    if not side_ok:
                        runtime_stats["post_fill_invalid_levels_count"] = int(runtime_stats.get("post_fill_invalid_levels_count", 0)) + 1
                        broker.management_events.append(
                            {
                                "time": _to_iso(bar_time),
                                "symbol": symbol,
                                "event": "POST_FILL_LEVELS_INVALID",
                                "event_type": "POST_FILL_LEVELS_INVALID",
                                "reason_code": str(side_reason),
                                "direction": side,
                                "signal_entry": float(order.signal_entry),
                                "fill_price_open": float(open_price),
                                "sl": float(sl),
                                "tp": float(tp),
                            }
                        )

                        runtime_stats["post_fill_modify_attempts"] = int(runtime_stats.get("post_fill_modify_attempts", 0)) + 1
                        corr_sl, corr_tp = reanchor_levels_to_fill(
                            side,
                            signal_entry=float(order.signal_entry),
                            signal_sl=float(order.signal_sl),
                            signal_tp=float(order.signal_tp),
                            fill_price=float(open_price),
                        )
                        corrected = False
                        if corr_sl is not None and corr_tp is not None:
                            corr_ok, corr_reason, corr_norm_sl, corr_norm_tp = validate_levels(
                                symbol=symbol,
                                direction=side,
                                entry_price=open_price,
                                sl=float(corr_sl),
                                tp=float(corr_tp),
                                spread=spread_price,
                                spread_points=spread_points,
                                tick_size=tick_size,
                                min_stop_distance=min_stop_distance,
                                freeze_level=freeze_level_price,
                                max_spread=max_spread_cfg_symbol if (max_spread_cfg_symbol > 0 and (max_spread_points_cfg is None or max_spread_points_cfg <= 0)) else None,
                                max_spread_points=max_spread_points_cfg,
                                min_sl_spread_ratio=min_sl_spread_ratio_cfg_symbol if min_sl_spread_ratio_cfg_symbol > 0 else None,
                            )
                            if corr_ok:
                                sl = float(corr_norm_sl) if corr_norm_sl is not None else float(corr_sl)
                                tp = float(corr_norm_tp) if corr_norm_tp is not None else float(corr_tp)
                                corrected = True
                                reason_codes.append("POST_FILL_INVALID_CORRECTED")
                                broker.management_events.append(
                                    {
                                        "time": _to_iso(bar_time),
                                        "symbol": symbol,
                                        "event": "POST_FILL_LEVELS_MODIFIED",
                                        "event_type": "POST_FILL_LEVELS_MODIFIED",
                                        "reason_code": "POST_FILL_REANCHORED",
                                        "direction": side,
                                        "signal_entry": float(order.signal_entry),
                                        "fill_price_open": float(open_price),
                                        "sl": float(sl),
                                        "tp": float(tp),
                                    }
                                )
                            else:
                                side_reason = str(corr_reason)
                        if not corrected:
                            runtime_stats["post_fill_modify_failures"] = int(runtime_stats.get("post_fill_modify_failures", 0)) + 1
                            runtime_stats["post_fill_force_close_count"] = int(runtime_stats.get("post_fill_force_close_count", 0)) + 1
                            runtime_stats["orders_skipped_invalid_levels"] += 1
                            hist = runtime_stats.get("invalid_levels_reasons", {})
                            reject_reason = str(side_reason or MODIFY_REJECTED_AFTER_FILL)
                            hist[reject_reason] = int(hist.get(reject_reason, 0)) + 1
                            runtime_stats["invalid_levels_reasons"] = hist
                            broker.management_events.append(
                                {
                                    "time": _to_iso(bar_time),
                                    "symbol": symbol,
                                    "event": "POST_FILL_FORCE_CLOSE",
                                    "event_type": "POST_FILL_FORCE_CLOSE",
                                    "reason_code": reject_reason,
                                    "direction": side,
                                    "signal_entry": float(order.signal_entry),
                                    "fill_price_open": float(open_price),
                                    "sl": float(sl),
                                    "tp": float(tp),
                                }
                            )
                            continue
                    if rr_quality_guard_enabled_symbol and min_rr_quality_floor_symbol > 0:
                        rr_ok_exec, rr_reason_exec, rr_now_exec = validate_rr_floor(
                            direction=side,
                            entry_price=float(open_price),
                            sl=float(sl),
                            tp=float(tp),
                            min_rr_floor=float(min_rr_quality_floor_symbol),
                        )
                        if not rr_ok_exec:
                            runtime_stats["orders_skipped_rr_quality"] = int(
                                runtime_stats.get("orders_skipped_rr_quality", 0)
                            ) + 1
                            rr_hist = runtime_stats.get("rr_quality_reasons", {})
                            rr_key = f"EXEC_{str(rr_reason_exec)}"
                            rr_hist[rr_key] = int(rr_hist.get(rr_key, 0)) + 1
                            runtime_stats["rr_quality_reasons"] = rr_hist
                            broker.management_events.append(
                                {
                                    "time": _to_iso(bar_time),
                                    "symbol": symbol,
                                    "event": "RR_QUALITY_BLOCK",
                                    "event_type": "RR_QUALITY_BLOCK",
                                    "reason_code": str(rr_reason_exec),
                                    "direction": side,
                                    "rr_ratio": float(rr_now_exec or 0.0),
                                    "rr_floor": float(min_rr_quality_floor_symbol),
                                }
                            )
                            if signal_log_enabled:
                                emit_signal_event(
                                    logging.getLogger(__name__),
                                    level=signal_log_level,
                                    event="SIGNAL_REJECTED",
                                    symbol=symbol,
                                    direction=side,
                                    message=(
                                        f"event=SIGNAL_REJECTED | symbol={symbol} | direction={side} | "
                                        f"tf={primary_timeframe} | reason=RR_QUALITY_{rr_reason_exec}"
                                    ),
                                    extra={
                                        "signal_reason": f"RR_QUALITY_{rr_reason_exec}",
                                        "signal_tf": str(primary_timeframe),
                                        "rr_ratio": float(rr_now_exec or 0.0),
                                        "rr_floor": float(min_rr_quality_floor_symbol),
                                    },
                                )
                            continue
                    risk_dist = abs(open_price - sl) if side == "BUY" else abs(sl - open_price)

                    try:
                        tv = sym_meta.get("tick_value")
                        ts = float(tick_size) if tick_size is not None else None
                        sl_distance = (float(risk_dist) / ts) if ts is not None and ts > 0 else float(risk_dist)
                    except Exception:
                        sl_distance = float(risk_dist)
                    min_vol = sym_meta.get("volume_min")
                    max_vol_broker = sym_meta.get("volume_max")
                    max_vol_effective = max_lot_cap_cfg_symbol
                    try:
                        if max_vol_broker is not None and float(max_vol_broker) > 0:
                            max_vol_effective = min(float(max_vol_broker), float(max_lot_cap_cfg_symbol))
                    except Exception:
                        max_vol_effective = max_lot_cap_cfg_symbol
                    order_risk_percent = float(getattr(order, "risk_percent", risk_percent) or risk_percent)
                    is_vol_ok, vol_reason, vol = compute_volume(
                        symbol=symbol,
                        risk_pct=order_risk_percent,
                        sl_distance=sl_distance,
                        tick_value=sym_meta.get("tick_value"),
                        min_volume=min_vol,
                        max_volume=max_vol_effective,
                        volume_step=sym_meta.get("volume_step"),
                        free_margin=broker.get_account_balance(),
                        account_balance=broker.get_account_balance(),
                        min_volume_policy=min_volume_policy_cfg_symbol,
                        max_risk_multiplier_when_rounding=max_risk_mult_rounding_cfg_symbol,
                    )
                    if str(vol_reason) in (
                        ROUNDED_TO_MIN_VOLUME,
                        MIN_VOLUME_EXCEEDS_RISK_CAP,
                        VOLUME_BELOW_MIN,
                    ):
                        roundup_hist = runtime_stats.get("sizing_roundup_reasons", {})
                        roundup_hist[str(vol_reason)] = int(roundup_hist.get(str(vol_reason), 0)) + 1
                        runtime_stats["sizing_roundup_reasons"] = roundup_hist
                    if is_vol_ok and str(vol_reason) == ROUNDED_TO_MIN_VOLUME:
                        runtime_stats["sizing_roundups_count"] += 1
                    if is_vol_ok and str(vol_reason) == ROUNDED_TO_MIN_VOLUME:
                        reason_codes.append(ROUNDED_TO_MIN_VOLUME)
                    if (not is_vol_ok) or vol is None or float(vol) <= 0:
                        runtime_stats["orders_skipped_risk_calc"] += 1
                        hist = runtime_stats.get("risk_calc_reasons", {})
                        hist[str(vol_reason)] = int(hist.get(str(vol_reason), 0)) + 1
                        runtime_stats["risk_calc_reasons"] = hist
                        if signal_log_enabled:
                            emit_signal_event(
                                logging.getLogger(__name__),
                                level=signal_log_level,
                                event="SIGNAL_REJECTED",
                                symbol=symbol,
                                direction=side,
                                message=(
                                    f"event=SIGNAL_REJECTED | symbol={symbol} | direction={side} | "
                                    f"tf={primary_timeframe} | reason=RISK_CALC_{vol_reason}"
                                ),
                                extra={"signal_reason": f"RISK_CALC_{vol_reason}", "signal_tf": str(primary_timeframe)},
                            )
                        continue
                    expected_risk_amount = float(broker.get_account_balance()) * (float(order_risk_percent) / 100.0)
                    res = broker.open_trade(
                        symbol=symbol,
                        side=side,
                        entry_price=open_price,
                        volume=float(vol),
                        sl=sl,
                        tp=float(tp),
                        signal_time=order.signal_time,
                        entry_time=bar_time,
                        risk_percent=order_risk_percent,
                        confidence=order.confidence,
                        source_bar_index=order.source_bar_index,
                        entry_bar_index=idx,
                        signal_key=order.signal_key,
                        setup_family_key=str(getattr(order, "setup_family_key", "") or ""),
                        setup_type=order.setup_type,
                        setup_level_bucket=order.setup_level_bucket,
                    )
                    if res.get("success"):
                        runtime_stats["orders_executed"] += 1
                        exec_hist = runtime_stats.get("orders_executed_by_side", {})
                        exec_hist[str(side)] = int(exec_hist.get(str(side), 0)) + 1
                        runtime_stats["orders_executed_by_side"] = exec_hist
                        exec_by_symbol = runtime_stats.get("orders_executed_by_symbol", {})
                        exec_by_symbol[str(symbol)] = int(exec_by_symbol.get(str(symbol), 0) or 0) + 1
                        runtime_stats["orders_executed_by_symbol"] = exec_by_symbol
                        sl_distance_price = abs(float(open_price) - float(sl))
                        tp_distance_price = abs(float(tp) - float(open_price))
                        pip_size = _resolve_pip_size(symbol, sym_meta)
                        sl_distance_pips = (sl_distance_price / pip_size) if pip_size is not None and pip_size > 0 else None
                        tp_distance_pips = (tp_distance_price / pip_size) if pip_size is not None and pip_size > 0 else None
                        spread_price_entry = spread_price
                        if spread_price_entry is None:
                            try:
                                if spread_points is not None and point is not None:
                                    spread_price_entry = float(spread_points) * float(point)
                            except Exception:
                                spread_price_entry = None
                        risk_amount_actual = _compute_actual_risk_amount(
                            entry_price=float(open_price),
                            sl_price=float(sl),
                            volume=float(vol),
                            tick_size=tick_size,
                            tick_value=sym_meta.get("tick_value"),
                        )
                        if not reason_codes:
                            reason_codes = [str(vol_reason)] if str(vol_reason).strip() else []
                        trade_execution_audit_rows.append(
                            {
                                "timestamp": _to_iso(bar_time),
                                "symbol": symbol,
                                "direction": side,
                                "signal_entry": float(order.signal_entry),
                                "fill_price_open": float(open_price),
                                "sl": float(sl),
                                "tp": float(tp),
                                "sl_distance_price": float(sl_distance_price),
                                "tp_distance_price": float(tp_distance_price),
                                "sl_distance_pips": float(sl_distance_pips) if sl_distance_pips is not None else None,
                                "tp_distance_pips": float(tp_distance_pips) if tp_distance_pips is not None else None,
                                "spread_at_entry": float(spread_price_entry) if spread_price_entry is not None else None,
                                "digits": sym_meta.get("digits"),
                                "point_value": float(point) if point is not None else None,
                                "lot_size": float(vol),
                                "risk_amount_expected": float(expected_risk_amount),
                                "risk_amount_actual": float(risk_amount_actual),
                                "rr_ratio": float(order.rr_ratio),
                                "post_fill_reanchor_applied": bool(post_fill_reanchor_applied),
                                "retcode": str(res.get("retcode") or "BACKTEST_OPEN_SUCCESS"),
                                "reason_codes": "|".join(sorted(set(str(x) for x in reason_codes if str(x).strip()))),
                            }
                        )
                pending_orders = [o for o in pending_orders if not (o.symbol == symbol and o.execute_time == bar_time)]

            for symbol, idx in bars:
                bundle = symbol_frames[symbol]
                df = bundle["df_entry"]
                bar = df.iloc[idx]
                sym_runtime_cfg = _runtime_cfg_for_symbol(symbol)
                cfg_symbol = sym_runtime_cfg["cfg_symbol"]
                strategy_cfg_symbol = sym_runtime_cfg["strategy_cfg_symbol"]
                risk_cfg_symbol = sym_runtime_cfg["risk_cfg_symbol"]
                dedup_enabled_symbol = bool(sym_runtime_cfg["dedup_enabled_symbol"])
                dedup_cooldown_bars_symbol = int(sym_runtime_cfg["dedup_cooldown_bars_symbol"])
                max_same_symbol_side_positions = int(sym_runtime_cfg["max_same_symbol_side_positions"])
                max_pending_same_symbol_side_orders = int(sym_runtime_cfg["max_pending_same_symbol_side_orders"])
                scale_in_min_confidence = float(sym_runtime_cfg["scale_in_min_confidence"])
                scale_in_min_bars_since_last_entry = int(sym_runtime_cfg["scale_in_min_bars_since_last_entry"])
                scale_in_require_existing_profit = bool(sym_runtime_cfg["scale_in_require_existing_profit"])
                scale_in_min_unrealized_r = float(sym_runtime_cfg["scale_in_min_unrealized_r"])
                dedup_bucket_atr_mult_symbol = float(sym_runtime_cfg["dedup_bucket_atr_mult_symbol"])
                rr_quality_guard_enabled_symbol = bool(sym_runtime_cfg["rr_quality_guard_enabled_symbol"])
                min_rr_quality_floor_symbol = float(sym_runtime_cfg["min_rr_quality_floor_symbol"])
                risk_percent_symbol = float(sym_runtime_cfg["risk_percent_symbol"])
                trail_atr_multiplier_symbol = float(sym_runtime_cfg["trail_atr_multiplier_symbol"])
                atr_window_symbol = int(sym_runtime_cfg["atr_window_symbol"])
                partial_tp_pct_symbol = float(sym_runtime_cfg["partial_tp_pct_symbol"])
                partial_rr_symbol = float(sym_runtime_cfg["partial_rr_symbol"])
                be_enabled_symbol = bool(sym_runtime_cfg["be_enabled_symbol"])
                be_trigger_rr_symbol = float(sym_runtime_cfg["be_trigger_rr_symbol"])
                be_offset_ticks_symbol = int(sym_runtime_cfg["be_offset_ticks_symbol"])
                trailing_enabled_symbol = bool(sym_runtime_cfg["trailing_enabled_symbol"])
                trailing_start_rr_symbol = float(sym_runtime_cfg["trailing_start_rr_symbol"])
                trailing_step_rr_symbol = float(sym_runtime_cfg["trailing_step_rr_symbol"])
                time_mgmt_cfg_symbol = dict(sym_runtime_cfg["time_mgmt_cfg_symbol"])
                verbose_management_logs_symbol = bool(sym_runtime_cfg["verbose_management_logs_symbol"])
                runtime_stats["bars_processed"] += 1
                processed_symbol_bars += 1
                if processed_symbol_bars % 120 == 0 or processed_symbol_bars == total_symbol_bars:
                    sim_pct = 20.0 + (70.0 * (float(processed_symbol_bars) / float(total_symbol_bars)))
                    report_progress(
                        sim_pct,
                        "simulate",
                        "Running simulation",
                        extra={
                            "processed_symbol_bars": int(processed_symbol_bars),
                            "total_symbol_bars": int(total_symbol_bars),
                            "bars_processed": int(runtime_stats.get("bars_processed", 0)),
                        },
                    )
                bar_close = float(bar["close"])
                last_close_by_symbol[symbol] = bar_close
                last_bar_index_by_symbol[symbol] = int(idx)

                broker.process_bar(symbol=symbol, bar=bar, bar_time=bar_time, bar_index=idx)
                hist = None
                broker.set_bar_context(
                    symbol=symbol,
                    bar_time=bar_time,
                    close_price=bar_close,
                    bar_index=idx,
                    bar_high=float(bar.get("high")) if "high" in bar else None,
                    bar_low=float(bar.get("low")) if "low" in bar else None,
                )
                sym_positions_before = {
                    p["ticket"]: {"sl": p.get("sl"), "tp": p.get("tp")}
                    for p in broker.get_open_positions(symbol=symbol)
                }
                if sym_positions_before:
                    hist = df.iloc[: idx + 1]
                    guardian_positions: List[Dict[str, Any]] = []
                    for p in broker.get_open_positions(symbol=symbol):
                        guardian_positions.append(_build_guardian_position_from_open_position(p))
                    sym_meta_for_guardian = broker.get_symbol_info(symbol) or {}
                    tick_size_for_guardian = sym_meta_for_guardian.get("tick_size") or sym_meta_for_guardian.get("point")
                    management_tf_for_symbol = str(bundle.get("entry_tf") or primary_timeframe).upper()
                    updated = manage_open_positions(
                        guardian_positions,
                        hist,
                        trail_atr_multiplier=trail_atr_multiplier_symbol,
                        atr_window=atr_window_symbol,
                        engine=broker,
                        partial_tp_pct=partial_tp_pct_symbol,
                        partial_rr=partial_rr_symbol,
                        be_enabled=be_enabled_symbol,
                        be_trigger_rr=be_trigger_rr_symbol,
                        be_offset_ticks=be_offset_ticks_symbol,
                        trailing_enabled=trailing_enabled_symbol,
                        trailing_start_rr=trailing_start_rr_symbol,
                        trailing_step_rr=trailing_step_rr_symbol,
                        tick_size=tick_size_for_guardian,
                        time_mgmt_cfg=time_mgmt_cfg_symbol,
                        management_timeframe=management_tf_for_symbol,
                        entry_timeframe=management_tf_for_symbol,
                        verbose_management_logs=verbose_management_logs_symbol,
                    )
                    for up in updated:
                        ticket = str(up.get("position_ticket"))
                        if ticket not in broker.open_positions:
                            continue
                        old = sym_positions_before.get(ticket, {})
                        new_sl = up.get("sl")
                        new_tp = up.get("tp")
                        if old.get("sl") != new_sl or old.get("tp") != new_tp:
                            broker.modify_position(
                                int(ticket),
                                sl=new_sl,
                                tp=new_tp,
                                reason=up.get("_tm_last_sl_update_reason"),
                            )
                        broker.open_positions[ticket]["partial_taken"] = bool(
                            up.get("partial_taken", broker.open_positions[ticket].get("partial_taken", False))
                        )
                        broker.open_positions[ticket]["_tm_initial_risk"] = up.get(
                            "_tm_initial_risk", broker.open_positions[ticket].get("_tm_initial_risk")
                        )
                        broker.open_positions[ticket]["_tm_last_sl_update_bar"] = up.get(
                            "_tm_last_sl_update_bar", broker.open_positions[ticket].get("_tm_last_sl_update_bar")
                        )
                        broker.open_positions[ticket]["_tm_last_trailing_step"] = up.get(
                            "_tm_last_trailing_step", broker.open_positions[ticket].get("_tm_last_trailing_step")
                        )
                        broker.open_positions[ticket]["_tm_last_sl_update_reason"] = up.get(
                            "_tm_last_sl_update_reason", broker.open_positions[ticket].get("_tm_last_sl_update_reason")
                        )

                if idx < 50:
                    continue
                entry_ts_key = str(bar.get("time", bar_time))
                last_entry_ts_map = runtime_stats.setdefault("last_signal_entry_ts_by_symbol", {})
                if last_entry_ts_map.get(symbol) == entry_ts_key:
                    continue
                last_entry_ts_map[symbol] = entry_ts_key

                if bool(strategy_cfg_symbol.get("news_filter_enabled", False)) and not bool(
                    strategy_cfg_symbol.get("backtest_disable_news_filter", True)
                ):
                    from core.news_filter import evaluate_news_filter

                    news_status = evaluate_news_filter(
                        symbol,
                        window_minutes=int(strategy_cfg_symbol.get("news_filter_window_minutes", 30)),
                        enabled=True,
                        fail_mode=str(strategy_cfg_symbol.get("news_filter_fail_mode", "ALLOW")),
                        at_time=bar_time if isinstance(bar_time, datetime) else None,
                    )
                    if bool(news_status.get("blocked")):
                        runtime_stats["news_filter_blocks_count"] = int(
                            runtime_stats.get("news_filter_blocks_count", 0) or 0
                        ) + 1
                        continue

                symbol_frames_for_bar = {
                    tf_name: shared_tf_data.get(tf_name, {}).get(symbol)
                    for tf_name in ("D1", "H4", "H1", "M15")
                }
                sliced_frames = slice_frames_to_time(
                    symbol_frames_for_bar,
                    bar_time,
                    requirements=unified_tf_requirements,
                )
                signals, _ = generate_runtime_signals(
                    symbol=symbol,
                    frames_by_tf=sliced_frames,
                    cfg=cfg_symbol if isinstance(cfg_symbol, dict) else {},
                    symbol_info=sym_info.get(symbol) if isinstance(sym_info.get(symbol), dict) else None,
                    logger=logging.getLogger(__name__),
                    bar_time=bar_time,
                )
                try:
                    bp_diag = snapshot_blueprint_diagnostics() or {}
                    if bool(candle_audit_enabled):
                        candle_audit_row = build_candle_audit_row(
                            bp_diag,
                            bar_time=_to_iso(bar_time),
                            symbol=str(symbol),
                        )
                        if candle_audit_row:
                            blueprint_candle_audit_rows.append(candle_audit_row)
                    if bool(runtime_profile_enabled):
                        _accumulate_blueprint_stage_profile(runtime_stats, bp_diag)
                    if "itee_cache_hit" in bp_diag:
                        if bool(bp_diag.get("itee_cache_hit", False)):
                            runtime_stats["itee_cache_hits"] = int(runtime_stats.get("itee_cache_hits", 0) or 0) + 1
                        else:
                            runtime_stats["itee_cache_misses"] = int(runtime_stats.get("itee_cache_misses", 0) or 0) + 1
                    if bool(stage_trace_enabled):
                        strategy_stage_trace_rows.extend(
                            build_stage_trace_rows(
                                bp_diag,
                                bar_time=_to_iso(bar_time),
                                symbol=str(symbol),
                            )
                        )
                    det = int(bp_diag.get("detected_count", 0) or 0)
                    acc = int(bp_diag.get("accepted_count", 0) or 0)
                    runtime_stats["blueprint_detected_count"] = int(runtime_stats.get("blueprint_detected_count", 0)) + det
                    runtime_stats["blueprint_accepted_count"] = int(runtime_stats.get("blueprint_accepted_count", 0)) + acc
                    if det > acc:
                        runtime_stats["blueprint_reject_count"] = int(runtime_stats.get("blueprint_reject_count", 0)) + (det - acc)
                    by_symbol = runtime_stats.get("blueprint_funnel_by_symbol", {}) or {}
                    sym_node = by_symbol.get(str(symbol), {}) if isinstance(by_symbol, dict) else {}
                    sym_node["detected"] = int(sym_node.get("detected", 0) or 0) + det
                    sym_node["accepted"] = int(sym_node.get("accepted", 0) or 0) + acc
                    sym_node["rejected"] = int(sym_node.get("rejected", 0) or 0) + max(0, det - acc)
                    reason = str(bp_diag.get("reason") or "").strip().upper()
                    if reason:
                        rs_hist = runtime_stats.get("blueprint_reason_histogram", {})
                        rs_hist[reason] = int(rs_hist.get(reason, 0)) + 1
                        runtime_stats["blueprint_reason_histogram"] = rs_hist
                        rs_sym_hist = sym_node.get("reason_histogram", {}) if isinstance(sym_node, dict) else {}
                        rs_sym_hist[reason] = int(rs_sym_hist.get(reason, 0) or 0) + 1
                        sym_node["reason_histogram"] = rs_sym_hist
                    state = str(bp_diag.get("state") or "").strip().upper()
                    if state:
                        st_hist = runtime_stats.get("blueprint_state_histogram", {})
                        st_hist[state] = int(st_hist.get(state, 0)) + 1
                        runtime_stats["blueprint_state_histogram"] = st_hist
                        st_sym_hist = sym_node.get("state_histogram", {}) if isinstance(sym_node, dict) else {}
                        st_sym_hist[state] = int(st_sym_hist.get(state, 0) or 0) + 1
                        sym_node["state_histogram"] = st_sym_hist
                    if isinstance(by_symbol, dict):
                        by_symbol[str(symbol)] = sym_node
                        runtime_stats["blueprint_funnel_by_symbol"] = by_symbol
                except Exception:
                    record_exception(
                        "backtest.run_backtest.blueprint_diag_aggregation",
                        operation="aggregate_blueprint_runtime_stats",
                        logger=logging.getLogger(__name__),
                        symbol=str(symbol),
                        timeframe=str(primary_timeframe),
                        recoverable=True,
                    )
                # Legacy signal-generator diagnostics removed; blueprint-only path uses separate counters.
                entry_tf_for_symbol = str(bundle.get("entry_tf") or primary_timeframe).upper()
                atr_for_dedup = _bundle_runtime_atr(bundle, idx, period=atr_window_symbol)
                dedup_state = signal_dedup_state_by_symbol.setdefault(symbol, {})
                signals, dedup_blocked = apply_signal_dedup(
                    signals,
                    symbol=symbol,
                    entry_tf=entry_tf_for_symbol,
                    current_bar_index=idx,
                    atr_value=atr_for_dedup,
                    state=dedup_state,
                    enabled=bool(dedup_enabled_symbol),
                    cooldown_bars=dedup_cooldown_bars_symbol,
                    bucket_atr_mult=dedup_bucket_atr_mult_symbol,
                )
                if dedup_blocked:
                    runtime_stats["duplicate_signal_blocks_dedup"] += int(len(dedup_blocked))
                    for ev in dedup_blocked:
                        broker.management_events.append(
                            {
                                "time": _to_iso(bar_time),
                                "symbol": symbol,
                                "event": "SIGNAL_DEDUP_BLOCK",
                                "event_type": "SIGNAL_DEDUP_BLOCK",
                                "reason": str(ev.get("reason")),
                                "key": str(ev.get("key_str")),
                                "cooldown_remaining": int(ev.get("cooldown_remaining", 0) or 0),
                                "direction": str(getattr(ev.get("signal"), "direction", "")).upper(),
                            }
                        )
                if not signals:
                    continue
                runtime_stats["signals_generated"] += len(signals)
                sig_gen_by_symbol = runtime_stats.get("signals_generated_by_symbol", {})
                sig_gen_by_symbol[str(symbol)] = int(sig_gen_by_symbol.get(str(symbol), 0) or 0) + int(len(signals))
                runtime_stats["signals_generated_by_symbol"] = sig_gen_by_symbol
                sig_gen_hist = runtime_stats.get("signals_generated_by_side", {})
                for _sig in signals:
                    _side = "BUY" if str(getattr(_sig, "direction", "")).lower().startswith("b") else "SELL"
                    sig_gen_hist[str(_side)] = int(sig_gen_hist.get(str(_side), 0)) + 1
                runtime_stats["signals_generated_by_side"] = sig_gen_hist
                try:
                    regime_now = _bundle_runtime_regime(bundle, idx, atr_window=14)
                except Exception:
                    regime_now = "NORMAL"

                for sig in signals:
                    side = "BUY" if str(getattr(sig, "direction", "")).lower().startswith("b") else "SELL"
                    sig_key_tuple = make_signal_key(
                        sig,
                        symbol=symbol,
                        entry_tf=entry_tf_for_symbol,
                        atr_value=atr_for_dedup,
                        bucket_atr_mult=dedup_bucket_atr_mult_symbol,
                    )
                    sig_key = serialize_signal_key(sig_key_tuple)
                    setup_type = _normalize_setup_type(getattr(sig, "setup_type", "GENERIC"))
                    sig_entry = float(getattr(sig, "entry_price", 0.0) or 0.0)
                    sig_sl = float(getattr(sig, "sl", 0.0) or 0.0)
                    sig_tp = float(getattr(sig, "tp", 0.0) or 0.0)
                    setup_family_key = _resolve_signal_setup_family_key(
                        sig,
                        symbol=symbol,
                        side=side,
                        setup_type=setup_type,
                        entry_price=sig_entry,
                        atr_value=atr_for_dedup,
                        bucket_atr_mult=dedup_bucket_atr_mult_symbol,
                    )
                    setup_level_bucket = int(sig_key_tuple[-1])
                    rg_ok, rg_reason, rg_ctx = evaluate_regime_gate(
                        regime=regime_now,
                        direction=side,
                        strategy_cfg=strategy_cfg_symbol,
                    )
                    if not rg_ok:
                        bump_regime_gate_reject_stats(runtime_stats, rg_reason, regime_now, symbol)
                        broker.management_events.append(
                            {
                                "time": _to_iso(bar_time),
                                "symbol": symbol,
                                "event": "REGIME_GATE_BLOCK",
                                "event_type": "REGIME_GATE_BLOCK",
                                "reason": str(rg_reason),
                                "direction": side,
                                "regime": regime_now,
                                "detail": json.dumps(rg_ctx, ensure_ascii=False),
                            }
                        )
                        continue
                    open_same_side_positions = [
                        _p
                        for _p in list(broker.open_positions.values())
                        if str(_p.get("symbol", "")) == str(symbol) and str(_p.get("type", "")).upper() == str(side).upper()
                    ]
                    same_family_positions = [
                        _p
                        for _p in open_same_side_positions
                        if _position_matches_setup_family(
                            _p,
                            setup_family_key=setup_family_key,
                            signal_key=sig_key,
                            setup_type=setup_type,
                            setup_level_bucket=setup_level_bucket,
                        )
                    ]
                    open_same_side_count = len(same_family_positions)
                    if open_same_side_count >= int(max_same_symbol_side_positions):
                        runtime_stats["duplicate_signal_blocks"] += 1
                        reason_hist = runtime_stats.get("duplicate_signal_block_reasons", {})
                        reason_hist["OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT"] = int(
                            reason_hist.get("OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT", 0)
                        ) + 1
                        runtime_stats["duplicate_signal_block_reasons"] = reason_hist
                        by_symbol = runtime_stats.get("duplicate_signal_blocks_by_symbol", {})
                        by_symbol[str(symbol)] = int(by_symbol.get(str(symbol), 0) or 0) + 1
                        runtime_stats["duplicate_signal_blocks_by_symbol"] = by_symbol
                        broker.management_events.append(
                            {
                                "time": _to_iso(bar_time),
                                "symbol": symbol,
                                "event": "SIGNAL_BLOCK",
                                "event_type": "SIGNAL_BLOCK",
                                "reason": "OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT",
                                "direction": side,
                                "detail": json.dumps(
                                    {
                                        "open_same_family_count": int(open_same_side_count),
                                        "limit": int(max_same_symbol_side_positions),
                                        "signal_key": str(sig_key),
                                        "setup_type": str(setup_type),
                                        "setup_level_bucket": int(setup_level_bucket),
                                    },
                                    ensure_ascii=False,
                                ),
                            }
                        )
                        continue
                    if open_same_side_count > 0 and int(max_same_symbol_side_positions) > 1:
                        if bool(scale_in_require_existing_profit):
                            best_unrealized_r: Optional[float] = None
                            for _p in same_family_positions:
                                r_now = _position_unrealized_r_at_price(_p, float(bar_open_mid))
                                if r_now is None:
                                    continue
                                best_unrealized_r = r_now if best_unrealized_r is None else max(best_unrealized_r, r_now)
                            if best_unrealized_r is None or float(best_unrealized_r) < float(scale_in_min_unrealized_r):
                                runtime_stats["duplicate_signal_blocks"] += 1
                                reason_hist = runtime_stats.get("duplicate_signal_block_reasons", {})
                                reason_hist["OPEN_POSITION_SCALEIN_NOT_IN_PROFIT"] = int(
                                    reason_hist.get("OPEN_POSITION_SCALEIN_NOT_IN_PROFIT", 0)
                                ) + 1
                            runtime_stats["duplicate_signal_block_reasons"] = reason_hist
                            by_symbol = runtime_stats.get("duplicate_signal_blocks_by_symbol", {})
                            by_symbol[str(symbol)] = int(by_symbol.get(str(symbol), 0) or 0) + 1
                            runtime_stats["duplicate_signal_blocks_by_symbol"] = by_symbol
                            broker.management_events.append(
                                {
                                    "time": _to_iso(bar_time),
                                    "symbol": symbol,
                                    "event": "SIGNAL_BLOCK",
                                    "event_type": "SIGNAL_BLOCK",
                                    "reason": "OPEN_POSITION_SCALEIN_NOT_IN_PROFIT",
                                    "direction": side,
                                    "detail": json.dumps(
                                        {
                                            "best_unrealized_r": float(best_unrealized_r)
                                            if best_unrealized_r is not None
                                            else None,
                                            "required_unrealized_r": float(scale_in_min_unrealized_r),
                                        },
                                        ensure_ascii=False,
                                    ),
                                }
                            )
                            continue
                        sig_confidence = float(getattr(sig, "confidence_score", 0.0) or 0.0)
                        if sig_confidence < float(scale_in_min_confidence):
                            runtime_stats["duplicate_signal_blocks"] += 1
                            reason_hist = runtime_stats.get("duplicate_signal_block_reasons", {})
                            reason_hist["OPEN_POSITION_SCALEIN_LOW_CONFIDENCE"] = int(
                                reason_hist.get("OPEN_POSITION_SCALEIN_LOW_CONFIDENCE", 0)
                            ) + 1
                            runtime_stats["duplicate_signal_block_reasons"] = reason_hist
                            by_symbol = runtime_stats.get("duplicate_signal_blocks_by_symbol", {})
                            by_symbol[str(symbol)] = int(by_symbol.get(str(symbol), 0) or 0) + 1
                            runtime_stats["duplicate_signal_blocks_by_symbol"] = by_symbol
                            broker.management_events.append(
                                {
                                    "time": _to_iso(bar_time),
                                    "symbol": symbol,
                                    "event": "SIGNAL_BLOCK",
                                    "event_type": "SIGNAL_BLOCK",
                                    "reason": "OPEN_POSITION_SCALEIN_LOW_CONFIDENCE",
                                    "direction": side,
                                    "detail": json.dumps(
                                        {
                                            "signal_confidence": float(sig_confidence),
                                            "min_confidence": float(scale_in_min_confidence),
                                        },
                                        ensure_ascii=False,
                                    ),
                                }
                            )
                            continue
                        latest_entry_bar_index: Optional[int] = None
                        for _p in same_family_positions:
                            try:
                                eb = int(_p.get("entry_bar_index"))
                            except (TypeError, ValueError):
                                continue
                            latest_entry_bar_index = eb if latest_entry_bar_index is None else max(latest_entry_bar_index, eb)
                        if (
                            latest_entry_bar_index is not None
                            and int(scale_in_min_bars_since_last_entry) > 0
                            and (int(idx) - int(latest_entry_bar_index)) < int(scale_in_min_bars_since_last_entry)
                        ):
                            runtime_stats["duplicate_signal_blocks"] += 1
                            reason_hist = runtime_stats.get("duplicate_signal_block_reasons", {})
                            reason_hist["OPEN_POSITION_SCALEIN_COOLDOWN"] = int(
                                reason_hist.get("OPEN_POSITION_SCALEIN_COOLDOWN", 0)
                            ) + 1
                            runtime_stats["duplicate_signal_block_reasons"] = reason_hist
                            by_symbol = runtime_stats.get("duplicate_signal_blocks_by_symbol", {})
                            by_symbol[str(symbol)] = int(by_symbol.get(str(symbol), 0) or 0) + 1
                            runtime_stats["duplicate_signal_blocks_by_symbol"] = by_symbol
                            broker.management_events.append(
                                {
                                    "time": _to_iso(bar_time),
                                    "symbol": symbol,
                                    "event": "SIGNAL_BLOCK",
                                    "event_type": "SIGNAL_BLOCK",
                                    "reason": "OPEN_POSITION_SCALEIN_COOLDOWN",
                                    "direction": side,
                                    "detail": json.dumps(
                                        {
                                            "latest_entry_bar_index": int(latest_entry_bar_index),
                                            "current_bar_index": int(idx),
                                            "min_bars_since_last_entry": int(scale_in_min_bars_since_last_entry),
                                        },
                                        ensure_ascii=False,
                                    ),
                                }
                            )
                            continue
                    pending_same_side_count = sum(
                        1
                        for o in list(pending_orders)
                        if str(o.symbol) == str(symbol)
                        and str(o.side).upper() == str(side).upper()
                        and _pending_order_matches_setup_family(
                            o,
                            setup_family_key=setup_family_key,
                            signal_key=sig_key,
                            setup_type=setup_type,
                            setup_level_bucket=setup_level_bucket,
                        )
                    )
                    if pending_same_side_count >= int(max_pending_same_symbol_side_orders):
                        runtime_stats["duplicate_signal_blocks"] += 1
                        reason_hist = runtime_stats.get("duplicate_signal_block_reasons", {})
                        reason_hist["PENDING_ORDER_SAME_SETUP_FAMILY_LIMIT"] = int(
                            reason_hist.get("PENDING_ORDER_SAME_SETUP_FAMILY_LIMIT", 0)
                        ) + 1
                        runtime_stats["duplicate_signal_block_reasons"] = reason_hist
                        by_symbol = runtime_stats.get("duplicate_signal_blocks_by_symbol", {})
                        by_symbol[str(symbol)] = int(by_symbol.get(str(symbol), 0) or 0) + 1
                        runtime_stats["duplicate_signal_blocks_by_symbol"] = by_symbol
                        broker.management_events.append(
                            {
                                "time": _to_iso(bar_time),
                                "symbol": symbol,
                                "event": "SIGNAL_BLOCK",
                                "event_type": "SIGNAL_BLOCK",
                                "reason": "PENDING_ORDER_SAME_SETUP_FAMILY_LIMIT",
                                "direction": side,
                                "detail": json.dumps(
                                    {
                                        "pending_same_family_count": int(pending_same_side_count),
                                        "limit": int(max_pending_same_symbol_side_orders),
                                        "signal_key": str(sig_key),
                                        "setup_type": str(setup_type),
                                        "setup_level_bucket": int(setup_level_bucket),
                                    },
                                    ensure_ascii=False,
                                ),
                            }
                        )
                        continue
                    signal_risk_percent = signal_effective_risk_percent(sig, risk_percent_symbol)
                    pr_ok, pr_reason, pr_ctx = evaluate_portfolio_risk(
                        candidate_symbol=symbol,
                        candidate_direction=side,
                        candidate_risk_percent=float(signal_risk_percent),
                        open_positions=list(broker.open_positions.values()),
                        pending_orders=list(pending_orders),
                        risk_cfg=risk_cfg_symbol,
                    )
                    if not pr_ok:
                        runtime_stats["max_open_blocks"] += 1
                        runtime_stats["orders_skipped_portfolio_risk"] = int(
                            runtime_stats.get("orders_skipped_portfolio_risk", 0)
                        ) + 1
                        bump_portfolio_risk_reject_stats(runtime_stats, pr_reason, symbol)
                        broker.management_events.append(
                            {
                                "time": _to_iso(bar_time),
                                "symbol": symbol,
                                "event": "PORTFOLIO_RISK_BLOCK",
                                "event_type": "PORTFOLIO_RISK_BLOCK",
                                "reason": str(pr_reason),
                                "direction": side,
                                "detail": json.dumps(pr_ctx, ensure_ascii=False),
                            }
                        )
                        continue
                    if (len(broker.open_positions) + len(pending_orders)) >= max_open_trades:
                        runtime_stats["max_open_blocks"] += 1
                        continue
                    next_idx = idx + 1
                    if next_idx >= len(df):
                        runtime_stats["orders_skipped_no_next_bar"] += 1
                        continue
                    execute_time = df["time"].iat[next_idx]
                    if hasattr(execute_time, "to_pydatetime"):
                        execute_time = execute_time.to_pydatetime()
                    if execute_time.tzinfo is None:
                        execute_time = execute_time.replace(tzinfo=timezone.utc)

                    if side == "BUY":
                        denom = sig_entry - sig_sl
                        numer = sig_tp - sig_entry
                    else:
                        denom = sig_sl - sig_entry
                        numer = sig_entry - sig_tp
                    rr_ratio = (numer / denom) if denom > 0 else 2.0
                    if rr_ratio <= 0 or not math.isfinite(rr_ratio):
                        rr_ratio = 2.0
                    if rr_quality_guard_enabled_symbol and min_rr_quality_floor_symbol > 0:
                        rr_ok_sched, rr_reason_sched, rr_now_sched = validate_rr_floor(
                            direction=side,
                            entry_price=float(sig_entry),
                            sl=float(sig_sl),
                            tp=float(sig_tp),
                            min_rr_floor=float(min_rr_quality_floor_symbol),
                        )
                        if not rr_ok_sched:
                            runtime_stats["orders_skipped_rr_quality"] = int(
                                runtime_stats.get("orders_skipped_rr_quality", 0)
                            ) + 1
                            rr_hist = runtime_stats.get("rr_quality_reasons", {})
                            rr_key = f"SCHEDULE_{str(rr_reason_sched)}"
                            rr_hist[rr_key] = int(rr_hist.get(rr_key, 0)) + 1
                            runtime_stats["rr_quality_reasons"] = rr_hist
                            broker.management_events.append(
                                {
                                    "time": _to_iso(bar_time),
                                    "symbol": symbol,
                                    "event": "RR_QUALITY_BLOCK",
                                    "event_type": "RR_QUALITY_BLOCK",
                                    "reason": rr_key,
                                    "direction": side,
                                    "detail": json.dumps(
                                        {
                                            "rr_ratio": float(rr_now_sched or 0.0),
                                            "rr_floor": float(min_rr_quality_floor_symbol),
                                            "signal_entry": float(sig_entry),
                                            "signal_sl": float(sig_sl),
                                            "signal_tp": float(sig_tp),
                                        },
                                        ensure_ascii=False,
                                    ),
                                }
                            )
                            if signal_log_enabled:
                                emit_signal_event(
                                    logging.getLogger(__name__),
                                    level=signal_log_level,
                                    event="SIGNAL_REJECTED",
                                    symbol=symbol,
                                    direction=side,
                                    message=(
                                        f"event=SIGNAL_REJECTED | symbol={symbol} | direction={side} | "
                                        f"tf={primary_timeframe} | reason=RR_QUALITY_{rr_reason_sched}"
                                    ),
                                    extra={
                                        "signal_reason": f"RR_QUALITY_{rr_reason_sched}",
                                        "signal_tf": str(primary_timeframe),
                                        "rr_ratio": float(rr_now_sched or 0.0),
                                        "rr_floor": float(min_rr_quality_floor_symbol),
                                    },
                                )
                            continue
                    signal_risk_percent = signal_effective_risk_percent(sig, risk_percent_symbol)
                    pending_orders.append(
                        PendingOrder(
                            symbol=symbol,
                            side=side,
                            signal_time=bar_time,
                            execute_time=execute_time,
                            signal_entry=sig_entry,
                            signal_sl=sig_sl,
                            signal_tp=sig_tp,
                            rr_ratio=float(rr_ratio),
                            confidence=float(getattr(sig, "confidence_score", 0.0) or 0.0),
                            source_bar_index=idx,
                            signal_key=sig_key,
                            setup_family_key=setup_family_key,
                            setup_type=setup_type,
                            setup_level_bucket=setup_level_bucket,
                            risk_percent=float(signal_risk_percent),
                        )
                    )
                    runtime_stats["signals_scheduled"] += 1
                    sig_sched_hist = runtime_stats.get("signals_scheduled_by_side", {})
                    sig_sched_hist[str(side)] = int(sig_sched_hist.get(str(side), 0)) + 1
                    runtime_stats["signals_scheduled_by_side"] = sig_sched_hist
                    sig_sched_by_symbol = runtime_stats.get("signals_scheduled_by_symbol", {})
                    sig_sched_by_symbol[str(symbol)] = int(sig_sched_by_symbol.get(str(symbol), 0) or 0) + 1
                    runtime_stats["signals_scheduled_by_symbol"] = sig_sched_by_symbol

            eq = broker.mark_to_market_equity(last_close_by_symbol)
            equity_rows.append(
                {
                    "time": bar_time,
                    "balance": float(broker.balance),
                    "equity": float(eq),
                    "open_positions": int(len(broker.open_positions)),
                }
            )

        if timeline:
            final_time = timeline[-1]
            for pos in list(broker.open_positions.values()):
                sym = pos.get("symbol")
                mid_mark = last_close_by_symbol.get(sym, float(pos.get("entry_price", 0.0)))
                mark = broker.compute_mark_exit_price(
                    symbol=str(sym or ""),
                    side=str(pos.get("type", "")),
                    mid_price=float(mid_mark),
                )
                broker.close_position(
                    position_ticket=int(pos["ticket"]),
                    symbol=sym,
                    volume=None,
                    price=float(mark),
                    close_time=final_time,
                    reason="end_of_backtest",
                    close_bar_index=int(last_bar_index_by_symbol.get(str(sym), pos.get("entry_bar_index", 0))),
                )

        tm_close_reasons: Dict[str, int] = {}
        tm_close_count = 0
        tm_protected_count = 0
        for ev in broker.management_events:
            evt = str(ev.get("event_type") or ev.get("event") or "").upper()
            if evt == "TIME_MGMT_EDGE_INVALID_PROTECTED":
                tm_protected_count += 1
                continue
            if evt in {"TIME_MGMT_CLOSE_EDGE_INVALID", "TIME_MGMT_CLOSE_STALLED", "TIME_MGMT_CLOSE_SMALL_LOSS"}:
                tm_close_count += 1
                reason = str(ev.get("reason_code") or evt)
                tm_close_reasons[reason] = int(tm_close_reasons.get(reason, 0)) + 1
        runtime_stats["time_mgmt_close_count"] = int(tm_close_count)
        runtime_stats["time_mgmt_close_reasons"] = dict(tm_close_reasons)
        runtime_stats["time_mgmt_protected_count"] = int(tm_protected_count)

        collision_summary = summarize_collision_events(total_trades=len(broker.closed_trades))
        runtime_stats["collision_trades"] = int(collision_summary.get("collision_trades", 0) or 0)
        runtime_stats["collision_rate"] = float(collision_summary.get("collision_rate", 0.0) or 0.0)
        runtime_stats["collision_win_possible_rate"] = float(
            collision_summary.get("collision_win_possible_rate", 0.0) or 0.0
        )
        runtime_stats["collision_loss_possible_rate"] = float(
            collision_summary.get("collision_loss_possible_rate", 0.0) or 0.0
        )
        runtime_stats["collision_resolved_to_sl"] = int(broker.collision_resolved_to_sl)
        runtime_stats["collision_resolved_to_tp"] = int(broker.collision_resolved_to_tp)
        runtime_stats["gap_exit_stop_loss_count"] = int(broker.gap_exit_stop_loss_count)
        runtime_stats["gap_exit_take_profit_count"] = int(broker.gap_exit_take_profit_count)

        runtime_stats["max_open_positions_observed"] = broker.max_open_positions_observed
        merge_exception_counters_into(runtime_stats)

        trades_df = _serialize_trade_rows(broker.closed_trades)
        if not trades_df.empty:
            trades_df = trades_df.sort_values(by=["exit_time", "symbol", "ticket"]).reset_index(drop=True)
        equity_df = pd.DataFrame(equity_rows)
        if not equity_df.empty:
            equity_df["time"] = pd.to_datetime(equity_df["time"], utc=True)
            equity_df = equity_df.sort_values("time").reset_index(drop=True)

        run_meta = {
            "run_id": run_id,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "config_path": cfg_path or os.path.abspath(os.path.join(base_dir, "config", "config.yaml")),
            "months": int(getattr(args, "months", 0) or 0),
            "days": int(days_effective) if days_effective is not None else None,
            "range_unit": str(range_unit_effective),
            "range_value": int(range_value_effective),
            "range_source": str(range_source_effective),
            "timeframe": primary_timeframe,
            "trend_tf": str(fetch_tf_cfg.get("trend_tf") or primary_timeframe).upper(),
            "confirm_tf": str(fetch_tf_cfg.get("confirm_tf") or "H1").upper(),
            "confirm_tf_enabled": bool(fetch_tf_cfg.get("confirm_tf_enabled", False)),
            "entry_tf": str(fetch_tf_cfg.get("entry_tf") or primary_timeframe).upper(),
            "news_filter_enabled_effective": bool((cfg.get("strategy", {}) if isinstance(cfg, dict) else {}).get("news_filter_enabled", True)),
            "backtest_disable_news_filter": bool((cfg.get("strategy", {}) if isinstance(cfg, dict) else {}).get("backtest_disable_news_filter", True)),
            "symbols_requested": symbols,
            "symbols_with_data": list(symbol_frames.keys()),
            "start_utc": start_utc.isoformat(),
            "end_utc": end_utc.isoformat(),
            "window_id": window_id_effective or None,
            "window_label": window_label_effective or None,
            "initial_balance": float(initial_balance),
            "final_balance": float(broker.balance),
            "open_positions_end": int(len(broker.open_positions)),
            "account_balance_at_start_snapshot": float(account_balance),
            "cost_model": cost_cfg,
            "oos_ratio": float(oos_ratio),
            "walk_forward_folds": int(walk_forward_folds),
            "collision_resolution_policy": str(collision_policy),
            "simulate_bid_ask_fills": bool(simulate_bid_ask_fills_cfg),
            "spread_aware_stop_triggers": bool(spread_aware_stop_triggers_cfg),
            "gap_exit_at_open": bool(gap_exit_at_open_cfg),
            "spread_points_default": float(spread_points_default_cfg),
            "spread_points_by_symbol": dict(spread_points_by_symbol_cfg),
            "post_backtest_analytics_enabled": bool(post_backtest_analytics_enabled),
            "stage_trace_enabled": bool(stage_trace_enabled),
            "runtime_profile_enabled": bool(runtime_profile_enabled),
            "output_directory": run_dir,
        }
        temporal_validation = _compute_temporal_validation(
            trades_df=trades_df,
            oos_ratio=oos_ratio,
            walk_forward_folds=walk_forward_folds,
        )

        report = _build_report(
            trades_df=trades_df,
            equity_curve_df=equity_df,
            cfg=cfg,
            runtime_stats=runtime_stats,
            run_meta=run_meta,
            temporal_validation=temporal_validation,
        )
        report_progress(
            92.0,
            "write_outputs",
            "Writing output artifacts",
            extra={"total_trades": int(report.get("summary", {}).get("total_trades", 0) or 0)},
        )

        trades_path = os.path.join(run_dir, "backtest_trades.csv")
        report_path = os.path.join(run_dir, "backtest_report.json")
        equity_path = os.path.join(run_dir, "equity_curve.csv")
        symbol_path = os.path.join(run_dir, "symbol_performance.csv")
        management_path = os.path.join(run_dir, "management_events.csv")
        stage_trace_path = os.path.join(run_dir, "strategy_stage_trace.csv")
        candle_audit_path = os.path.join(run_dir, "blueprint_candle_audit.csv")
        trade_execution_audit_path = os.path.join(run_dir, "trade_execution_audit.csv")
        collision_report_path = os.path.join(run_dir, "collision_report.csv")
        collision_sensitivity_path = os.path.join(run_dir, "collision_sensitivity.csv")
        collision_sensitivity_summary_path = os.path.join(run_dir, "collision_sensitivity_summary.json")
        oos_summary_path = os.path.join(run_dir, "out_of_sample_summary.json")
        walk_forward_path = os.path.join(run_dir, "walk_forward_folds.csv")
        pending_path = os.path.join(run_dir, "pending_orders_remaining.json")
        audit_summary_path = _trade_execution_audit_summary_path(run_dir=run_dir)

        trades_df.to_csv(trades_path, index=False)
        equity_df.to_csv(equity_path, index=False)
        pd.DataFrame(report.get("symbol_performance", [])).to_csv(symbol_path, index=False)
        pd.DataFrame(broker.management_events).to_csv(management_path, index=False)
        if strategy_stage_trace_rows:
            pd.DataFrame(strategy_stage_trace_rows).to_csv(stage_trace_path, index=False)
        if blueprint_candle_audit_rows:
            pd.DataFrame(blueprint_candle_audit_rows).to_csv(candle_audit_path, index=False)
        audit_df = pd.DataFrame(trade_execution_audit_rows)
        audit_df.to_csv(trade_execution_audit_path, index=False)
        with open(oos_summary_path, "w", encoding="utf-8") as f:
            json.dump((temporal_validation or {}).get("oos", {}), f, indent=2, ensure_ascii=False, default=str)
        pd.DataFrame(((temporal_validation or {}).get("walk_forward", {}) or {}).get("folds", [])).to_csv(
            walk_forward_path, index=False
        )
        save_collision_report(collision_report_path)
        collision_sensitivity_rows: List[Dict[str, Any]] = []
        collision_sensitivity_summary: Dict[str, Any] = {}
        collision_rows = get_collision_rows()
        if any(bool(r.get("collision_detected", False)) for r in collision_rows):
            candle_open_lookup: Dict[Tuple[str, str], float] = {}
            for sym, bundle in symbol_frames.items():
                df_entry = bundle.get("df_entry")
                if df_entry is None or "time" not in df_entry.columns or "open" not in df_entry.columns:
                    continue
                for t, o in zip(df_entry["time"].tolist(), df_entry["open"].tolist()):
                    try:
                        ts = t.to_pydatetime() if hasattr(t, "to_pydatetime") else t
                        if isinstance(ts, datetime) and ts.tzinfo is None:
                            ts = ts.replace(tzinfo=timezone.utc)
                        candle_open_lookup[(str(sym), _to_iso(ts))] = float(o)
                    except Exception:
                        continue
            total_net_pnl = float(sum(float(t.get("net_pnl", 0.0) or 0.0) for t in broker.closed_trades))
            collision_sensitivity_rows, collision_sensitivity_summary = compute_collision_sensitivity(
                collision_rows=collision_rows,
                closed_trades=broker.closed_trades,
                symbol_info=sym_info,
                candle_open_lookup=candle_open_lookup,
                total_trades=len(broker.closed_trades),
                total_net_pnl=total_net_pnl,
            )
            if collision_sensitivity_rows:
                save_collision_sensitivity_csv(collision_sensitivity_path, collision_sensitivity_rows)
                save_collision_sensitivity_summary(
                    collision_sensitivity_summary_path,
                    collision_sensitivity_summary,
                )
        else:
            logging.info("Collision sensitivity skipped: no collision trades detected")
        os.makedirs(os.path.dirname(audit_summary_path), exist_ok=True)
        with open(audit_summary_path, "w", encoding="utf-8") as f:
            f.write(
                _build_trade_execution_audit_summary_md(
                    run_id=run_id,
                    run_dir=run_dir,
                    audit_df=audit_df,
                )
            )
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False, default=str)
        with open(pending_path, "w", encoding="utf-8") as f:
            json.dump(
                [
                    {
                        "symbol": p.symbol,
                        "side": p.side,
                        "signal_time": _to_iso(p.signal_time),
                        "execute_time": _to_iso(p.execute_time),
                        "signal_entry": p.signal_entry,
                        "signal_sl": p.signal_sl,
                        "signal_tp": p.signal_tp,
                        "rr_ratio": p.rr_ratio,
                        "confidence": p.confidence,
                        "source_bar_index": p.source_bar_index,
                        "signal_key": p.signal_key,
                        "setup_family_key": p.setup_family_key,
                        "setup_type": p.setup_type,
                        "setup_level_bucket": p.setup_level_bucket,
                        "risk_percent": p.risk_percent,
                    }
                    for p in pending_orders
                ],
                f,
                indent=2,
                ensure_ascii=False,
            )
        if bool(post_backtest_analytics_enabled):
            post_analytics = _run_post_backtest_analytics(
                report_path=report_path,
                run_dir=run_dir,
                output_root=output_root,
                logger=logging.getLogger(__name__),
            )
        else:
            post_analytics = {"_skipped": True}
            logging.info("[POST-BACKTEST] skipped by fast-iteration setting")
        report_progress(
            100.0,
            "completed",
            "Backtest completed",
            extra={
                "report_path": str(report_path),
                "run_dir": str(run_dir),
                "total_trades": int(report.get("summary", {}).get("total_trades", 0) or 0),
            },
            force=True,
        )

        return {
            "report_path": report_path,
            "trades_path": trades_path,
            "equity_path": equity_path,
            "symbol_path": symbol_path,
            "management_path": management_path,
            "stage_trace_path": stage_trace_path if os.path.exists(stage_trace_path) else None,
            "blueprint_candle_audit_path": candle_audit_path if os.path.exists(candle_audit_path) else None,
            "trade_execution_audit_path": trade_execution_audit_path,
            "trade_execution_audit_summary_path": audit_summary_path,
            "collision_report_path": collision_report_path,
            "collision_summary": collision_summary,
            "collision_sensitivity_path": (
                collision_sensitivity_path if os.path.exists(collision_sensitivity_path) else None
            ),
            "collision_sensitivity_summary_path": (
                collision_sensitivity_summary_path if os.path.exists(collision_sensitivity_summary_path) else None
            ),
            "collision_sensitivity_summary": collision_sensitivity_summary,
            "out_of_sample_summary_path": oos_summary_path,
            "walk_forward_path": walk_forward_path,
            "summary": report.get("summary", {}),
            "run_metadata": report.get("run_metadata", {}),
            "config_path": run_meta.get("config_path"),
            "runtime_flow_stats": report.get("runtime_flow_stats", {}),
            "run_dir": run_dir,
            "post_backtest_analytics": post_analytics,
            "post_backtest_analytics_snapshot_path": str(
                post_analytics.get("_snapshot_path")
            ) if isinstance(post_analytics, dict) else None,
        }
    except Exception as exc:
        try:
            report_progress(
                100.0,
                "failed",
                f"Backtest failed: {exc}",
                extra={"error": str(exc)},
                force=True,
            )
        except Exception:
            pass
        raise
    finally:
        try:
            mt5.shutdown()
        except Exception:
            record_exception(
                "backtest.run_backtest.run_backtest",
                operation="mt5_shutdown",
                logger=logging.getLogger(__name__),
                recoverable=True,
            )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="TomcatBot real-data MT5 backtest runner")
    parser.add_argument("--months", type=int, default=3, help="How many months of historical data to fetch (default: 3)")
    parser.add_argument("--days", type=int, default=None, help="Optional explicit day range; when set, overrides --months")
    parser.add_argument("--start", type=str, default="", help="Exact UTC start date/date-time; overrides --days/--months when paired with --end")
    parser.add_argument("--end", type=str, default="", help="Exact UTC end date/date-time; overrides --days/--months when paired with --start")
    parser.add_argument("--window-id", type=str, default="", help="Stable identifier for the evaluated date window")
    parser.add_argument("--label", type=str, default="", help="Human-readable label for the evaluated date window")
    parser.add_argument("--timeframe", type=str, default=None, choices=sorted(TIMEFRAME_MAP.keys()), help="Backtest timeframe")
    parser.add_argument("--symbols", type=str, default="", help="Comma-separated symbols override (default: config symbols)")
    parser.add_argument("--initial-balance", type=float, default=None, help="Optional initial balance override")
    parser.add_argument("--config-path", type=str, default="", help="Optional config file path for A/B profile runs")
    parser.add_argument("--output-dir", type=str, default="", help="Output directory root (default: backtest/output)")
    parser.add_argument("--run-id", type=str, default="", help="Optional explicit run id (folder name)")
    parser.add_argument("--progress-file", type=str, default="", help="Optional progress JSON file path")
    parser.add_argument("--log-level", type=str, default="INFO", help="Logging level (DEBUG, INFO, WARNING, ERROR)")
    parser.add_argument("--stage-trace", action="store_true", help="Emit per-stage strategy trace rows into backtest output")
    parser.add_argument("--runtime-profile", action="store_true", help="Aggregate timing/profile stats for blueprint signal generation")
    parser.add_argument("--skip-post-backtest", action="store_true", help="Skip post-backtest analytics subprocesses for faster debug loops")
    parser.add_argument("--oos-ratio", type=float, default=None, help="Out-of-sample ratio in (0,1). Default from config.backtest.oos_ratio or 0.3")
    parser.add_argument("--walk-forward-folds", type=int, default=None, help="Walk-forward fold count (>=2). Default from config.backtest.walk_forward_folds or 4")
    parser.add_argument(
        "--collision-policy",
        type=str,
        default=None,
        choices=sorted(COLLISION_POLICIES),
        help="Same-bar SL/TP collision policy. Default from config.backtest.collision_resolution_policy or SL_FIRST",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    lvl = getattr(logging, str(args.log_level).upper(), logging.INFO)
    logging.basicConfig(level=lvl, format="[%(asctime)s] %(levelname)s: %(message)s")
    result = run_backtest(args)
    summary = result.get("summary", {})
    print("Backtest completed.")
    print(f"Run directory: {result.get('run_dir')}")
    print(f"Report: {result.get('report_path')}")
    print(f"Config path: {result.get('config_path')}")
    if result.get("stage_trace_path"):
        print(f"Stage trace: {result.get('stage_trace_path')}")
    if result.get("blueprint_candle_audit_path"):
        print(f"Blueprint candle audit: {result.get('blueprint_candle_audit_path')}")
    if result.get("post_backtest_analytics_snapshot_path"):
        print(f"Post-backtest analytics: {result.get('post_backtest_analytics_snapshot_path')}")
    print(f"Trades: {result.get('trades_path')}")
    print(f"Total trades: {summary.get('total_trades')}")
    runtime_stats = result.get("runtime_flow_stats", {}) or {}
    print(f"Portfolio risk blocks: {runtime_stats.get('portfolio_risk_blocks', 0)}")
    print(f"Regime gate blocks: {runtime_stats.get('regime_gate_blocks', 0)}")
    print(f"RR quality blocks: {runtime_stats.get('orders_skipped_rr_quality', 0)}")
    collision_summary = result.get("collision_summary", {}) or {}
    print(f"Collision report: {result.get('collision_report_path')}")
    print(f"Collision trades: {collision_summary.get('collision_trades', 0)}")
    print(f"Collision rate: {collision_summary.get('collision_rate', 0.0)}")
    print(f"Collision policy: {summary.get('collision_resolution_policy')}")
    print(f"Collision resolved to SL: {summary.get('collision_resolved_to_sl')}")
    print(f"Collision resolved to TP: {summary.get('collision_resolved_to_tp')}")
    print(f"Collision win possible rate: {collision_summary.get('collision_win_possible_rate', 0.0)}")
    print(f"Collision loss possible rate: {collision_summary.get('collision_loss_possible_rate', 0.0)}")
    if result.get("out_of_sample_summary_path"):
        print(f"OOS summary: {result.get('out_of_sample_summary_path')}")
    if result.get("walk_forward_path"):
        print(f"Walk-forward CSV: {result.get('walk_forward_path')}")
    collision_sens = result.get("collision_sensitivity_summary", {}) or {}
    if result.get("collision_sensitivity_path") and collision_sens:
        print(f"Collision sensitivity CSV: {result.get('collision_sensitivity_path')}")
        print(f"Collision sensitivity summary: {result.get('collision_sensitivity_summary_path')}")
        print(f"Sensitivity collision count: {collision_sens.get('collision_count', 0)}")
        print(
            "Sensitivity baseline collision PnL: "
            f"{collision_sens.get('baseline_total_pnl_on_collision_trades', 0.0)}"
        )
        print(
            "Sensitivity total PnL by policy: "
            f"{collision_sens.get('total_pnl_by_policy_on_collision_trades', {})}"
        )
        print(
            "Sensitivity delta vs baseline by policy: "
            f"{collision_sens.get('delta_vs_baseline_by_policy', {})}"
        )
        print(
            "Sensitivity % of total trades affected: "
            f"{collision_sens.get('percent_of_total_trades_affected', 0.0)}"
        )
        print(
            "Sensitivity % of total PnL affected: "
            f"{collision_sens.get('percent_of_total_pnl_affected')}"
        )
    else:
        print("Collision sensitivity: skipped (no collision trades)")
    print(f"Win rate: {summary.get('win_rate_pct')}")
    print(f"Net profit: {summary.get('net_profit')}")
    print(f"Final balance: {summary.get('final_balance')}")


if __name__ == "__main__":
    main()
