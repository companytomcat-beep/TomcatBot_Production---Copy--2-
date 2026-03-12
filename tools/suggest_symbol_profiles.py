"""Suggest per-symbol strategy/risk profile from backtest symbol performance.

Reads symbol_performance.csv and emits a suggested symbol_profiles yaml.
This helper is advisory and does not modify runtime config automatically.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict

import pandas as pd
import yaml


def _suggest_risk_percent(trades: int, profit_factor: float) -> float:
    if trades < 5:
        return 0.25
    if profit_factor >= 1.5:
        return 1.00
    if profit_factor >= 1.0:
        return 0.70
    if profit_factor >= 0.7:
        return 0.50
    return 0.35


def _suggest_rr_floor(trades: int, profit_factor: float) -> float:
    if trades < 5:
        return 1.4
    if profit_factor >= 1.5:
        return 1.0
    if profit_factor >= 1.0:
        return 1.2
    return 1.4


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def build_profile(df: pd.DataFrame) -> Dict[str, Any]:
    profiles: Dict[str, Any] = {}
    for _, row in df.iterrows():
        symbol = str(row.get("symbol", "")).strip().upper()
        if not symbol:
            continue
        trades = int(_to_float(row.get("trades"), 0))
        pf = _to_float(row.get("profit_factor"), 0.0)
        rr_floor = _suggest_rr_floor(trades, pf)
        risk_pct = _suggest_risk_percent(trades, pf)

        # Conservative spread defaults by asset class
        if "XAU" in symbol or "XAG" in symbol:
            max_spread_points = 70
        elif "BTC" in symbol or "ETH" in symbol:
            max_spread_points = 200
        else:
            max_spread_points = 40

        profiles[symbol] = {
            "strategy": {
                "rr_quality_guard_enabled": True,
                "min_rr_quality_floor": float(rr_floor),
                "signal_dedup_enabled": True,
                "signal_dedup_cooldown_bars": 12,
            },
            "risk": {
                "risk_percent": float(risk_pct),
                "max_spread_points": int(max_spread_points),
            },
        }
    return {
        "strategy": {
            "symbol_profiles_enabled": True,
            "symbol_profiles": profiles,
        }
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Suggest per-symbol profiles from symbol performance")
    parser.add_argument("--input", required=True, help="Path to symbol_performance.csv")
    parser.add_argument(
        "--output",
        default="config/profiles/symbol_profiles_suggested.yaml",
        help="Output yaml path",
    )
    args = parser.parse_args()

    in_path = Path(args.input)
    out_path = Path(args.output)
    df = pd.read_csv(in_path)
    data = build_profile(df)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
    print(f"Suggested profile written: {out_path}")
    print(f"Symbols: {len(data.get('strategy', {}).get('symbol_profiles', {}))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

