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
from backtest.engine.metrics import (
    _build_entry_runtime_metrics,
    _bundle_runtime_atr,
    _bundle_runtime_regime,
    _compute_atr_series_from_tr,
    _compute_regime_series_from_tr,
    _compute_true_range_series,
)

from backtest.engine.loader import (
    TIMEFRAME_MAP,
    _fetch_symbol_info,
    _fetch_historical_data,
    _timeframe_to_minutes,
    _prefetch_start,
    _build_symbol_frames,
)

from backtest.engine.timeline import (
    build_time_index,
    resolve_simulation_timeline,
    bars_at_time,
)
from backtest.engine.simulator import new_runtime_stats
from backtest.engine.backtest_helpers import (
    compute_actual_risk_amount,
    position_unrealized_r_at_price,
    resolve_pip_size,
    resolve_risk_percent,
    to_iso,
)
from backtest.engine.reporting import (
    build_report,
    build_trade_execution_audit_summary_md,
    compute_temporal_validation,
    serialize_trade_rows,
    trade_execution_audit_summary_path,
)
# Re-export for tests and legacy imports
_build_report = build_report
_compute_temporal_validation = compute_temporal_validation
_serialize_trade_rows = serialize_trade_rows
_trade_execution_audit_summary_path = trade_execution_audit_summary_path
_build_trade_execution_audit_summary_md = build_trade_execution_audit_summary_md
_to_iso = to_iso
_resolve_risk_percent = resolve_risk_percent
_resolve_pip_size = resolve_pip_size
_compute_actual_risk_amount = compute_actual_risk_amount
_position_unrealized_r_at_price = position_unrealized_r_at_price

from backtest.engine.broker import (
    BacktestBroker,
    PendingOrder,
    COLLISION_POLICIES,
    COLLISION_POLICY_SL_FIRST,
    COLLISION_POLICY_TP_FIRST,
    COLLISION_POLICY_OPEN_DISTANCE,
    _normalize_collision_policy,
    _coerce_positive_float,
    _coerce_non_negative_float,
    _normalize_symbol_cost_map,
    _resolve_backtest_spread_inputs,
    _build_guardian_position_from_open_position,
    _normalize_setup_type,
    _normalize_setup_level_bucket,
    _make_setup_family_key,
    _resolve_signal_setup_family_key,
    _position_matches_setup_family,
    _pending_order_matches_setup_family,
)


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

        time_index = build_time_index(symbol_frames, symbols)
        timeline, _timeline_all, total_symbol_bars = resolve_simulation_timeline(time_index, start_utc)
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
        runtime_stats = new_runtime_stats(
            risk_percent=risk_percent,
            max_open_trades=max_open_trades,
            rr_quality_guard_enabled=rr_quality_guard_enabled,
            min_rr_quality_floor=min_rr_quality_floor,
            collision_policy=collision_policy,
            simulate_bid_ask_fills=simulate_bid_ask_fills_cfg,
            spread_aware_stop_triggers=spread_aware_stop_triggers_cfg,
            gap_exit_at_open=gap_exit_at_open_cfg,
            spread_points_default=spread_points_default_cfg,
            spread_points_by_symbol=spread_points_by_symbol_cfg,
            stage_trace_enabled=stage_trace_enabled,
            runtime_profile_enabled=runtime_profile_enabled,
        )
        symbol_runtime_cfg_cache: Dict[str, Dict[str, Any]] = {}

        from backtest.engine.sim_env import BacktestSimEnv
        from backtest.engine.bar_loop import run_bar_simulation

        sim_env = BacktestSimEnv(
            broker=broker,
            symbol_frames=symbol_frames,
            timeline=timeline,
            time_index=time_index,
            pending_orders=pending_orders,
            signal_dedup_state_by_symbol=signal_dedup_state_by_symbol,
            last_close_by_symbol=last_close_by_symbol,
            last_bar_index_by_symbol=last_bar_index_by_symbol,
            equity_rows=equity_rows,
            trade_execution_audit_rows=trade_execution_audit_rows,
            strategy_stage_trace_rows=strategy_stage_trace_rows,
            blueprint_candle_audit_rows=blueprint_candle_audit_rows,
            runtime_stats=runtime_stats,
            processed_symbol_bars=processed_symbol_bars,
            total_symbol_bars=total_symbol_bars,
            report_progress=report_progress,
            cfg=cfg,
            symbol_cfg_map=symbol_cfg_map,
            symbol_runtime_cfg_cache=symbol_runtime_cfg_cache,
            max_open_trades=max_open_trades,
            signal_log_enabled=signal_log_enabled,
            signal_log_level=signal_log_level,
            stage_trace_enabled=stage_trace_enabled,
            runtime_profile_enabled=runtime_profile_enabled,
            candle_audit_enabled=candle_audit_enabled,
            dedup_enabled=dedup_enabled,
            dedup_cooldown_bars=dedup_cooldown_bars,
            dedup_bucket_atr_mult=dedup_bucket_atr_mult,
            setup_invalidation_enabled=setup_invalidation_enabled,
            setup_invalidation_move_atr_mult=setup_invalidation_move_atr_mult,
            setup_invalidation_apply_on_scheduled_market_orders=setup_invalidation_apply_on_scheduled_market_orders,
            rr_quality_guard_enabled=rr_quality_guard_enabled,
            min_rr_quality_floor=min_rr_quality_floor,
            max_lot_cap_cfg=max_lot_cap_cfg,
            min_volume_policy_cfg=min_volume_policy_cfg,
            max_risk_mult_rounding_cfg=max_risk_mult_rounding_cfg,
            max_spread_cfg=max_spread_cfg,
            min_sl_spread_ratio_cfg=min_sl_spread_ratio_cfg,
            auto_adjust_sl_for_spread_cfg=auto_adjust_sl_for_spread_cfg,
            atr_window=atr_window,
            trail_atr_multiplier=trail_atr_multiplier,
            partial_tp_pct=partial_tp_pct,
            partial_rr=partial_rr,
            be_enabled=be_enabled,
            be_trigger_rr=be_trigger_rr,
            be_offset_ticks=be_offset_ticks,
            trailing_enabled=trailing_enabled,
            trailing_start_rr=trailing_start_rr,
            trailing_step_rr=trailing_step_rr,
            time_mgmt_cfg=time_mgmt_cfg,
            verbose_management_logs=verbose_management_logs,
            sym_info=sym_info,
            shared_tf_data=shared_tf_data,
            unified_tf_requirements=unified_tf_requirements,
            primary_timeframe=primary_timeframe,
            risk_percent=risk_percent,
        )
        run_bar_simulation(sim_env)
        processed_symbol_bars = sim_env.processed_symbol_bars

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
