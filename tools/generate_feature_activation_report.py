from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

import yaml


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "config.yaml"
BACKTEST_OUTPUT_DIR = ROOT / "backtest" / "output"
OUT_PATH = ROOT / "docs" / "feature_activation_report.md"


def _iter_bool_paths(obj: Any, prefix: str = "") -> Iterable[Tuple[str, bool]]:
    if isinstance(obj, dict):
        for k, v in obj.items():
            np = f"{prefix}.{k}" if prefix else str(k)
            yield from _iter_bool_paths(v, np)
        return
    if isinstance(obj, bool):
        yield prefix, obj


def _safe_int(v: Any) -> int:
    try:
        return int(v)
    except Exception:
        return 0


def _load_recent_reports(days: int = 4) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if not BACKTEST_OUTPUT_DIR.exists():
        return out
    cutoff = datetime.now() - timedelta(days=max(1, int(days)))
    for rp in BACKTEST_OUTPUT_DIR.glob("*/backtest_report.json"):
        try:
            if datetime.fromtimestamp(rp.stat().st_mtime) < cutoff:
                continue
            obj = json.loads(rp.read_text(encoding="utf-8"))
            if isinstance(obj, dict):
                out.append(obj)
        except Exception:
            continue
    return out


def _counter_sum(reports: List[Dict[str, Any]], key: str) -> int:
    total = 0
    for r in reports:
        rt = r.get("runtime_flow_stats", {}) if isinstance(r.get("runtime_flow_stats"), dict) else {}
        total += _safe_int(rt.get(key, 0))
    return total


def _hist_sum(reports: List[Dict[str, Any]], key: str) -> Counter:
    c = Counter()
    for r in reports:
        rt = r.get("runtime_flow_stats", {}) if isinstance(r.get("runtime_flow_stats"), dict) else {}
        h = rt.get(key, {}) if isinstance(rt.get(key), dict) else {}
        for hk, hv in h.items():
            c[str(hk)] += _safe_int(hv)
    return c


def main() -> None:
    cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
    bool_paths = list(_iter_bool_paths(cfg))
    true_count = sum(1 for _, v in bool_paths if v)
    false_count = sum(1 for _, v in bool_paths if not v)
    total = len(bool_paths)
    pct_true = (100.0 * true_count / total) if total else 0.0

    reports = _load_recent_reports(days=4)
    signals = _counter_sum(reports, "signals_generated")
    executed = _counter_sum(reports, "orders_executed")
    dedup = _counter_sum(reports, "duplicate_signal_blocks_dedup")
    invalid = _counter_sum(reports, "orders_skipped_invalid_levels")
    risk_skip = _counter_sum(reports, "orders_skipped_risk_calc")

    spread_reasons = _hist_sum(reports, "invalid_levels_reasons")
    sweep_reasons = _hist_sum(reports, "sweep_candidates_rejected_reason")
    regime_reasons = _hist_sum(reports, "regime_gate_reasons")

    exec_rate = (100.0 * executed / signals) if signals else 0.0

    lines: List[str] = []
    lines.append("# Feature Activation Report")
    lines.append("")
    lines.append(f"- Generated at: `{datetime.now(timezone.utc).isoformat()}`")
    lines.append(f"- Source config: `{CONFIG_PATH}`")
    lines.append("")
    lines.append("## Toggle Coverage")
    lines.append("")
    lines.append(f"- Total boolean switches: `{total}`")
    lines.append(f"- Enabled (`true`): `{true_count}`")
    lines.append(f"- Disabled (`false`): `{false_count}`")
    lines.append(f"- Enabled ratio: `{pct_true:.2f}%`")
    lines.append("")
    lines.append("## Current Disabled Switches")
    lines.append("")
    for p, _ in sorted([x for x in bool_paths if not x[1]]):
        lines.append(f"- `{p}`")
    lines.append("")
    lines.append("## Recent Runtime Pressure (last 4 days of reports)")
    lines.append("")
    lines.append(f"- Reports scanned: `{len(reports)}`")
    lines.append(f"- signals_generated: `{signals}`")
    lines.append(f"- orders_executed: `{executed}`")
    lines.append(f"- execution_rate: `{exec_rate:.2f}%`")
    lines.append(f"- duplicate_signal_blocks_dedup: `{dedup}`")
    lines.append(f"- orders_skipped_invalid_levels: `{invalid}`")
    lines.append(f"- orders_skipped_risk_calc: `{risk_skip}`")
    lines.append("")
    lines.append("### Top Rejection Histograms")
    lines.append("")
    lines.append("- invalid_levels_reasons:")
    for k, v in spread_reasons.most_common(8):
        lines.append(f"  - `{k}`: `{v}`")
    lines.append("- sweep_candidates_rejected_reason:")
    for k, v in sweep_reasons.most_common(8):
        lines.append(f"  - `{k}`: `{v}`")
    lines.append("- regime_gate_reasons:")
    for k, v in regime_reasons.most_common(8):
        lines.append(f"  - `{k}`: `{v}`")

    OUT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(str(OUT_PATH))


if __name__ == "__main__":
    main()
