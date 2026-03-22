"""Audit rejected blueprint candidates that sit closest to execution."""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from statistics import median
from typing import Any, Dict, Iterable, List, Tuple


STATUS_WEIGHT = {
    "SET-READY": 3.0,
    "CONDITIONAL": 2.0,
}


def _safe_read_csv(path: Path) -> List[Dict[str, str]]:
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    except FileNotFoundError:
        return []


def _safe_json_object(raw: object) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(str(raw or ""))
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _to_float(value: object) -> float:
    try:
        num = float(value)
    except Exception:
        return float("nan")
    return num if math.isfinite(num) else float("nan")


def _canon_text(value: object) -> str:
    return str(value or "").strip().upper()


def _fmt_num(value: object, digits: int = 3) -> str:
    try:
        num = float(value)
    except Exception:
        return "-"
    if not math.isfinite(num):
        return "-"
    return f"{num:.{digits}f}"


def _fmt_ratio(num: int, den: int) -> str:
    if den <= 0:
        return "0 / 0 (0.00%)"
    pct = (float(num) / float(den)) * 100.0
    return f"{num} / {den} ({pct:.2f}%)"


def _normalize_rows(rows: Iterable[Dict[str, str]]) -> List[Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    for row in rows:
        itee_json = _safe_json_object(row.get("itee_json"))
        labels = itee_json.get("labels", {})
        if not isinstance(labels, dict):
            labels = {}
        d1 = _canon_text(labels.get("D1")) or "?"
        h4 = _canon_text(labels.get("H4")) or "?"
        h1 = _canon_text(labels.get("H1")) or "?"
        normalized.append(
            {
                **row,
                "symbol": _canon_text(row.get("symbol")),
                "time": str(row.get("time") or "").strip(),
                "final_state": _canon_text(row.get("final_state")),
                "final_reason": _canon_text(row.get("final_reason")),
                "itee_entry_reason": _canon_text(row.get("itee_entry_reason")),
                "itee_phase": _canon_text(row.get("itee_phase")),
                "itee_combined_bias": str(row.get("itee_combined_bias") or "").strip(),
                "avandra_status": _canon_text(row.get("avandra_status")),
                "avandra_side": _canon_text(row.get("avandra_side")),
                "avandra_flags_reason": _canon_text(row.get("avandra_flags_reason")),
                "label_signature": f"{d1}/{h4}/{h1}",
                "avandra_score_num": _to_float(row.get("avandra_score")),
                "orchestrator_rr_num": _to_float(row.get("orchestrator_rr")),
            }
        )
    return normalized


def _is_candidate(row: Dict[str, Any]) -> bool:
    if row.get("final_reason") == "SIGNAL_ACCEPTED":
        return False
    if row.get("final_state") != "EXECUTE_READY":
        return False
    if row.get("avandra_status") not in STATUS_WEIGHT:
        return False
    entry_reason = str(row.get("itee_entry_reason") or "")
    if entry_reason.startswith("D1_RANGE"):
        return False
    if row.get("itee_phase") == "EXHAUSTED":
        return False
    return True


def _candidate_key(row: Dict[str, Any]) -> Tuple[str, ...]:
    return (
        str(row.get("itee_entry_reason") or ""),
        str(row.get("final_reason") or ""),
        str(row.get("avandra_status") or ""),
        str(row.get("avandra_side") or ""),
        str(row.get("itee_phase") or ""),
        str(row.get("itee_combined_bias") or ""),
        str(row.get("label_signature") or ""),
        str(row.get("avandra_flags_reason") or ""),
    )


def _family_rank(rows: List[Dict[str, Any]]) -> float:
    if not rows:
        return 0.0
    status = str(rows[0].get("avandra_status") or "")
    status_weight = STATUS_WEIGHT.get(status, 0.0)
    ok_ratio = sum(1 for row in rows if row.get("avandra_flags_reason") == "OK") / float(len(rows))
    rr_values = [
        float(row["orchestrator_rr_num"])
        for row in rows
        if math.isfinite(float(row["orchestrator_rr_num"]))
    ]
    positive_rr_ratio = 0.0
    rr_median_bonus = 0.0
    if rr_values:
        positive_rr_ratio = sum(1 for value in rr_values if value > 0.0) / float(len(rr_values))
        rr_median_bonus = max(0.0, min(2.0, float(median(rr_values))))
    score_values = [
        float(row["avandra_score_num"])
        for row in rows
        if math.isfinite(float(row["avandra_score_num"]))
    ]
    av_score_bonus = 0.0
    if score_values:
        av_score_bonus = min(1.0, median(score_values) / 100.0)
    return status_weight + ok_ratio + (positive_rr_ratio * 0.5) + rr_median_bonus + av_score_bonus


def _build_family_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[Tuple[str, ...], List[Dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(_candidate_key(row), []).append(row)

    families: List[Dict[str, Any]] = []
    for key, group_rows in grouped.items():
        rr_values = [
            float(row["orchestrator_rr_num"])
            for row in group_rows
            if math.isfinite(float(row["orchestrator_rr_num"]))
        ]
        score_values = [
            float(row["avandra_score_num"])
            for row in group_rows
            if math.isfinite(float(row["avandra_score_num"]))
        ]
        family = {
            "entry_reason": key[0],
            "final_reason": key[1],
            "avandra_status": key[2],
            "avandra_side": key[3],
            "itee_phase": key[4],
            "itee_combined_bias": key[5],
            "label_signature": key[6],
            "avandra_flags_reason": key[7],
            "count": len(group_rows),
            "first_time": min(str(row.get("time") or "") for row in group_rows),
            "last_time": max(str(row.get("time") or "") for row in group_rows),
            "median_avandra_score": median(score_values) if score_values else float("nan"),
            "median_rr": median(rr_values) if rr_values else float("nan"),
            "max_rr": max(rr_values) if rr_values else float("nan"),
            "positive_rr_count": sum(1 for value in rr_values if value > 0.0),
            "finite_rr_count": len(rr_values),
            "rows": sorted(group_rows, key=lambda row: str(row.get("time") or "")),
        }
        family["rank"] = _family_rank(group_rows)
        families.append(family)

    families.sort(
        key=lambda item: (
            -float(item.get("rank", 0.0)),
            -int(item.get("count", 0)),
            str(item.get("entry_reason") or ""),
        )
    )
    return families


def build_report(run_dir: Path, *, symbol: str = "", top: int = 5) -> str:
    audit_path = run_dir / "blueprint_candle_audit.csv"
    rows = _normalize_rows(_safe_read_csv(audit_path))
    symbol_up = _canon_text(symbol)
    if symbol_up:
        rows = [row for row in rows if row.get("symbol") == symbol_up]

    candidate_rows = [row for row in rows if _is_candidate(row)]
    families = _build_family_rows(candidate_rows)
    top_families = families[: max(1, int(top))]

    lines: List[str] = []
    lines.append("# Blocked Candidate Audit")
    lines.append("")
    lines.append(f"- Run directory: `{run_dir}`")
    lines.append(f"- Symbol filter: `{symbol_up or 'ALL'}`")
    lines.append(f"- Audit rows scanned: `{len(rows)}`")
    lines.append(f"- Candidate rows matched: `{len(candidate_rows)}`")
    lines.append(f"- Candidate families found: `{len(families)}`")
    lines.append("- Candidate filter:")
    lines.append("  - final state must be `EXECUTE_READY`")
    lines.append("  - Avandra status must be `SET-READY` or `CONDITIONAL`")
    lines.append("  - every `D1_RANGE*` lineage and every `Exhausted` ITEE path is excluded")
    lines.append("")
    if not top_families:
        lines.append("No candidate families matched the filter.")
        return "\n".join(lines)

    lines.append("## Top Families")
    lines.append("")
    lines.append("| Rank | Rows | Family | Final reason | Labels | Median RR | Positive RR | Avandra |")
    lines.append("|---|---:|---|---|---|---:|---|---|")
    for index, family in enumerate(top_families, start=1):
        family_name = f"{family['entry_reason']} / {family['avandra_status']} / {family['avandra_side']}"
        avandra_desc = f"{family['avandra_flags_reason']} / {_fmt_num(family['median_avandra_score'], 1)}"
        lines.append(
            "| "
            f"{index} "
            f"| {family['count']} "
            f"| {family_name} "
            f"| {family['final_reason']} "
            f"| {family['label_signature']} "
            f"| {_fmt_num(family['median_rr'])} "
            f"| {_fmt_ratio(int(family['positive_rr_count']), int(family['finite_rr_count']))} "
            f"| {avandra_desc} |"
        )
    lines.append("")

    for index, family in enumerate(top_families, start=1):
        lines.append(f"## Family {index}: {family['entry_reason']} / {family['avandra_status']} / {family['avandra_side']}")
        lines.append("")
        lines.append(f"- Rank score: `{_fmt_num(family['rank'])}`")
        lines.append(f"- Rows: `{family['count']}`")
        lines.append(f"- Window: `{family['first_time']}` -> `{family['last_time']}`")
        lines.append(f"- Final reason: `{family['final_reason']}`")
        lines.append(f"- ITEE phase: `{family['itee_phase']}`")
        lines.append(f"- ITEE combined bias: `{family['itee_combined_bias']}`")
        lines.append(f"- Label signature: `{family['label_signature']}`")
        lines.append(f"- Avandra flags: `{family['avandra_flags_reason']}`")
        lines.append(f"- Median Avandra score: `{_fmt_num(family['median_avandra_score'], 1)}`")
        lines.append(f"- Median RR: `{_fmt_num(family['median_rr'])}`")
        lines.append(f"- Max RR: `{_fmt_num(family['max_rr'])}`")
        lines.append(f"- Positive RR rows: `{_fmt_ratio(int(family['positive_rr_count']), int(family['finite_rr_count']))}`")
        lines.append("")
        lines.append("| Time | RR | Avandra score | Final reason |")
        lines.append("|---|---:|---:|---|")
        for row in family["rows"][:5]:
            lines.append(
                f"| {row.get('time') or '-'} "
                f"| {_fmt_num(row.get('orchestrator_rr_num'))} "
                f"| {_fmt_num(row.get('avandra_score_num'), 1)} "
                f"| {row.get('final_reason') or '-'} |"
            )
        lines.append("")

    return "\n".join(lines)


def write_report(report: str, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit non-D1-range rejected candidates that sit closest to execution.")
    parser.add_argument("--run-dir", required=True, help="Backtest run directory containing blueprint_candle_audit.csv")
    parser.add_argument("--symbol", default="", help="Optional symbol filter")
    parser.add_argument("--top", type=int, default=5, help="How many candidate families to include")
    parser.add_argument("--out-md", default="", help="Output markdown path")
    args = parser.parse_args()

    run_dir = Path(args.run_dir).resolve()
    report = build_report(run_dir, symbol=args.symbol, top=args.top)
    out_path = Path(args.out_md).resolve() if args.out_md else (run_dir / "blocked_candidate_audit.md")
    write_report(report, out_path)
    print(f"report_md={out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
