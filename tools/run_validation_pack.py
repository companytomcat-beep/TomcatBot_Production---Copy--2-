"""Run multi-window statistical validation pack for real-money readiness.

Protocol:
- Windows: 7/14/30 days (configurable)
- Profiles: baseline vs candidate
- Gates: release + OOS/WF on each window
- Output: CSV + JSON + Markdown + deterministic GO/NO_GO decision
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import yaml

from tools import check_oos_walk_forward as oos_gate
from tools import release_gate_check as release_gate


@dataclass
class WindowResult:
    window_days: int
    baseline_run_id: str
    candidate_run_id: str
    baseline_report_path: str
    candidate_report_path: str
    baseline_release_pass: bool
    baseline_oos_pass: bool
    candidate_release_pass: bool
    candidate_oos_pass: bool
    baseline_metrics: Dict[str, float]
    candidate_metrics: Dict[str, float]
    delta_metrics: Dict[str, float]


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value or default)
    except (TypeError, ValueError):
        return float(default)


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value or default)
    except (TypeError, ValueError):
        return int(default)


def _summary_node(report: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(report, dict):
        return {}
    summary = report.get("summary")
    if isinstance(summary, dict):
        return summary
    return report


def _metrics_from_report(report: Dict[str, Any]) -> Dict[str, float]:
    summary = _summary_node(report)
    drawdown = report.get("drawdown", {}) if isinstance(report, dict) else {}
    return {
        "profit_factor": _safe_float(summary.get("profit_factor"), 0.0),
        "win_rate_pct": _safe_float(summary.get("win_rate_pct", summary.get("win_rate")), 0.0),
        "total_trades": float(_safe_int(summary.get("total_trades"), 0)),
        "max_drawdown_pct": _safe_float(
            drawdown.get("max_drawdown_pct", summary.get("max_drawdown_pct", report.get("max_drawdown_pct", 100.0))),
            100.0,
        ),
        "expectancy": _safe_float(summary.get("expectancy_per_trade", summary.get("expectancy")), 0.0),
        "net_profit": _safe_float(summary.get("net_profit"), 0.0),
    }


def _delta_metrics(candidate: Dict[str, float], baseline: Dict[str, float]) -> Dict[str, float]:
    keys = sorted(set(candidate.keys()) | set(baseline.keys()))
    return {k: _safe_float(candidate.get(k), 0.0) - _safe_float(baseline.get(k), 0.0) for k in keys}


def _run_backtest(
    *,
    days: int,
    symbols: str,
    config_path: str,
    run_id: str,
    log_level: str,
) -> None:
    cmd = [
        "python",
        "backtest/run_backtest.py",
        "--days",
        str(int(days)),
        "--symbols",
        str(symbols),
        "--config-path",
        str(config_path),
        "--run-id",
        str(run_id),
        "--log-level",
        str(log_level),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"backtest failed (run_id={run_id}, rc={proc.returncode})\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )


def _load_yaml(path: Path) -> Dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Invalid YAML root: {path}")
    return data


def _load_json(path: Path) -> Dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid JSON root: {path}")
    return data


def _evaluate_window(
    *,
    days: int,
    symbols: str,
    baseline_config: str,
    candidate_config: str,
    release_gate_cfg: Dict[str, Any],
    oos_gate_cfg: Dict[str, Any],
    run_prefix: str,
    log_level: str,
    skip_runs: bool,
    output_root: Path,
) -> WindowResult:
    baseline_run_id = f"{run_prefix}_baseline_{days}d"
    candidate_run_id = f"{run_prefix}_candidate_{days}d"
    baseline_report_path = output_root / baseline_run_id / "backtest_report.json"
    candidate_report_path = output_root / candidate_run_id / "backtest_report.json"

    if not skip_runs:
        _run_backtest(
            days=days,
            symbols=symbols,
            config_path=baseline_config,
            run_id=baseline_run_id,
            log_level=log_level,
        )
        _run_backtest(
            days=days,
            symbols=symbols,
            config_path=candidate_config,
            run_id=candidate_run_id,
            log_level=log_level,
        )

    if not baseline_report_path.exists():
        raise FileNotFoundError(f"Baseline report missing: {baseline_report_path}")
    if not candidate_report_path.exists():
        raise FileNotFoundError(f"Candidate report missing: {candidate_report_path}")

    baseline_report = _load_json(baseline_report_path)
    candidate_report = _load_json(candidate_report_path)
    baseline_metrics = _metrics_from_report(baseline_report)
    candidate_metrics = _metrics_from_report(candidate_report)
    deltas = _delta_metrics(candidate_metrics, baseline_metrics)

    baseline_release_ok, _ = release_gate.evaluate_gate(baseline_report, release_gate_cfg, baseline=None)
    baseline_oos_ok, _ = oos_gate.evaluate(baseline_report, oos_gate_cfg)
    candidate_release_ok, _ = release_gate.evaluate_gate(
        candidate_report, release_gate_cfg, baseline=baseline_report
    )
    candidate_oos_ok, _ = oos_gate.evaluate(candidate_report, oos_gate_cfg)

    return WindowResult(
        window_days=int(days),
        baseline_run_id=baseline_run_id,
        candidate_run_id=candidate_run_id,
        baseline_report_path=str(baseline_report_path),
        candidate_report_path=str(candidate_report_path),
        baseline_release_pass=bool(baseline_release_ok),
        baseline_oos_pass=bool(baseline_oos_ok),
        candidate_release_pass=bool(candidate_release_ok),
        candidate_oos_pass=bool(candidate_oos_ok),
        baseline_metrics=baseline_metrics,
        candidate_metrics=candidate_metrics,
        delta_metrics=deltas,
    )


def _decision_summary(
    rows: Sequence[WindowResult],
    *,
    min_pf_ratio: float,
    max_drawdown_ratio: float,
    min_trade_ratio: float,
) -> Dict[str, Any]:
    if not rows:
        return {
            "decision": "NO_GO",
            "reason": "NO_WINDOWS",
        }
    all_release = all(bool(r.candidate_release_pass) for r in rows)
    all_oos = all(bool(r.candidate_oos_pass) for r in rows)

    baseline_pf_mean = sum(_safe_float(r.baseline_metrics.get("profit_factor")) for r in rows) / float(len(rows))
    candidate_pf_mean = sum(_safe_float(r.candidate_metrics.get("profit_factor")) for r in rows) / float(len(rows))
    baseline_dd_mean = sum(_safe_float(r.baseline_metrics.get("max_drawdown_pct")) for r in rows) / float(len(rows))
    candidate_dd_mean = sum(_safe_float(r.candidate_metrics.get("max_drawdown_pct")) for r in rows) / float(len(rows))
    baseline_trades_sum = sum(_safe_float(r.baseline_metrics.get("total_trades")) for r in rows)
    candidate_trades_sum = sum(_safe_float(r.candidate_metrics.get("total_trades")) for r in rows)

    pf_ok = candidate_pf_mean >= (baseline_pf_mean * float(min_pf_ratio))
    dd_limit = baseline_dd_mean * float(max_drawdown_ratio)
    dd_ok = candidate_dd_mean <= dd_limit
    trade_ok = candidate_trades_sum >= (baseline_trades_sum * float(min_trade_ratio))

    go = bool(all_release and all_oos and pf_ok and dd_ok and trade_ok)
    return {
        "decision": "GO" if go else "NO_GO",
        "checks": {
            "all_candidate_release_pass": bool(all_release),
            "all_candidate_oos_pass": bool(all_oos),
            "pf_non_inferior": bool(pf_ok),
            "drawdown_non_inferior": bool(dd_ok),
            "trade_count_non_inferior": bool(trade_ok),
        },
        "aggregates": {
            "baseline_pf_mean": float(baseline_pf_mean),
            "candidate_pf_mean": float(candidate_pf_mean),
            "baseline_drawdown_mean": float(baseline_dd_mean),
            "candidate_drawdown_mean": float(candidate_dd_mean),
            "baseline_total_trades_sum": float(baseline_trades_sum),
            "candidate_total_trades_sum": float(candidate_trades_sum),
        },
        "thresholds": {
            "min_pf_ratio": float(min_pf_ratio),
            "max_drawdown_ratio": float(max_drawdown_ratio),
            "min_trade_ratio": float(min_trade_ratio),
        },
    }


def _write_csv(rows: Sequence[WindowResult], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cols = [
        "window_days",
        "baseline_run_id",
        "candidate_run_id",
        "baseline_release_pass",
        "baseline_oos_pass",
        "candidate_release_pass",
        "candidate_oos_pass",
        "baseline_profit_factor",
        "candidate_profit_factor",
        "delta_profit_factor",
        "baseline_win_rate_pct",
        "candidate_win_rate_pct",
        "delta_win_rate_pct",
        "baseline_total_trades",
        "candidate_total_trades",
        "delta_total_trades",
        "baseline_max_drawdown_pct",
        "candidate_max_drawdown_pct",
        "delta_max_drawdown_pct",
        "baseline_expectancy",
        "candidate_expectancy",
        "delta_expectancy",
        "baseline_net_profit",
        "candidate_net_profit",
        "delta_net_profit",
    ]
    with out_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            row = {
                "window_days": r.window_days,
                "baseline_run_id": r.baseline_run_id,
                "candidate_run_id": r.candidate_run_id,
                "baseline_release_pass": r.baseline_release_pass,
                "baseline_oos_pass": r.baseline_oos_pass,
                "candidate_release_pass": r.candidate_release_pass,
                "candidate_oos_pass": r.candidate_oos_pass,
                "baseline_profit_factor": r.baseline_metrics.get("profit_factor"),
                "candidate_profit_factor": r.candidate_metrics.get("profit_factor"),
                "delta_profit_factor": r.delta_metrics.get("profit_factor"),
                "baseline_win_rate_pct": r.baseline_metrics.get("win_rate_pct"),
                "candidate_win_rate_pct": r.candidate_metrics.get("win_rate_pct"),
                "delta_win_rate_pct": r.delta_metrics.get("win_rate_pct"),
                "baseline_total_trades": r.baseline_metrics.get("total_trades"),
                "candidate_total_trades": r.candidate_metrics.get("total_trades"),
                "delta_total_trades": r.delta_metrics.get("total_trades"),
                "baseline_max_drawdown_pct": r.baseline_metrics.get("max_drawdown_pct"),
                "candidate_max_drawdown_pct": r.candidate_metrics.get("max_drawdown_pct"),
                "delta_max_drawdown_pct": r.delta_metrics.get("max_drawdown_pct"),
                "baseline_expectancy": r.baseline_metrics.get("expectancy"),
                "candidate_expectancy": r.candidate_metrics.get("expectancy"),
                "delta_expectancy": r.delta_metrics.get("expectancy"),
                "baseline_net_profit": r.baseline_metrics.get("net_profit"),
                "candidate_net_profit": r.candidate_metrics.get("net_profit"),
                "delta_net_profit": r.delta_metrics.get("net_profit"),
            }
            w.writerow(row)


def _write_md(
    *,
    rows: Sequence[WindowResult],
    decision: Dict[str, Any],
    out_path: Path,
    baseline_config: str,
    candidate_config: str,
    symbols: str,
) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines: List[str] = []
    lines.append("# گزارش بسته اعتبارسنجی آماری")
    lines.append("")
    lines.append(f"- baseline config: `{baseline_config}`")
    lines.append(f"- candidate config: `{candidate_config}`")
    lines.append(f"- symbols: `{symbols}`")
    lines.append("")
    lines.append("## جمع‌بندی تصمیم")
    lines.append("")
    lines.append(f"- تصمیم نهایی: **{decision.get('decision', 'NO_GO')}**")
    checks = decision.get("checks", {}) if isinstance(decision, dict) else {}
    for k, v in checks.items():
        lines.append(f"- {k}: `{bool(v)}`")
    lines.append("")
    lines.append("## نتایج هر بازه")
    lines.append("")
    lines.append("| window | cand_release | cand_oos | PF(base/cand) | DD(base/cand) | trades(base/cand) |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for r in rows:
        lines.append(
            f"| {r.window_days}d | {int(r.candidate_release_pass)} | {int(r.candidate_oos_pass)} | "
            f"{r.baseline_metrics.get('profit_factor', 0):.3f}/{r.candidate_metrics.get('profit_factor', 0):.3f} | "
            f"{r.baseline_metrics.get('max_drawdown_pct', 0):.2f}/{r.candidate_metrics.get('max_drawdown_pct', 0):.2f} | "
            f"{int(r.baseline_metrics.get('total_trades', 0))}/{int(r.candidate_metrics.get('total_trades', 0))} |"
        )
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run statistical validation pack (7/14/30 + OOS/WF + GO/NO_GO).")
    parser.add_argument("--candidate-config", required=True, help="Candidate config YAML path")
    parser.add_argument("--baseline-config", default="config/profiles/blueprint_tune_control.yaml")
    parser.add_argument("--symbols", default="EURUSD,GBPUSD,USDJPY")
    parser.add_argument("--windows", default="7,14,30", help="Comma-separated day windows")
    parser.add_argument("--run-prefix", default="validation_pack")
    parser.add_argument("--log-level", default="WARNING")
    parser.add_argument("--skip-runs", action="store_true", help="Use existing run folders only")
    parser.add_argument("--output-root", default="backtest/output")
    parser.add_argument("--report-dir", default="runtime/reports")
    parser.add_argument("--release-gate-config", default="config/profiles/release_gate.yaml")
    parser.add_argument("--oos-gate-config", default="config/profiles/oos_gate.yaml")
    parser.add_argument("--min-pf-ratio", type=float, default=0.95)
    parser.add_argument("--max-drawdown-ratio", type=float, default=1.10)
    parser.add_argument("--min-trade-ratio", type=float, default=0.80)
    parser.add_argument("--update-readiness", action="store_true", help="Auto-refresh readiness scoreboard snapshot")
    args = parser.parse_args()

    windows = [int(x.strip()) for x in str(args.windows).split(",") if x.strip()]
    if not windows:
        raise ValueError("No windows provided")

    output_root = Path(args.output_root).resolve()
    report_dir = Path(args.report_dir).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    release_cfg = _load_yaml(Path(args.release_gate_config))
    oos_cfg = _load_yaml(Path(args.oos_gate_config))

    rows: List[WindowResult] = []
    for w in windows:
        rows.append(
            _evaluate_window(
                days=int(w),
                symbols=str(args.symbols),
                baseline_config=str(args.baseline_config),
                candidate_config=str(args.candidate_config),
                release_gate_cfg=release_cfg,
                oos_gate_cfg=oos_cfg,
                run_prefix=str(args.run_prefix),
                log_level=str(args.log_level),
                skip_runs=bool(args.skip_runs),
                output_root=output_root,
            )
        )

    decision = _decision_summary(
        rows,
        min_pf_ratio=float(args.min_pf_ratio),
        max_drawdown_ratio=float(args.max_drawdown_ratio),
        min_trade_ratio=float(args.min_trade_ratio),
    )

    csv_path = report_dir / f"{args.run_prefix}_summary.csv"
    json_path = report_dir / f"{args.run_prefix}_decision.json"
    md_path = report_dir / f"{args.run_prefix}_report.md"

    _write_csv(rows, csv_path)
    payload = {
        "run_prefix": str(args.run_prefix),
        "windows": [int(x.window_days) for x in rows],
        "symbols": str(args.symbols),
        "baseline_config": str(args.baseline_config),
        "candidate_config": str(args.candidate_config),
        "rows": [
            {
                "window_days": r.window_days,
                "baseline_run_id": r.baseline_run_id,
                "candidate_run_id": r.candidate_run_id,
                "baseline_report_path": r.baseline_report_path,
                "candidate_report_path": r.candidate_report_path,
                "baseline_release_pass": r.baseline_release_pass,
                "baseline_oos_pass": r.baseline_oos_pass,
                "candidate_release_pass": r.candidate_release_pass,
                "candidate_oos_pass": r.candidate_oos_pass,
                "baseline_metrics": r.baseline_metrics,
                "candidate_metrics": r.candidate_metrics,
                "delta_metrics": r.delta_metrics,
            }
            for r in rows
        ],
        "decision": decision,
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_md(
        rows=rows,
        decision=decision,
        out_path=md_path,
        baseline_config=str(args.baseline_config),
        candidate_config=str(args.candidate_config),
        symbols=str(args.symbols),
    )

    if bool(args.update_readiness):
        cmd = [
            sys.executable or "python",
            "-m",
            "tools.update_readiness_score",
            "--report-dir",
            str(report_dir),
            "--validation-decision",
            str(json_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            print(f"[WARN] readiness update failed rc={proc.returncode} err={proc.stderr.strip()}")
        else:
            out_msg = (proc.stdout or "").strip()
            if out_msg:
                print(out_msg)

    print(f"summary_csv={csv_path}")
    print(f"decision_json={json_path}")
    print(f"report_md={md_path}")
    print(f"decision={decision.get('decision', 'NO_GO')}")
    return 0 if str(decision.get("decision", "NO_GO")).upper() == "GO" else 2


if __name__ == "__main__":
    raise SystemExit(main())
