"""Build real-money readiness scoreboard snapshot from latest reports.

This tool is intentionally lightweight:
- no backtest execution
- reads existing report artifacts
- writes machine-readable readiness snapshot JSON
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import config_loader


def _clamp01(x: float) -> float:
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return float(x)


def _safe_float(v: Any, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return float(default)


def _read_json(path: Path) -> Dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid JSON root in {path}")
    return data


def _read_yaml(path: Path) -> Dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Invalid YAML root in {path}")
    return data


def _read_csv(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _find_latest(report_dir: Path, pattern: str) -> Optional[Path]:
    candidates = sorted(report_dir.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0] if candidates else None


def _validation_component(payload: Dict[str, Any], weight: float) -> Dict[str, Any]:
    decision = payload.get("decision", {}) if isinstance(payload, dict) else {}
    checks = decision.get("checks", {}) if isinstance(decision, dict) else {}
    if not isinstance(checks, dict) or not checks:
        passed = 1 if str(decision.get("decision", "NO_GO")).upper() == "GO" else 0
        total = 1
    else:
        passed = sum(1 for _, ok in checks.items() if bool(ok))
        total = len(checks)
    ratio = (float(passed) / float(total)) if total > 0 else 0.0
    score = float(weight) * float(ratio)
    return {
        "name": "validation_pack",
        "weight": float(weight),
        "score": float(round(score, 4)),
        "max_score": float(weight),
        "passed_checks": int(passed),
        "total_checks": int(total),
        "decision": str(decision.get("decision", "NO_GO")),
        "details": {
            "checks": checks if isinstance(checks, dict) else {},
            "aggregates": decision.get("aggregates", {}) if isinstance(decision, dict) else {},
        },
    }


def _cost_component(rows: List[Dict[str, Any]], weight: float) -> Dict[str, Any]:
    delta_row = None
    for r in rows:
        if str(r.get("mode", "")).strip().lower() == "delta_cal_minus_zero":
            delta_row = r
            break
    if not delta_row:
        return {
            "name": "execution_cost_resilience",
            "weight": float(weight),
            "score": 0.0,
            "max_score": float(weight),
            "reason": "MISSING_COST_DELTA_ROW",
        }

    delta_pf = _safe_float(delta_row.get("profit_factor"), 0.0)
    delta_expectancy = _safe_float(delta_row.get("expectancy"), 0.0)
    delta_dd = _safe_float(delta_row.get("max_drawdown_pct"), 0.0)
    delta_net = _safe_float(delta_row.get("net_profit"), 0.0)

    # Lower drops and lower drawdown increase are better.
    pf_drop = max(0.0, -delta_pf)
    exp_drop = max(0.0, -delta_expectancy)
    dd_rise = max(0.0, delta_dd)
    net_drop = max(0.0, -delta_net)

    pf_score = _clamp01(1.0 - (pf_drop / 0.40))
    exp_score = _clamp01(1.0 - (exp_drop / 2.50))
    dd_score = _clamp01(1.0 - (dd_rise / 2.00))
    net_score = _clamp01(1.0 - (net_drop / 50.00))

    ratio = (0.35 * pf_score) + (0.35 * exp_score) + (0.20 * dd_score) + (0.10 * net_score)
    score = float(weight) * float(ratio)
    return {
        "name": "execution_cost_resilience",
        "weight": float(weight),
        "score": float(round(score, 4)),
        "max_score": float(weight),
        "details": {
            "delta_profit_factor": float(delta_pf),
            "delta_expectancy": float(delta_expectancy),
            "delta_max_drawdown_pct": float(delta_dd),
            "delta_net_profit": float(delta_net),
            "sub_scores": {
                "profit_factor_drop_score": float(round(pf_score, 4)),
                "expectancy_drop_score": float(round(exp_score, 4)),
                "drawdown_rise_score": float(round(dd_score, 4)),
                "net_profit_drop_score": float(round(net_score, 4)),
            },
        },
    }


def _execution_component(rows: List[Dict[str, Any]], weight: float) -> Dict[str, Any]:
    if not rows:
        return {
            "name": "execution_integrity",
            "weight": float(weight),
            "score": 0.0,
            "max_score": float(weight),
            "reason": "MISSING_EXECUTION_AUDIT_ROWS",
        }

    # choose latest run_id by max timestamp in file
    latest_ts = None
    latest_run_id = ""
    for r in rows:
        ts = str(r.get("timestamp", "") or "")
        run_id = str(r.get("run_id", "") or "")
        if not ts:
            continue
        if latest_ts is None or ts > latest_ts:
            latest_ts = ts
            latest_run_id = run_id

    if latest_run_id:
        selected = [r for r in rows if str(r.get("run_id", "") or "") == latest_run_id]
    else:
        selected = list(rows)

    n = len(selected)
    if n <= 0:
        return {
            "name": "execution_integrity",
            "weight": float(weight),
            "score": 0.0,
            "max_score": float(weight),
            "reason": "EMPTY_SELECTED_AUDIT_ROWS",
        }

    reanchor_count = 0
    wrong_side_count = 0
    risk_err_sum = 0.0
    risk_err_n = 0

    for r in selected:
        if str(r.get("post_fill_reanchor_applied", "")).strip().lower() == "true":
            reanchor_count += 1
        reason_codes = str(r.get("reason_codes", "") or "").upper()
        if ("WRONG_SIDE" in reason_codes) or ("INVALID_LEVELS" in reason_codes):
            wrong_side_count += 1
        expected = _safe_float(r.get("risk_amount_expected"), 0.0)
        actual = _safe_float(r.get("risk_amount_actual"), 0.0)
        if expected > 0:
            risk_err_sum += abs(actual - expected) / expected
            risk_err_n += 1

    reanchor_rate = float(reanchor_count) / float(n)
    wrong_side_rate = float(wrong_side_count) / float(n)
    risk_err_mean = (risk_err_sum / float(risk_err_n)) if risk_err_n > 0 else 1.0

    risk_score = _clamp01(1.0 - (risk_err_mean / 0.50))
    wrong_side_score = _clamp01(1.0 - (wrong_side_rate / 0.05))
    reanchor_score = 1.0 if reanchor_rate >= 0.50 else (0.70 if reanchor_rate > 0 else 0.40)

    ratio = (0.50 * risk_score) + (0.40 * wrong_side_score) + (0.10 * reanchor_score)
    score = float(weight) * float(ratio)

    return {
        "name": "execution_integrity",
        "weight": float(weight),
        "score": float(round(score, 4)),
        "max_score": float(weight),
        "details": {
            "selected_run_id": latest_run_id,
            "rows_used": int(n),
            "reanchor_rate": float(round(reanchor_rate, 4)),
            "wrong_side_rate": float(round(wrong_side_rate, 4)),
            "risk_error_mean": float(round(risk_err_mean, 4)),
            "sub_scores": {
                "risk_accuracy_score": float(round(risk_score, 4)),
                "wrong_side_score": float(round(wrong_side_score, 4)),
                "reanchor_coverage_score": float(round(reanchor_score, 4)),
            },
        },
    }


def _config_component(cfg: Dict[str, Any], weight: float) -> Dict[str, Any]:
    contract = config_loader.resolve_config_contracts(cfg if isinstance(cfg, dict) else {})
    warnings = contract.get("warnings", []) if isinstance(contract.get("warnings"), list) else []
    critical_codes = {
        "SCORING_V2_PRODUCTION_IGNORED_WHEN_SELECTION_DISABLED",
        "SELL_ONLY_DIRECTION_WITH_SELL_DISABLED",
        "SELL_ENABLED_BUT_DIRECTION_MODE_BUY_ONLY",
    }
    critical_count = sum(1 for w in warnings if str(w) in critical_codes)

    base = float(weight)
    score = base - (3.0 * float(len(warnings))) - (4.0 * float(critical_count))
    if score < 0:
        score = 0.0

    return {
        "name": "config_governance",
        "weight": float(weight),
        "score": float(round(score, 4)),
        "max_score": float(weight),
        "details": {
            "warning_count": int(len(warnings)),
            "critical_warning_count": int(critical_count),
            "warnings": list(warnings),
            "strategy_mode": contract.get("strategy_mode"),
        },
    }


def _band(score: float) -> Dict[str, Any]:
    s = float(score)
    if s >= 100.0:
        return {"code": "READINESS_100", "label": "READY_REAL_MONEY"}
    if s >= 85.0:
        return {"code": "READINESS_85", "label": "DEMO_PROMOTION_CANDIDATE"}
    if s >= 70.0:
        return {"code": "READINESS_70", "label": "SHADOW_OR_EXTENDED_DEMO"}
    return {"code": "READINESS_LT_70", "label": "NOT_READY"}


def build_readiness_snapshot(
    *,
    validation_payload: Dict[str, Any],
    cost_rows: List[Dict[str, Any]],
    execution_rows: List[Dict[str, Any]],
    cfg_payload: Dict[str, Any],
    sources: Dict[str, str],
) -> Dict[str, Any]:
    weights = {
        "validation_pack": 40.0,
        "execution_cost_resilience": 20.0,
        "execution_integrity": 20.0,
        "config_governance": 20.0,
    }

    c_validation = _validation_component(validation_payload, weights["validation_pack"])
    c_cost = _cost_component(cost_rows, weights["execution_cost_resilience"])
    c_exec = _execution_component(execution_rows, weights["execution_integrity"])
    c_cfg = _config_component(cfg_payload, weights["config_governance"])
    components = [c_validation, c_cost, c_exec, c_cfg]
    total_score = sum(float(c.get("score", 0.0) or 0.0) for c in components)

    decision = (
        validation_payload.get("decision", {}) if isinstance(validation_payload, dict) else {}
    )
    decision_checks = decision.get("checks", {}) if isinstance(decision, dict) else {}
    validation_go = str(decision.get("decision", "NO_GO")).upper() == "GO"
    cost_ok = float(c_cost.get("score", 0.0) or 0.0) >= 12.0
    critical_warnings = int(c_cfg.get("details", {}).get("critical_warning_count", 0) or 0)
    config_ok = critical_warnings == 0
    governance_checks = {
        "validation_decision_go": bool(validation_go),
        "cost_resilience_min_score_12": bool(cost_ok),
        "no_critical_config_warnings": bool(config_ok),
        "readiness_score_min_85": bool(total_score >= 85.0),
    }
    governance_decision = (
        "GO_DEMO_PROMOTION"
        if all(governance_checks.values())
        else "NO_GO"
    )

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "threshold_bands": {
            "70": "SHADOW_OR_EXTENDED_DEMO",
            "85": "DEMO_PROMOTION_CANDIDATE",
            "100": "READY_REAL_MONEY",
        },
        "weights": dict(weights),
        "score_total_0_100": float(round(total_score, 4)),
        "band": _band(total_score),
        "components": components,
        "governance": {
            "decision": governance_decision,
            "checks": governance_checks,
            "validation_checks": decision_checks if isinstance(decision_checks, dict) else {},
        },
        "sources": dict(sources),
    }
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Update readiness score snapshot from latest reports.")
    parser.add_argument("--report-dir", default="runtime/reports")
    parser.add_argument("--validation-decision", default="")
    parser.add_argument("--cost-delta", default="")
    parser.add_argument("--execution-audit", default="runtime/reports/execution_audit_digest_latest.csv")
    parser.add_argument("--config-path", default="config/config.yaml")
    parser.add_argument("--output", default="runtime/reports/readiness_score_latest.json")
    args = parser.parse_args()

    report_dir = Path(args.report_dir).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    out_path = Path(args.output).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    validation_path = Path(args.validation_decision).resolve() if str(args.validation_decision).strip() else None
    if validation_path is None:
        validation_path = _find_latest(report_dir, "*_decision.json")
    if validation_path is None or (not validation_path.exists()):
        raise FileNotFoundError("Validation decision JSON not found.")

    cost_path = Path(args.cost_delta).resolve() if str(args.cost_delta).strip() else None
    if cost_path is None:
        cost_path = _find_latest(report_dir, "*cost_delta*.csv")
    if cost_path is None or (not cost_path.exists()):
        raise FileNotFoundError("Cost delta CSV not found.")

    audit_path = Path(args.execution_audit).resolve()
    if not audit_path.exists():
        raise FileNotFoundError(f"Execution audit CSV not found: {audit_path}")

    cfg_path = Path(args.config_path).resolve()
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config file not found: {cfg_path}")

    validation_payload = _read_json(validation_path)
    cost_rows = _read_csv(cost_path)
    execution_rows = _read_csv(audit_path)
    cfg_payload = _read_yaml(cfg_path)

    snapshot = build_readiness_snapshot(
        validation_payload=validation_payload,
        cost_rows=cost_rows,
        execution_rows=execution_rows,
        cfg_payload=cfg_payload,
        sources={
            "validation_decision": str(validation_path),
            "cost_delta": str(cost_path),
            "execution_audit": str(audit_path),
            "config": str(cfg_path),
        },
    )
    out_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"readiness_score={snapshot.get('score_total_0_100')}")
    print(f"band={snapshot.get('band', {}).get('label')}")
    print(f"governance_decision={snapshot.get('governance', {}).get('decision')}")
    print(f"output={out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
