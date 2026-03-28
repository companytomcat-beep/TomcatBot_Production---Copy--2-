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

from core.avandra_v9.engine import analyze_avandra
from core.itee.engine import analyze_itee
from core.sl_finder_ghost.protocol import run_ghost_protocol
from core.strategy_blueprint_v2.adapters import adapt_avandra, adapt_ghost, adapt_itee, adapt_wall
from core.strategy_blueprint_v2.raw_scenario_pack import RawModuleScenario, build_raw_module_scenarios
from core.wall_hunter.engine import analyze_4h_context


@dataclass(slots=True)
class RawLabAuditRow:
    scenario: str
    description: str
    defensible: bool
    asserted_modules: List[str]
    mismatch_reasons: List[str]
    itee_allowed_side: str
    itee_combined_bias: str
    itee_entry_reason: str
    itee_blocked: bool
    avandra_status: str
    avandra_side: str
    avandra_reason: str
    avandra_h4_zone: str
    avandra_data_error: bool
    ghost_selected_tf: str
    ghost_data_error: bool
    ghost_blocking_reason: str
    wall_targets_count: int
    wall_projected_path: str
    wall_target_type: str
    wall_strong_path: bool

    def to_flat_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        out["asserted_modules_json"] = json.dumps(self.asserted_modules, ensure_ascii=False)
        out["mismatch_reasons_json"] = json.dumps(self.mismatch_reasons, ensure_ascii=False)
        out.pop("asserted_modules", None)
        out.pop("mismatch_reasons", None)
        return out


def _safe_dict(obj: Any) -> Dict[str, Any]:
    if obj is None:
        return {}
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    if isinstance(obj, dict):
        return dict(obj)
    return {"repr": repr(obj)}


def _wall_target_type(wall_result: Any) -> str:
    raw = getattr(wall_result, "raw", None)
    projected = getattr(raw, "projected_path", None)
    target_type = getattr(projected, "target_type", None)
    if target_type is not None:
        return str(target_type)
    return "NONE"


def _evaluate_single(scenario: RawModuleScenario) -> tuple[RawLabAuditRow, Dict[str, Any]]:
    inputs = scenario.inputs
    expected = scenario.expected
    mismatches: List[str] = []
    asserted_modules: List[str] = []

    itee_result = None
    avandra_result = None
    ghost_result = None
    wall_result = None

    if inputs.itee_d1 and inputs.itee_h4 and inputs.itee_h1:
        itee_result = adapt_itee(
            analyze_itee(
                inputs.itee_d1,
                inputs.itee_h4,
                inputs.itee_h1,
                min_candles=500,
                exclude_last_candle=True,
                analysis_window=500,
            )
        )
    else:
        itee_result = adapt_itee(None)

    if inputs.avandra_h4 and inputs.avandra_h1 and inputs.avandra_m15:
        avandra_result = adapt_avandra(
            analyze_avandra(
                inputs.avandra_asset,
                inputs.avandra_h4,
                inputs.avandra_h1,
                inputs.avandra_m15,
                exclude_last_candle=False,
                require_delta=bool(inputs.avandra_require_delta),
            )
        )
    else:
        avandra_result = adapt_avandra(None)

    if inputs.ghost_h4 and inputs.ghost_h1 and inputs.ghost_m15:
        ghost_result = adapt_ghost(
            run_ghost_protocol(
                h4=inputs.ghost_h4,
                h1=inputs.ghost_h1,
                m15=inputs.ghost_m15,
                entry=float(inputs.ghost_entry),
                tick_size=float(inputs.ghost_tick_size),
            )
        )
    else:
        ghost_result = adapt_ghost(None)

    if inputs.wall_h4:
        wall_result = adapt_wall(
            analyze_4h_context(
                inputs.wall_h4,
                symbol=inputs.wall_symbol,
                pip_size=float(inputs.wall_pip_size),
                atr_mode="TR",
                top_k_liquidity=10,
            )
        )
    else:
        wall_result = adapt_wall(None)

    if expected.itee_allowed_side is not None:
        asserted_modules.append("ITEE")
        if str(itee_result.allowed_side) != str(expected.itee_allowed_side):
            mismatches.append(f"ITEE.side:{expected.itee_allowed_side}->{itee_result.allowed_side}")
    if expected.itee_combined_bias is not None:
        if "ITEE" not in asserted_modules:
            asserted_modules.append("ITEE")
        if str(itee_result.combined_bias) != str(expected.itee_combined_bias).upper():
            mismatches.append(f"ITEE.bias:{expected.itee_combined_bias}->{itee_result.combined_bias}")
    if expected.itee_entry_reason is not None:
        if "ITEE" not in asserted_modules:
            asserted_modules.append("ITEE")
        if str(itee_result.entry_reason) != str(expected.itee_entry_reason).upper():
            mismatches.append(f"ITEE.reason:{expected.itee_entry_reason}->{itee_result.entry_reason}")
    if expected.itee_blocked is not None:
        if "ITEE" not in asserted_modules:
            asserted_modules.append("ITEE")
        if bool(itee_result.blocked) != bool(expected.itee_blocked):
            mismatches.append(f"ITEE.blocked:{expected.itee_blocked}->{itee_result.blocked}")

    if expected.avandra_status is not None:
        asserted_modules.append("AVANDRA")
        if str(avandra_result.status) != str(expected.avandra_status):
            mismatches.append(f"AVANDRA.status:{expected.avandra_status}->{avandra_result.status}")
    if expected.avandra_side is not None:
        if "AVANDRA" not in asserted_modules:
            asserted_modules.append("AVANDRA")
        if str(avandra_result.side) != str(expected.avandra_side):
            mismatches.append(f"AVANDRA.side:{expected.avandra_side}->{avandra_result.side}")
    if expected.avandra_reason is not None:
        if "AVANDRA" not in asserted_modules:
            asserted_modules.append("AVANDRA")
        if str(avandra_result.reason) != str(expected.avandra_reason):
            mismatches.append(f"AVANDRA.reason:{expected.avandra_reason}->{avandra_result.reason}")
    if expected.avandra_h4_zone is not None:
        if "AVANDRA" not in asserted_modules:
            asserted_modules.append("AVANDRA")
        if str(avandra_result.h4_zone) != str(expected.avandra_h4_zone):
            mismatches.append(f"AVANDRA.h4_zone:{expected.avandra_h4_zone}->{avandra_result.h4_zone}")
    if expected.avandra_data_error is not None:
        if "AVANDRA" not in asserted_modules:
            asserted_modules.append("AVANDRA")
        if bool(avandra_result.data_error) != bool(expected.avandra_data_error):
            mismatches.append(f"AVANDRA.data_error:{expected.avandra_data_error}->{avandra_result.data_error}")

    if expected.ghost_selected_tf is not None:
        asserted_modules.append("GHOST")
        if str(ghost_result.selected_tf) != str(expected.ghost_selected_tf):
            mismatches.append(f"GHOST.selected_tf:{expected.ghost_selected_tf}->{ghost_result.selected_tf}")
    if expected.ghost_data_error is not None:
        if "GHOST" not in asserted_modules:
            asserted_modules.append("GHOST")
        if bool(ghost_result.data_error) != bool(expected.ghost_data_error):
            mismatches.append(f"GHOST.data_error:{expected.ghost_data_error}->{ghost_result.data_error}")
    if expected.ghost_blocking_reason_contains is not None:
        if "GHOST" not in asserted_modules:
            asserted_modules.append("GHOST")
        if str(expected.ghost_blocking_reason_contains) not in str(ghost_result.blocking_reason):
            mismatches.append(
                f"GHOST.blocking_reason_contains:{expected.ghost_blocking_reason_contains}->{ghost_result.blocking_reason}"
            )

    if expected.wall_min_targets is not None:
        asserted_modules.append("WALL")
        if len(wall_result.targets) < int(expected.wall_min_targets):
            mismatches.append(f"WALL.targets>={expected.wall_min_targets}->{len(wall_result.targets)}")
    if expected.wall_projected_path is not None:
        if "WALL" not in asserted_modules:
            asserted_modules.append("WALL")
        if str(wall_result.projected_path) != str(expected.wall_projected_path):
            mismatches.append(f"WALL.path:{expected.wall_projected_path}->{wall_result.projected_path}")
    if expected.wall_target_type is not None:
        if "WALL" not in asserted_modules:
            asserted_modules.append("WALL")
        actual_target_type = _wall_target_type(wall_result)
        if actual_target_type != str(expected.wall_target_type):
            mismatches.append(f"WALL.target_type:{expected.wall_target_type}->{actual_target_type}")
    if expected.wall_strong_path is not None:
        if "WALL" not in asserted_modules:
            asserted_modules.append("WALL")
        if bool(wall_result.strong_path) != bool(expected.wall_strong_path):
            mismatches.append(f"WALL.strong_path:{expected.wall_strong_path}->{wall_result.strong_path}")

    row = RawLabAuditRow(
        scenario=str(scenario.name),
        description=str(scenario.description),
        defensible=not bool(mismatches),
        asserted_modules=asserted_modules,
        mismatch_reasons=mismatches,
        itee_allowed_side=str(itee_result.allowed_side),
        itee_combined_bias=str(itee_result.combined_bias),
        itee_entry_reason=str(itee_result.entry_reason),
        itee_blocked=bool(itee_result.blocked),
        avandra_status=str(avandra_result.status),
        avandra_side=str(avandra_result.side),
        avandra_reason=str(avandra_result.reason),
        avandra_h4_zone=str(avandra_result.h4_zone),
        avandra_data_error=bool(avandra_result.data_error),
        ghost_selected_tf=str(ghost_result.selected_tf),
        ghost_data_error=bool(ghost_result.data_error),
        ghost_blocking_reason=str(ghost_result.blocking_reason),
        wall_targets_count=int(len(wall_result.targets)),
        wall_projected_path=str(wall_result.projected_path),
        wall_target_type=_wall_target_type(wall_result),
        wall_strong_path=bool(wall_result.strong_path),
    )
    payload = {
        "scenario": str(scenario.name),
        "description": str(scenario.description),
        "defensible": bool(row.defensible),
        "asserted_modules": list(asserted_modules),
        "mismatch_reasons": list(mismatches),
        "expected": asdict(expected),
        "actual": {
            "itee": _safe_dict(getattr(itee_result, "raw", None)),
            "avandra": _safe_dict(getattr(avandra_result, "raw", None)),
            "ghost": _safe_dict(getattr(ghost_result, "raw", None)),
            "wall": _safe_dict(getattr(wall_result, "raw", None)),
        },
    }
    return row, payload


def evaluate_raw_lab() -> Dict[str, Any]:
    scenarios = build_raw_module_scenarios()
    rows: List[RawLabAuditRow] = []
    payload_rows: List[Dict[str, Any]] = []
    for scenario in scenarios.values():
        row, payload = _evaluate_single(scenario)
        rows.append(row)
        payload_rows.append(payload)
    defensible_count = sum(1 for row in rows if row.defensible)
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scenario_count": len(rows),
        "defensible_count": defensible_count,
        "non_defensible_count": len(rows) - defensible_count,
        "rows": rows,
        "payload_rows": payload_rows,
    }


def _markdown_report(result: Dict[str, Any]) -> str:
    lines = [
        "# Blueprint v2 Raw Module Lab Audit",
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
        asserted = ", ".join(row.asserted_modules) if row.asserted_modules else "none"
        lines.extend(
            [
                f"### {row.scenario} - {status}",
                "",
                f"- Description: `{row.description}`",
                f"- Asserted modules: `{asserted}`",
                f"- Mismatch: `{mismatch}`",
                f"- ITEE: side=`{row.itee_allowed_side}`, bias=`{row.itee_combined_bias}`, reason=`{row.itee_entry_reason}`, blocked=`{row.itee_blocked}`",
                f"- AVANDRA: status=`{row.avandra_status}`, side=`{row.avandra_side}`, reason=`{row.avandra_reason}`, h4_zone=`{row.avandra_h4_zone}`, data_error=`{row.avandra_data_error}`",
                f"- Ghost: selected_tf=`{row.ghost_selected_tf}`, data_error=`{row.ghost_data_error}`, reason=`{row.ghost_blocking_reason}`",
                f"- Wall: path=`{row.wall_projected_path}`, target_type=`{row.wall_target_type}`, targets=`{row.wall_targets_count}`, strong_path=`{row.wall_strong_path}`",
                "",
            ]
        )
    return "\n".join(lines)


def write_outputs(result: Dict[str, Any], output_dir: Path) -> Dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "blueprint_v2_raw_module_lab_audit.json"
    csv_path = output_dir / "blueprint_v2_raw_module_lab_audit.csv"
    md_path = output_dir / "blueprint_v2_raw_module_lab_audit.md"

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
    parser = argparse.ArgumentParser(description="Run raw-data module lab audit for blueprint v2 scenarios.")
    parser.add_argument(
        "--output-dir",
        default="backtest/output/task0222_blueprint_v2_raw_module_lab_audit",
        help="Directory to write audit outputs into.",
    )
    args = parser.parse_args()

    result = evaluate_raw_lab()
    paths = write_outputs(result, Path(args.output_dir))
    print(json.dumps({"result": "ok", "paths": paths}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
