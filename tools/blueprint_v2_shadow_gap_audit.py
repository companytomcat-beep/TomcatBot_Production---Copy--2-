from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
import sys
from typing import Any, Dict, List

import pandas as pd


THIS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = THIS_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _safe_json(raw: Any) -> Dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    text = str(raw or "").strip()
    if not text:
        return {}
    try:
        obj = json.loads(text)
    except Exception:
        return {}
    return dict(obj) if isinstance(obj, dict) else {}


def _safe_json_list(raw: Any) -> List[Any]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return list(raw)
    text = str(raw or "").strip()
    if not text:
        return []
    try:
        obj = json.loads(text)
    except Exception:
        return []
    return list(obj) if isinstance(obj, list) else []


def _classify_gap(row: pd.Series) -> str:
    v1_count = int(row.get("shadow_v1_count", 0) or 0)
    v2_count = int(row.get("shadow_v2_count", 0) or 0)
    accepted_changed = bool(row.get("shadow_accepted_changed", False))
    if v1_count > 0 and v2_count == 0:
        return "v1_trade_v2_block"
    if v1_count == 0 and v2_count > 0:
        return "v1_block_v2_trade"
    if accepted_changed:
        return "trade_count_changed"
    if v1_count > 0 and v2_count > 0:
        direction_changed = bool(row.get("shadow_direction_changed", False))
        entry_delta = float(row.get("shadow_entry_delta", 0.0) or 0.0)
        sl_delta = float(row.get("shadow_sl_delta", 0.0) or 0.0)
        tp_delta = float(row.get("shadow_tp_delta", 0.0) or 0.0)
        if direction_changed or entry_delta > 1e-9 or sl_delta > 1e-9 or tp_delta > 1e-9:
            return "trade_geometry_changed"
        return "same_trade"
    return "same_no_trade"


def _top_counter(items: List[str], limit: int = 10) -> List[Dict[str, Any]]:
    counter = Counter([str(x) for x in items if str(x)])
    return [{"value": key, "count": int(val)} for key, val in counter.most_common(limit)]


def evaluate_shadow_gap(csv_path: Path) -> Dict[str, Any]:
    df = pd.read_csv(csv_path)
    if "engine_version" in df.columns:
        df = df[df["engine_version"].astype(str) == "v2_shadow"].copy()
    if df.empty:
        return {
            "input_path": str(csv_path),
            "row_count": 0,
            "changed_row_count": 0,
            "summary": {},
            "representative_rows": [],
        }

    df["shadow_diff"] = df["shadow_diff_json"].apply(_safe_json) if "shadow_diff_json" in df.columns else [{} for _ in range(len(df))]
    df["itee_ctx"] = df["itee_json"].apply(_safe_json) if "itee_json" in df.columns else [{} for _ in range(len(df))]
    df["avandra_ctx"] = df["avandra_json"].apply(_safe_json) if "avandra_json" in df.columns else [{} for _ in range(len(df))]
    df["ghost_ctx"] = df["ghost_sl_json"].apply(_safe_json) if "ghost_sl_json" in df.columns else [{} for _ in range(len(df))]
    df["wall_ctx"] = df["wall_hunter_json"].apply(_safe_json) if "wall_hunter_json" in df.columns else [{} for _ in range(len(df))]

    df["gap_type"] = df.apply(_classify_gap, axis=1)
    changed = df[df["gap_type"] != "same_no_trade"].copy()

    v2_reasons: List[str] = []
    changed_reason_rows: List[Dict[str, Any]] = []
    module_signatures: List[str] = []
    for _, row in changed.iterrows():
        shadow_diff = row["shadow_diff"]
        reasons = [str(x) for x in list(shadow_diff.get("v2_reasons", []) or []) if str(x)]
        v2_reasons.extend(reasons)
        itee = row["itee_ctx"]
        avandra = row["avandra_ctx"]
        ghost = row["ghost_ctx"]
        wall = row["wall_ctx"]
        module_signatures.append(
            "|".join(
                [
                    f"ITEE={str(itee.get('combined_bias', 'NONE'))}",
                    f"AV={str(avandra.get('status', 'NONE'))}:{str(avandra.get('reason', 'NONE'))}",
                    f"GHOST={str(ghost.get('blocking_reason', 'NONE'))}:{str(ghost.get('selected_tf', 'NONE'))}",
                    f"WALL={str(wall.get('projected_path', 'NONE'))}",
                ]
            )
        )
        changed_reason_rows.append(
            {
                "time": str(row.get("time", "")),
                "symbol": str(row.get("symbol", "")),
                "gap_type": str(row.get("gap_type", "")),
                "v1_state": str(row.get("shadow_v1_state", "")),
                "v2_state": str(row.get("shadow_v2_state", "")),
                "v2_reasons": reasons,
                "itee_bias": str(itee.get("combined_bias", "")),
                "avandra_status": str(avandra.get("status", "")),
                "avandra_reason": str(avandra.get("reason", "")),
                "ghost_reason": str(ghost.get("blocking_reason", "")),
                "ghost_tf": str(ghost.get("selected_tf", "")),
                "wall_path": str(wall.get("projected_path", "")),
            }
        )

    summary = {
        "gap_type_top": _top_counter([str(x) for x in changed["gap_type"].tolist()], limit=10),
        "v2_reason_top": _top_counter(v2_reasons, limit=12),
        "module_signature_top": _top_counter(module_signatures, limit=12),
        "v1_state_top": _top_counter([str(x) for x in changed["shadow_v1_state"].tolist()], limit=10),
        "v2_state_top": _top_counter([str(x) for x in changed["shadow_v2_state"].tolist()], limit=10),
    }
    return {
        "input_path": str(csv_path),
        "row_count": int(len(df)),
        "changed_row_count": int(len(changed)),
        "summary": summary,
        "representative_rows": changed_reason_rows[:25],
    }


def _markdown_report(result: Dict[str, Any]) -> str:
    lines = [
        "# Blueprint v2 Shadow Gap Audit",
        "",
        f"- Input: `{result['input_path']}`",
        f"- Total rows: `{result['row_count']}`",
        f"- Changed rows: `{result['changed_row_count']}`",
        "",
        "## Top Gap Types",
        "",
    ]
    for item in list(result.get("summary", {}).get("gap_type_top", []) or []):
        lines.append(f"- `{item['value']}`: `{item['count']}`")
    lines.extend(["", "## Top v2 Reasons", ""])
    for item in list(result.get("summary", {}).get("v2_reason_top", []) or []):
        lines.append(f"- `{item['value']}`: `{item['count']}`")
    lines.extend(["", "## Top Module Signatures", ""])
    for item in list(result.get("summary", {}).get("module_signature_top", []) or []):
        lines.append(f"- `{item['value']}`: `{item['count']}`")
    lines.extend(["", "## Representative Rows", ""])
    for row in list(result.get("representative_rows", []) or []):
        lines.extend(
            [
                f"### {row['time']} {row['symbol']}",
                f"- Gap: `{row['gap_type']}`",
                f"- States: `v1={row['v1_state']}` -> `v2={row['v2_state']}`",
                f"- Reasons: `{', '.join(row['v2_reasons']) if row['v2_reasons'] else 'none'}`",
                f"- ITEE: `{row['itee_bias']}`",
                f"- AVANDRA: `{row['avandra_status']} / {row['avandra_reason']}`",
                f"- Ghost: `{row['ghost_reason']} / {row['ghost_tf']}`",
                f"- Wall: `{row['wall_path']}`",
                "",
            ]
        )
    return "\n".join(lines)


def write_outputs(result: Dict[str, Any], output_dir: Path) -> Dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "blueprint_v2_shadow_gap_audit.json"
    md_path = output_dir / "blueprint_v2_shadow_gap_audit.md"
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(_markdown_report(result), encoding="utf-8")
    return {"json": str(json_path), "md": str(md_path)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarize blueprint v2 shadow divergence from candle audit CSV.")
    parser.add_argument("--input", required=True, help="Path to blueprint_candle_audit.csv")
    parser.add_argument("--output-dir", required=True, help="Directory to write the shadow gap audit into")
    args = parser.parse_args()

    result = evaluate_shadow_gap(Path(args.input))
    paths = write_outputs(result, Path(args.output_dir))
    print(json.dumps({"result": "ok", "paths": paths}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
