"""Backtest report building, trade serialization, and audit summaries."""
from __future__ import annotations

import json
import math
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd

from backtest.engine.backtest_helpers import to_iso
from backtest.engine.blueprint_stats import accumulate_blueprint_stage_profile
from backtest.engine.broker import COLLISION_POLICY_SL_FIRST

def safe_pct(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return float(numerator) / float(denominator) * 100.0

def trade_execution_audit_summary_path(*, run_dir: str) -> str:
    return os.path.join(run_dir, "trade_execution_audit_summary.md")


def build_trade_execution_audit_summary_md(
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
        f"- percentage where spread >= 30% of sl_distance: `{safe_pct(int(spread_ge_30pct_sl.sum()), len(df)):.2f}%`",
        f"- percentage where sl_distance < spread * 2: `{safe_pct(int(sl_lt_2x_spread.sum()), len(df)):.2f}%`",
        f"- percentage where tp_distance < sl_distance: `{safe_pct(int(tp_lt_sl.sum()), len(df)):.2f}%`",
        f"- percentage where fill_price_open != signal_entry: `{safe_pct(int(fill_mismatch.sum()), len(df)):.2f}%`",
    ]
    return "\n".join(lines)

def build_drawdown_stats(equity_curve: pd.DataFrame) -> Dict[str, Any]:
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
        "max_drawdown_start": to_iso(equity_curve.iloc[start_idx]["time"]),
        "max_drawdown_end": to_iso(equity_curve.iloc[min_idx]["time"]),
    }


def streaks(pnls: List[float]) -> Dict[str, int]:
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


def compute_trade_metrics_for_slice(trades_df: pd.DataFrame) -> Dict[str, Any]:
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


def compute_temporal_validation(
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
            "in_sample": compute_trade_metrics_for_slice(pd.DataFrame()),
            "out_of_sample": compute_trade_metrics_for_slice(pd.DataFrame()),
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
            "split_time_utc": to_iso(split_time.to_pydatetime()),
            "in_sample": compute_trade_metrics_for_slice(in_sample),
            "out_of_sample": compute_trade_metrics_for_slice(out_sample),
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
            train_metrics = compute_trade_metrics_for_slice(train_df)
            test_metrics = compute_trade_metrics_for_slice(test_df)
            fold_row = {
                "fold": i,
                "train_start_utc": to_iso(start_time.to_pydatetime()),
                "train_end_utc": to_iso(test_start.to_pydatetime()),
                "test_start_utc": to_iso(test_start.to_pydatetime()),
                "test_end_utc": to_iso(test_end.to_pydatetime()),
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


def build_report(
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

    streak_stats = streaks(list(closed["net_pnl"].astype(float))) if total else {"max_consecutive_wins": 0, "max_consecutive_losses": 0}
    drawdown_stats = build_drawdown_stats(equity_curve_df)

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


def serialize_trade_rows(trades: List[Dict[str, Any]]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for t in trades:
        row = dict(t)
        row["signal_time"] = to_iso(row.get("signal_time"))
        row["entry_time"] = to_iso(row.get("entry_time"))
        row["exit_time"] = to_iso(row.get("exit_time"))
        row["partial_events_json"] = json.dumps(
            [
                {
                    "time": to_iso(e.get("time")),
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
                    "time": to_iso(e.get("time")),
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
