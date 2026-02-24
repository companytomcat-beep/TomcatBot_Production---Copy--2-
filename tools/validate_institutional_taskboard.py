from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
CONFIG = ROOT / "config" / "config.yaml"
CONFIG_LOADER = ROOT / "core" / "config_loader.py"
SIG_GEN = ROOT / "signal_layers" / "signal_generator.py"
BACKTEST = ROOT / "backtest" / "run_backtest.py"
OUT_JSON = DOCS / "institutional_100_validation_round1.json"
OUT_MD = DOCS / "institutional_100_validation_round1.md"


@dataclass
class CheckResult:
    task_id: str
    status: str
    evidence: List[str]


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def _exists(path: Path) -> bool:
    return path.exists()


def _contains(path: Path, pattern: str) -> bool:
    txt = _read(path)
    return re.search(pattern, txt, flags=re.MULTILINE) is not None


def _run_profile_smoke(profile_path: Path, run_id: str) -> Tuple[bool, Dict[str, object]]:
    cmd = [
        sys.executable,
        str(BACKTEST),
        "--days",
        "1",
        "--symbols",
        "EURUSD",
        "--config-path",
        str(profile_path),
        "--run-id",
        run_id,
        "--log-level",
        "WARNING",
    ]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=180,
            check=False,
        )
    except Exception as exc:
        return False, {"error": str(exc)}

    run_dir = ROOT / "backtest" / "output" / run_id
    report_path = run_dir / "backtest_report.json"
    if proc.returncode != 0 or not report_path.exists():
        return False, {
            "returncode": proc.returncode,
            "output_tail": "\n".join(proc.stdout.splitlines()[-40:]),
            "report_path": str(report_path),
        }

    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, {"error": f"report parse error: {exc}", "report_path": str(report_path)}

    summary = report.get("summary", {}) if isinstance(report, dict) else {}
    meta = report.get("run_metadata", {}) if isinstance(report, dict) else {}
    return True, {
        "run_id": run_id,
        "run_dir": str(run_dir),
        "report_path": str(report_path),
        "trades": int(summary.get("total_trades", 0) or 0),
        "net_profit": float(summary.get("net_profit", 0.0) or 0.0),
        "profit_factor": summary.get("profit_factor"),
        "config_path_meta": str(meta.get("config_path") or ""),
    }


def main() -> None:
    results: List[CheckResult] = []
    now_tag = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    def add(task_id: str, ok: bool, evidence: List[str]) -> None:
        results.append(CheckResult(task_id=task_id, status="PASS" if ok else "FAIL", evidence=evidence))

    # Track A
    add(
        "I100-A001",
        _exists(DOCS / "feature_activation_report.md"),
        [f"exists={_exists(DOCS / 'feature_activation_report.md')} docs/feature_activation_report.md"],
    )
    switches = [
        "time_filter_enabled",
        "volume_confirmation_scoring_enabled",
        "displacement_scoring_enabled",
        "divergence_scoring_enabled",
        "inducement_scoring_enabled",
        "fvg_confluence_enabled",
        "context_scoring_enabled",
        "sweep_freshness_enforced",
    ]
    add(
        "I100-A002",
        all(_contains(CONFIG_LOADER, rf"\b{k}\b") for k in switches),
        [f"switches={','.join(switches)} in core/config_loader.py"],
    )
    add(
        "I100-A003",
        all(_contains(CONFIG_LOADER, rf"\b{k}\b\s*:\s*bool\s*=\s*True") for k in switches),
        [f"safe defaults=true for new switches in core/config_loader.py"],
    )
    add(
        "I100-A004",
        _exists(ROOT / "tools" / "generate_feature_activation_report.py") and _exists(DOCS / "feature_activation_report.md"),
        [
            f"tool_exists={_exists(ROOT / 'tools' / 'generate_feature_activation_report.py')}",
            f"report_exists={_exists(DOCS / 'feature_activation_report.md')}",
        ],
    )

    profile_dir = ROOT / "config" / "profiles" / "institutional"
    profile_paths = {
        "strict": profile_dir / "institutional_strict.yaml",
        "balanced": profile_dir / "institutional_balanced.yaml",
        "aggressive": profile_dir / "institutional_aggressive.yaml",
    }
    smoke_metrics: Dict[str, Dict[str, object]] = {}
    smoke_ok = True
    for name, pp in profile_paths.items():
        run_id = f"VALID_{name.upper()}_{now_tag}"
        ok, meta = _run_profile_smoke(pp, run_id)
        smoke_metrics[name] = meta
        if not ok:
            smoke_ok = False
    cfg_path_ok = True
    for name, pp in profile_paths.items():
        m = smoke_metrics.get(name, {})
        meta_cfg = str(m.get("config_path_meta") or "")
        if os.path.abspath(meta_cfg) != os.path.abspath(str(pp)):
            cfg_path_ok = False
    add(
        "I100-A005",
        smoke_ok and cfg_path_ok,
        [f"smoke_ok={smoke_ok}", f"config_path_meta_ok={cfg_path_ok}", f"smoke_metrics={json.dumps(smoke_metrics, ensure_ascii=False)}"],
    )

    # Track B
    add(
        "I100-B001",
        _exists(DOCS / "feature_catalog_detailed.md") and _contains(DOCS / "feature_catalog_detailed.md", r"Workflow|\bروال\b"),
        ["docs/feature_catalog_detailed.md has workflow section"],
    )
    add(
        "I100-B002",
        _contains(SIG_GEN, r"SELL candidate path") and _exists(ROOT / "tests" / "test_sell_signal_generation.py"),
        ["signal_layers/signal_generator.py SELL path + tests/test_sell_signal_generation.py"],
    )
    add(
        "I100-B003",
        _exists(ROOT / "tests" / "test_mtf_trend_state.py")
        and _exists(ROOT / "tests" / "test_confirm_tf_gating.py")
        and _exists(ROOT / "tests" / "test_mtf_required_bars.py"),
        ["MTF causal/incremental tests exist"],
    )
    add(
        "I100-B004",
        _exists(ROOT / "tests" / "test_post_fill_reanchor.py")
        and _exists(ROOT / "tests" / "test_data_engine_post_fill_verify.py"),
        ["post-fill anchoring verification tests exist"],
    )
    add(
        "I100-B005",
        _exists(ROOT / "tests" / "test_backtest_execution_realism.py")
        and _exists(ROOT / "tests" / "test_backtest_collision_policy.py")
        and _exists(ROOT / "tests" / "test_collision_sensitivity.py"),
        ["backtest realism/collision tests exist"],
    )

    # Track C
    add("I100-C001", _exists(DOCS / "feature_activation_report.md"), ["feature activation report exists"])
    add("I100-C002", _exists(ROOT / "tools" / "generate_feature_activation_report.py"), ["activation report generator exists"])
    add(
        "I100-C003",
        all(_exists(p) for p in profile_paths.values()),
        [f"profile_files={json.dumps({k: str(v) for k, v in profile_paths.items()}, ensure_ascii=False)}"],
    )
    add(
        "I100-C004",
        _exists(DOCS / "institutional_profile_migration.md"),
        ["docs/institutional_profile_migration.md exists"],
    )

    # Track D
    add(
        "I100-D001",
        _exists(DOCS / "feature_catalog_detailed.md"),
        ["feature catalog exists (switch feasibility documented)"],
    )
    add("I100-D002", _contains(CONFIG_LOADER, r"\btime_filter_enabled\b"), ["time_filter_enabled in config_loader"])
    add(
        "I100-D003",
        _contains(CONFIG_LOADER, r"\bvolume_confirmation_scoring_enabled\b")
        and _contains(CONFIG_LOADER, r"\bdisplacement_scoring_enabled\b")
        and _contains(CONFIG_LOADER, r"\bdivergence_scoring_enabled\b"),
        ["volume/displacement/divergence scoring switches in config_loader"],
    )
    add(
        "I100-D004",
        _contains(CONFIG_LOADER, r"\binducement_scoring_enabled\b")
        and _contains(CONFIG_LOADER, r"\bfvg_confluence_enabled\b")
        and _contains(CONFIG_LOADER, r"\bcontext_scoring_enabled\b"),
        ["inducement/fvg/context switches in config_loader"],
    )
    add("I100-D005", _contains(CONFIG_LOADER, r"\bsweep_freshness_enforced\b"), ["sweep_freshness_enforced in config_loader"])
    add(
        "I100-D006",
        _contains(SIG_GEN, r"LAST_STRATEGY_GATE_DIAGNOSTICS.*time_filter_enabled")
        or _contains(SIG_GEN, r"'time_filter_enabled'"),
        ["signal diagnostics expose new switch states"],
    )

    # Track E
    add(
        "I100-E001",
        _contains(SIG_GEN, r"if score_below_threshold and local_score_gate_skip_when_context_available and bool\(context_scoring_enabled\)"),
        ["local-score soft-pass gated by context_scoring_enabled switch"],
    )
    add(
        "I100-E002",
        _contains(SIG_GEN, r"decision_min_idx=\(max\(0, len\(df\) - int\(sweep_signal_max_age\)\) if bool\(sweep_freshness_enforced\) else None\)"),
        ["sweep freshness gating is switchable"],
    )
    add(
        "I100-E003",
        _contains(SIG_GEN, r"if ctx is None and bool\(context_scoring_enabled\)"),
        ["context scoring decoupled by explicit switch"],
    )
    add(
        "I100-E004",
        _contains(BACKTEST, r"--config-path"),
        ["backtest accepts config-path for systematic tuning runs"],
    )
    add(
        "I100-E005",
        _exists(DOCS / "regression_layered_checklist.md"),
        ["layered regression checklist exists"],
    )

    total = len(results)
    passed = sum(1 for r in results if r.status == "PASS")
    failed = total - passed

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total": total,
        "passed": passed,
        "failed": failed,
        "results": [
            {"task_id": r.task_id, "status": r.status, "evidence": r.evidence}
            for r in results
        ],
        "smoke_metrics": smoke_metrics,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    lines: List[str] = []
    lines.append("# Institutional 100 Validation - Round 1")
    lines.append("")
    lines.append(f"- Generated at: `{payload['generated_at_utc']}`")
    lines.append(f"- Total IDs: `{total}`")
    lines.append(f"- Passed: `{passed}`")
    lines.append(f"- Failed: `{failed}`")
    lines.append("")
    lines.append("## PASS/FAIL by Task ID")
    lines.append("")
    for r in results:
        lines.append(f"- `{r.task_id}`: `{r.status}`")
        for ev in r.evidence:
            lines.append(f"  - {ev}")
    lines.append("")
    lines.append("## Smoke Metrics (Profiles)")
    lines.append("")
    for name, m in smoke_metrics.items():
        lines.append(f"- `{name}`: `{json.dumps(m, ensure_ascii=False)}`")

    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(str(OUT_MD))
    print(str(OUT_JSON))
    print(f"passed={passed} failed={failed}")


if __name__ == "__main__":
    main()

