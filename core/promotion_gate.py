"""Promotion/readiness gate evaluation for real-account go/no-go decisions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

import pandas as pd


@dataclass(frozen=True)
class PromotionCriteria:
    profit_factor_min: float = 1.30
    positive_weeks_ratio_min: float = 0.60
    max_drawdown_pct_max: float = 10.0
    min_trades: int = 80


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return float(default)


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def compute_positive_weeks_ratio(trades_df: Optional[pd.DataFrame]) -> float:
    """Compute ratio of profitable weeks from trade ledger."""
    if trades_df is None or trades_df.empty:
        return 0.0
    if "exit_time" not in trades_df.columns or "net_pnl" not in trades_df.columns:
        return 0.0
    try:
        tmp = trades_df.copy()
        tmp["exit_time"] = pd.to_datetime(tmp["exit_time"], errors="coerce", utc=True)
        tmp = tmp.dropna(subset=["exit_time"])
        if tmp.empty:
            return 0.0
        tmp["iso_year"] = tmp["exit_time"].dt.isocalendar().year.astype(int)
        tmp["iso_week"] = tmp["exit_time"].dt.isocalendar().week.astype(int)
        weekly = tmp.groupby(["iso_year", "iso_week"], dropna=False)["net_pnl"].sum()
        if weekly.empty:
            return 0.0
        positive = int((weekly > 0).sum())
        total = int(len(weekly))
        return float(positive / total) if total > 0 else 0.0
    except Exception:
        return 0.0


def evaluate_promotion_gate(
    *,
    profit_factor: float,
    positive_weeks_ratio: float,
    max_drawdown_pct: float,
    total_trades: int,
    criteria: PromotionCriteria,
) -> Dict[str, Any]:
    """Return deterministic go/no-go decision with criterion-level breakdown."""
    pf_ok = float(profit_factor) >= float(criteria.profit_factor_min)
    weeks_ok = float(positive_weeks_ratio) >= float(criteria.positive_weeks_ratio_min)
    dd_ok = float(max_drawdown_pct) <= float(criteria.max_drawdown_pct_max)
    trades_ok = int(total_trades) >= int(criteria.min_trades)
    all_ok = bool(pf_ok and weeks_ok and dd_ok and trades_ok)
    return {
        "decision": "GO" if all_ok else "NO_GO",
        "all_criteria_passed": bool(all_ok),
        "criteria": {
            "profit_factor": {
                "value": float(profit_factor),
                "required_min": float(criteria.profit_factor_min),
                "passed": bool(pf_ok),
            },
            "positive_weeks_ratio": {
                "value": float(positive_weeks_ratio),
                "required_min": float(criteria.positive_weeks_ratio_min),
                "passed": bool(weeks_ok),
            },
            "max_drawdown_pct": {
                "value": float(max_drawdown_pct),
                "required_max": float(criteria.max_drawdown_pct_max),
                "passed": bool(dd_ok),
            },
            "total_trades": {
                "value": int(total_trades),
                "required_min": int(criteria.min_trades),
                "passed": bool(trades_ok),
            },
        },
    }


def evaluate_from_backtest_artifacts(
    *,
    report: Dict[str, Any],
    trades_df: Optional[pd.DataFrame],
    criteria: PromotionCriteria,
) -> Dict[str, Any]:
    summary = report.get("summary", {}) if isinstance(report, dict) else {}
    drawdown = report.get("drawdown", {}) if isinstance(report, dict) else {}
    pf = _to_float(summary.get("profit_factor", 0.0), 0.0)
    total_trades = _to_int(summary.get("total_trades", 0), 0)
    max_dd_pct = _to_float(drawdown.get("max_drawdown_pct", 999.0), 999.0)
    positive_weeks_ratio = compute_positive_weeks_ratio(trades_df)
    out = evaluate_promotion_gate(
        profit_factor=pf,
        positive_weeks_ratio=positive_weeks_ratio,
        max_drawdown_pct=max_dd_pct,
        total_trades=total_trades,
        criteria=criteria,
    )
    out["metrics"] = {
        "profit_factor": float(pf),
        "positive_weeks_ratio": float(positive_weeks_ratio),
        "max_drawdown_pct": float(max_dd_pct),
        "total_trades": int(total_trades),
    }
    return out

