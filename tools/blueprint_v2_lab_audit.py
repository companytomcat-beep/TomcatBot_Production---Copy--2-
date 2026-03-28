from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any, Dict, List


THIS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = THIS_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.strategy_blueprint_v2.scenario_pack import (
    SyntheticFusionScenario,
    build_required_scenarios,
    generate_limited_variant,
)


@dataclass(slots=True)
class LabAuditRow:
    scenario: str
    variant: str
    description: str
    expected_status: str
    actual_status: str
    expected_side: str
    actual_side: str
    expected_sl_source: str
    actual_sl_source: str
    expected_tp_source: str
    actual_tp_source: str
    expected_reasons: List[str]
    actual_reasons: List[str]
    rr: float | None
    size_factor: float
    defensible: bool
    mismatch_reasons: List[str]
    itee_blocked: bool
    itee_allowed_side: str
    itee_reason: str
    avandra_executable: bool
    avandra_status: str
    avandra_reason: str
    ghost_data_error: bool
    ghost_selected_tf: str
    wall_strong_path: bool
    wall_targets_count: int

    def to_flat_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        out["expected_reasons_json"] = json.dumps(self.expected_reasons, ensure_ascii=False)
        out["actual_reasons_json"] = json.dumps(self.actual_reasons, ensure_ascii=False)
        out["mismatch_reasons_json"] = json.dumps(self.mismatch_reasons, ensure_ascii=False)
        out.pop("expected_reasons", None)
        out.pop("actual_reasons", None)
        out.pop("mismatch_reasons", None)
        return out


def _evaluate_single(scenario: SyntheticFusionScenario, *, variant: str) -> tuple[LabAuditRow, Dict[str, Any]]:
    setup = scenario.evaluate(rr_floor=1.0)
    ctx = scenario.context
    mismatches: List[str] = []
    if str(setup.status) != str(scenario.expected_status):
        mismatches.append(f"status:{scenario.expected_status}->{setup.status}")
    if str(scenario.expected_side or "NONE") != "NONE" and str(setup.side) != str(scenario.expected_side):
        mismatches.append(f"side:{scenario.expected_side}->{setup.side}")
    if scenario.expected_sl_source and str(setup.sl_source) != str(scenario.expected_sl_source):
        mismatches.append(f"sl_source:{scenario.expected_sl_source}->{setup.sl_source}")
    actual_tp_source = str((list(setup.tp_sources or []) + [""])[0] or "")
    if scenario.expected_tp_source and actual_tp_source != str(scenario.expected_tp_source):
        mismatches.append(f"tp_source:{scenario.expected_tp_source}->{actual_tp_source}")
    for reason in list(scenario.expected_reasons or []):
        if reason not in list(setup.reasons or []):
            mismatches.append(f"missing_reason:{reason}")

    row = LabAuditRow(
        scenario=str(scenario.name),
        variant=str(variant),
        description=str(scenario.description),
        expected_status=str(scenario.expected_status),
        actual_status=str(setup.status),
        expected_side=str(scenario.expected_side),
        actual_side=str(setup.side),
        expected_sl_source=str(scenario.expected_sl_source),
        actual_sl_source=str(setup.sl_source),
        expected_tp_source=str(scenario.expected_tp_source),
        actual_tp_source=actual_tp_source,
        expected_reasons=list(scenario.expected_reasons or []),
        actual_reasons=list(setup.reasons or []),
        rr=None if setup.rr is None else float(setup.rr),
        size_factor=float(setup.size_factor),
        defensible=not bool(mismatches),
        mismatch_reasons=mismatches,
        itee_blocked=bool(ctx.itee.blocked),
        itee_allowed_side=str(ctx.itee.allowed_side),
        itee_reason=str(ctx.itee.entry_reason),
        avandra_executable=bool(ctx.avandra.executable),
        avandra_status=str(ctx.avandra.status),
        avandra_reason=str(ctx.avandra.reason),
        ghost_data_error=bool(ctx.ghost.data_error),
        ghost_selected_tf=str(ctx.ghost.selected_tf),
        wall_strong_path=bool(ctx.wall.strong_path),
        wall_targets_count=int(len(ctx.wall.targets or [])),
    )
    payload = {
        "scenario": scenario.name,
        "variant": variant,
        "description": scenario.description,
        "defensible": row.defensible,
        "mismatch_reasons": mismatches,
        "context": ctx.to_dict(),
        "setup": setup.to_dict(),
    }
    return row, payload


def _expected_for_variant(scenario: SyntheticFusionScenario) -> SyntheticFusionScenario:
    ctx = scenario.context
    if bool(ctx.ghost.data_error):
        return SyntheticFusionScenario(
            name=scenario.name,
            description=scenario.description,
            context=scenario.context,
            expected_status="NO_TRADE",
            expected_side="NONE",
            expected_sl_source="",
            expected_tp_source="",
            expected_reasons=["GHOST_DATA_ERROR"],
        )
    if bool(ctx.itee.blocked):
        return SyntheticFusionScenario(
            name=scenario.name,
            description=scenario.description,
            context=scenario.context,
            expected_status="NO_TRADE",
            expected_side="NONE",
            expected_sl_source="",
            expected_tp_source="",
            expected_reasons=[str(ctx.itee.blocking_reason)],
        )
    itee_side = str(ctx.itee.allowed_side or "").upper()
    avandra_side = str(ctx.avandra.side or "").upper()
    if itee_side in {"BUY", "SELL"} and avandra_side in {"BUY", "SELL"} and itee_side != avandra_side:
        return SyntheticFusionScenario(
            name=scenario.name,
            description=scenario.description,
            context=scenario.context,
            expected_status="NO_TRADE",
            expected_side="NONE",
            expected_sl_source="",
            expected_tp_source="",
            expected_reasons=["ITEE_AVANDRA_SIDE_CONFLICT"],
        )
    if not bool(ctx.avandra.executable):
        return SyntheticFusionScenario(
            name=scenario.name,
            description=scenario.description,
            context=scenario.context,
            expected_status="NO_TRADE",
            expected_side="NONE",
            expected_sl_source="",
            expected_tp_source="",
            expected_reasons=[str(ctx.avandra.reason)],
        )
    return scenario


def evaluate_lab(*, include_variants: bool = True) -> Dict[str, Any]:
    catalog = build_required_scenarios()
    rows: List[LabAuditRow] = []
    payload_rows: List[Dict[str, Any]] = []

    for scenario in catalog.values():
        row, payload = _evaluate_single(scenario, variant="base")
        rows.append(row)
        payload_rows.append(payload)
        if not include_variants:
            continue
        variant = generate_limited_variant(
            scenario,
            session_shift_hours=5,
            entry_zone_width_scale=0.85,
            stop_distance_scale=1.15,
            volume_factor=0.7,
            delta_sign=-1.0 if scenario.expected_side == "BUY" else 1.0,
            sweep_intensity=0.8,
        )
        v_row, v_payload = _evaluate_single(_expected_for_variant(variant), variant="limited_variant")
        rows.append(v_row)
        payload_rows.append(v_payload)

    defensible = sum(1 for row in rows if row.defensible)
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scenario_count": len(rows),
        "defensible_count": defensible,
        "non_defensible_count": len(rows) - defensible,
        "rows": rows,
        "payload_rows": payload_rows,
    }


def _markdown_report(result: Dict[str, Any]) -> str:
    lines = [
        "# Blueprint v2 Lab Audit",
        "",
        f"- Generated at UTC: `{result['generated_at_utc']}`",
        f"- Scenario rows: `{result['scenario_count']}`",
        f"- Defensible: `{result['defensible_count']}`",
        f"- Non-defensible: `{result['non_defensible_count']}`",
        "",
        "## Scenario Results",
        "",
    ]
    for row in result["rows"]:
        status = "PASS" if row.defensible else "FAIL"
        mismatch = ", ".join(row.mismatch_reasons) if row.mismatch_reasons else "none"
        reasons = ", ".join(row.actual_reasons) if row.actual_reasons else "none"
        lines.extend(
            [
                f"### {row.scenario} [{row.variant}] - {status}",
                "",
                f"- Description: `{row.description}`",
                f"- Expected: status=`{row.expected_status}`, side=`{row.expected_side}`, sl=`{row.expected_sl_source}`, tp=`{row.expected_tp_source}`",
                f"- Actual: status=`{row.actual_status}`, side=`{row.actual_side}`, sl=`{row.actual_sl_source}`, tp=`{row.actual_tp_source}`",
                f"- Reasons: `{reasons}`",
                f"- Mismatch: `{mismatch}`",
                f"- ITEE: blocked=`{row.itee_blocked}`, side=`{row.itee_allowed_side}`, reason=`{row.itee_reason}`",
                f"- AVANDRA: executable=`{row.avandra_executable}`, status=`{row.avandra_status}`, reason=`{row.avandra_reason}`",
                f"- Ghost: data_error=`{row.ghost_data_error}`, selected_tf=`{row.ghost_selected_tf}`",
                f"- Wall: strong_path=`{row.wall_strong_path}`, targets=`{row.wall_targets_count}`",
                "",
            ]
        )
    return "\n".join(lines)


def write_outputs(result: Dict[str, Any], output_dir: Path) -> Dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "blueprint_v2_lab_audit.json"
    csv_path = output_dir / "blueprint_v2_lab_audit.csv"
    md_path = output_dir / "blueprint_v2_lab_audit.md"

    json_payload = dict(result)
    json_payload["rows"] = [row.to_flat_dict() for row in result["rows"]]
    json_path.write_text(json.dumps(json_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(result["rows"][0].to_flat_dict().keys()))
        writer.writeheader()
        for row in result["rows"]:
            writer.writerow(row.to_flat_dict())

    md_path.write_text(_markdown_report(result), encoding="utf-8")
    return {
        "json": str(json_path),
        "csv": str(csv_path),
        "md": str(md_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run blueprint v2 synthetic lab audit.")
    parser.add_argument("--output-dir", type=str, default="", help="Optional explicit output directory.")
    parser.add_argument("--no-variants", action="store_true", help="Skip limited-variant scenario rows.")
    args = parser.parse_args()

    output_dir = Path(args.output_dir) if args.output_dir else Path("backtest/output") / "blueprint_v2_lab_audit"
    result = evaluate_lab(include_variants=not bool(args.no_variants))
    paths = write_outputs(result, output_dir)
    print(f"Lab audit rows: {result['scenario_count']}")
    print(f"Defensible: {result['defensible_count']}")
    print(f"Non-defensible: {result['non_defensible_count']}")
    print(f"JSON: {paths['json']}")
    print(f"CSV: {paths['csv']}")
    print(f"Markdown: {paths['md']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
