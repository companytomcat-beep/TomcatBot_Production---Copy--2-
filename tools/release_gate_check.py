"""Release gate checker for backtest reports.

Reads backtest_report.json and validates against configured thresholds.
Returns exit code 0 for PASS and 2 for FAIL.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, Tuple

import yaml

_PF_INF_PROXY = 1_000_000_000.0


def _load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid JSON root in {path}")
    return data


def _load_yaml(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Invalid YAML root in {path}")
    return data


def _f(report: Dict[str, Any], key: str, default: float = 0.0) -> float:
    try:
        return float(report.get(key, default) or default)
    except Exception:
        return float(default)


def _i(report: Dict[str, Any], key: str, default: int = 0) -> int:
    try:
        return int(report.get(key, default) or default)
    except Exception:
        return int(default)


def _summary_node(report: Dict[str, Any]) -> Dict[str, Any]:
    summary = report.get("summary") if isinstance(report, dict) else None
    if isinstance(summary, dict):
        return summary
    return report if isinstance(report, dict) else {}


def _profit_factor(node: Dict[str, Any]) -> float:
    pf = node.get("profit_factor") if isinstance(node, dict) else None
    if pf is not None:
        return _f(node, "profit_factor", 0.0)
    gross_profit = _f(node, "gross_profit", 0.0)
    gross_loss = _f(node, "gross_loss", 0.0)
    if gross_profit > 0.0 and abs(gross_loss) <= 1e-12:
        return float(_PF_INF_PROXY)
    return 0.0


def _drawdown_pct(report: Dict[str, Any]) -> float:
    dd_direct = report.get("max_drawdown_pct") if isinstance(report, dict) else None
    if dd_direct is not None:
        return _f(report, "max_drawdown_pct", 100.0)
    drawdown = report.get("drawdown") if isinstance(report, dict) else None
    if isinstance(drawdown, dict):
        if drawdown.get("max_drawdown_pct") is not None:
            return _f(drawdown, "max_drawdown_pct", 100.0)
    summary = _summary_node(report)
    if summary.get("max_drawdown_pct") is not None:
        return _f(summary, "max_drawdown_pct", 100.0)
    return 100.0


def _expectancy(summary: Dict[str, Any]) -> float:
    if summary.get("expectancy_per_trade") is not None:
        return _f(summary, "expectancy_per_trade", 0.0)
    if summary.get("expectancy") is not None:
        return _f(summary, "expectancy", 0.0)
    return 0.0


def evaluate_gate(
    report: Dict[str, Any],
    gate_cfg: Dict[str, Any],
    baseline: Dict[str, Any] | None = None,
) -> Tuple[bool, Dict[str, Any]]:
    node = gate_cfg.get("release_gate", {}) if isinstance(gate_cfg, dict) else {}
    if not isinstance(node, dict):
        node = {}
    th = node.get("thresholds", {}) if isinstance(node.get("thresholds"), dict) else {}
    cmp_cfg = node.get("baseline_compare", {}) if isinstance(node.get("baseline_compare"), dict) else {}

    summary = _summary_node(report)
    pf = _profit_factor(summary)
    wr = _f(summary, "win_rate_pct", _f(summary, "win_rate", 0.0))
    trades = _i(summary, "total_trades", 0)
    dd = _drawdown_pct(report)
    expectancy = _expectancy(summary)

    checks = {
        "profit_factor": pf >= float(th.get("min_profit_factor", 1.2)),
        "win_rate_pct": wr >= float(th.get("min_win_rate_pct", 40.0)),
        "total_trades": trades >= int(th.get("min_total_trades", 20)),
        "max_drawdown_pct": dd <= float(th.get("max_drawdown_pct", 12.0)),
        "expectancy": expectancy >= float(th.get("min_expectancy", 0.0)),
    }

    messages = []
    for k, ok in checks.items():
        if not ok:
            messages.append(f"threshold_fail:{k}")

    cmp_enabled = bool(cmp_cfg.get("enabled", False))
    if cmp_enabled and isinstance(baseline, dict):
        base_summary = _summary_node(baseline)
        base_pf = _profit_factor(base_summary)
        base_wr = _f(base_summary, "win_rate_pct", _f(base_summary, "win_rate", wr))
        max_pf_drop_pct = float(cmp_cfg.get("max_pf_drop_pct", 10.0))
        max_wr_drop_pct = float(cmp_cfg.get("max_win_rate_drop_pct", 8.0))

        pf_drop_pct = ((base_pf - pf) / base_pf * 100.0) if base_pf > 0 else 0.0
        wr_drop_pct = ((base_wr - wr) / base_wr * 100.0) if base_wr > 0 else 0.0

        if pf_drop_pct > max_pf_drop_pct:
            checks["baseline_pf_drop"] = False
            messages.append("baseline_fail:profit_factor_drop")
        else:
            checks["baseline_pf_drop"] = True

        if wr_drop_pct > max_wr_drop_pct:
            checks["baseline_win_rate_drop"] = False
            messages.append("baseline_fail:win_rate_drop")
        else:
            checks["baseline_win_rate_drop"] = True
    else:
        checks["baseline_compare_skipped"] = True

    passed = all(bool(v) for v in checks.values())
    diag = {
        "passed": bool(passed),
        "checks": checks,
        "metrics": {
            "profit_factor": pf,
            "win_rate_pct": wr,
            "total_trades": trades,
            "max_drawdown_pct": dd,
            "expectancy": expectancy,
        },
        "messages": messages,
    }
    return bool(passed), diag


def main() -> int:
    parser = argparse.ArgumentParser(description="Release gate check for backtest reports")
    parser.add_argument("--report", required=True, help="Path to backtest_report.json")
    parser.add_argument(
        "--gate-config",
        default="config/profiles/release_gate.yaml",
        help="Path to release gate yaml",
    )
    parser.add_argument("--baseline-report", default="", help="Optional baseline backtest_report.json")
    args = parser.parse_args()

    report = _load_json(Path(args.report))
    gate_cfg = _load_yaml(Path(args.gate_config))
    baseline = _load_json(Path(args.baseline_report)) if args.baseline_report else None

    ok, diag = evaluate_gate(report, gate_cfg, baseline=baseline)
    print(json.dumps(diag, ensure_ascii=False, indent=2))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
