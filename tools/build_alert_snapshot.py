"""Build actionable alert snapshot from backtest report + alert rules."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

import yaml


def _load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        return {}
    return data


def _load_yaml(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        return {}
    return data


def _resolve_path(node: Dict[str, Any], path: str) -> Any:
    cur: Any = node
    for part in str(path).split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _to_float(v: Any) -> float:
    try:
        return float(v)
    except Exception:
        return 0.0


def _check(op: str, current: float, threshold: float) -> bool:
    if op == "<":
        return current < threshold
    if op == "<=":
        return current <= threshold
    if op == ">":
        return current > threshold
    if op == ">=":
        return current >= threshold
    if op == "==":
        return current == threshold
    return False


def build_alerts(report: Dict[str, Any], rules_cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    rules = (rules_cfg.get("dashboard_alerts", {}) or {}).get("rules", [])
    if not isinstance(rules, list):
        return []
    summary = report.get("summary", {}) if isinstance(report.get("summary"), dict) else report
    alerts: List[Dict[str, Any]] = []
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        metric = str(rule.get("metric", "") or "")
        op = str(rule.get("op", "") or "")
        threshold = _to_float(rule.get("value", 0))
        current_raw = _resolve_path(report, metric)
        if current_raw is None and metric in summary:
            current_raw = summary.get(metric)
        current = _to_float(current_raw)
        triggered = _check(op, current, threshold)
        alerts.append(
            {
                "id": str(rule.get("id", "RULE")),
                "triggered": bool(triggered),
                "severity": str(rule.get("severity", "medium")),
                "metric": metric,
                "current": current,
                "op": op,
                "threshold": threshold,
                "message": str(rule.get("message", "")),
                "runbook": str(rule.get("runbook", "")),
            }
        )
    return alerts


def render_md(alerts: List[Dict[str, Any]]) -> str:
    lines = [
        "# Alert Snapshot",
        "",
        "| ID | Severity | Triggered | Metric | Current | Rule | Runbook |",
        "|---|---|---|---|---:|---|---|",
    ]
    for a in alerts:
        lines.append(
            f"| {a['id']} | {a['severity']} | {a['triggered']} | {a['metric']} | "
            f"{a['current']:.6f} | {a['op']} {a['threshold']} | {a['runbook']} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build actionable alert snapshot")
    parser.add_argument("--report", required=True, help="Path to backtest_report.json")
    parser.add_argument(
        "--rules",
        default="config/profiles/dashboard_alert_rules.yaml",
        help="Path to alert rules yaml",
    )
    parser.add_argument("--out-dir", default="runtime/reports", help="Output directory")
    args = parser.parse_args()

    report = _load_json(Path(args.report))
    rules = _load_yaml(Path(args.rules))
    alerts = build_alerts(report, rules)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "dashboard_alert_snapshot.json"
    md_path = out_dir / "dashboard_alert_snapshot.md"
    json_path.write_text(json.dumps(alerts, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_md(alerts), encoding="utf-8")

    triggered = [a for a in alerts if a.get("triggered")]
    print(f"Alerts: {len(alerts)} | Triggered: {len(triggered)}")
    print(f"Snapshot JSON: {json_path}")
    print(f"Snapshot MD:   {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

