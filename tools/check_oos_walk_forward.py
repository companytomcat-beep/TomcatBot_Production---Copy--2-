"""Check out-of-sample and walk-forward quality from backtest report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, Tuple

import yaml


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


def _f(node: Dict[str, Any], key: str, default: float = 0.0) -> float:
    try:
        return float(node.get(key, default) or default)
    except Exception:
        return float(default)


def _i(node: Dict[str, Any], key: str, default: int = 0) -> int:
    try:
        return int(node.get(key, default) or default)
    except Exception:
        return int(default)


def evaluate(report: Dict[str, Any], gate_cfg: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
    gate = gate_cfg.get("oos_gate", {}) if isinstance(gate_cfg, dict) else {}
    req = gate.get("required", {}) if isinstance(gate.get("required"), dict) else {}
    th = gate.get("thresholds", {}) if isinstance(gate.get("thresholds"), dict) else {}

    tv = report.get("temporal_validation", {}) if isinstance(report.get("temporal_validation"), dict) else {}
    oos = tv.get("oos", {}) if isinstance(tv.get("oos"), dict) else {}
    wf = tv.get("walk_forward", {}) if isinstance(tv.get("walk_forward"), dict) else {}
    oos_stats = oos.get("out_of_sample", {}) if isinstance(oos.get("out_of_sample"), dict) else {}
    wf_summary = wf.get("summary", {}) if isinstance(wf.get("summary"), dict) else {}

    checks = {
        "oos_enabled": bool(oos.get("enabled", False)) == bool(req.get("oos_enabled", True)),
        "walk_forward_enabled": bool(wf.get("enabled", False)) == bool(req.get("walk_forward_enabled", True)),
        "min_walk_forward_folds": _i(wf_summary, "fold_count", 0) >= int(req.get("min_walk_forward_folds", 4)),
        "min_oos_trades": _i(oos_stats, "total_trades", 0) >= int(req.get("min_oos_trades", 10)),
        "min_oos_profit_factor": _f(oos_stats, "profit_factor", 0.0) >= float(th.get("min_oos_profit_factor", 1.0)),
        "min_oos_win_rate_pct": _f(oos_stats, "win_rate_pct", 0.0) >= float(th.get("min_oos_win_rate_pct", 35.0)),
        "min_walk_forward_mean_test_pf": _f(wf_summary, "mean_test_profit_factor", 0.0)
        >= float(th.get("min_walk_forward_mean_test_pf", 1.0)),
        "max_walk_forward_negative_expectancy": _f(wf_summary, "mean_test_expectancy", -999.0)
        >= float(th.get("max_walk_forward_negative_expectancy", -0.05)),
    }

    messages = [f"oos_fail:{k}" for k, ok in checks.items() if not ok]
    passed = all(bool(v) for v in checks.values())
    diag = {
        "passed": bool(passed),
        "checks": checks,
        "metrics": {
            "oos_profit_factor": _f(oos_stats, "profit_factor", 0.0),
            "oos_win_rate_pct": _f(oos_stats, "win_rate_pct", 0.0),
            "oos_total_trades": _i(oos_stats, "total_trades", 0),
            "wf_fold_count": _i(wf_summary, "fold_count", 0),
            "wf_mean_test_pf": _f(wf_summary, "mean_test_profit_factor", 0.0),
            "wf_mean_test_expectancy": _f(wf_summary, "mean_test_expectancy", 0.0),
        },
        "messages": messages,
    }
    return bool(passed), diag


def main() -> int:
    parser = argparse.ArgumentParser(description="Out-of-sample + walk-forward gate check")
    parser.add_argument("--report", required=True, help="Path to backtest_report.json")
    parser.add_argument(
        "--gate-config",
        default="config/profiles/oos_gate.yaml",
        help="Path to oos gate yaml",
    )
    args = parser.parse_args()

    report = _load_json(Path(args.report))
    gate_cfg = _load_yaml(Path(args.gate_config))
    ok, diag = evaluate(report, gate_cfg)
    print(json.dumps(diag, ensure_ascii=False, indent=2))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())

