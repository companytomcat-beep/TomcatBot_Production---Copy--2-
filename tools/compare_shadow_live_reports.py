"""Compare shadow vs live reports and emit divergence diagnostics."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd


KEYS = [
    "profit_factor",
    "win_rate_pct",
    "total_trades",
    "net_profit",
    "max_drawdown_pct",
    "expectancy",
]


def _load_report(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        obj = json.load(f)
    if not isinstance(obj, dict):
        return {}
    summary = obj.get("summary", {})
    if isinstance(summary, dict) and summary:
        return summary
    return obj


def _f(node: Dict[str, Any], key: str) -> float:
    try:
        return float(node.get(key, 0.0) or 0.0)
    except Exception:
        return 0.0


def build_diff(shadow: Dict[str, Any], live: Dict[str, Any]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for k in KEYS:
        sv = _f(shadow, k)
        lv = _f(live, k)
        delta = lv - sv
        pct = (delta / abs(sv) * 100.0) if sv != 0 else 0.0
        rows.append(
            {
                "metric": k,
                "shadow": sv,
                "live": lv,
                "delta_live_minus_shadow": delta,
                "delta_pct_vs_shadow": pct,
            }
        )
    return pd.DataFrame(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare shadow and live reports")
    parser.add_argument("--shadow-report", required=True, help="Shadow backtest_report.json path")
    parser.add_argument("--live-report", required=True, help="Live backtest_report.json path")
    parser.add_argument("--out-dir", default="runtime/reports", help="Output directory")
    args = parser.parse_args()

    shadow = _load_report(Path(args.shadow_report))
    live = _load_report(Path(args.live_report))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    df = build_diff(shadow, live)
    csv_path = out_dir / "shadow_live_divergence.csv"
    json_path = out_dir / "shadow_live_divergence.json"
    df.to_csv(csv_path, index=False, encoding="utf-8")
    json_path.write_text(df.to_json(orient="records", force_ascii=False, indent=2), encoding="utf-8")

    print(f"Divergence CSV: {csv_path}")
    print(f"Divergence JSON: {json_path}")
    print(df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

