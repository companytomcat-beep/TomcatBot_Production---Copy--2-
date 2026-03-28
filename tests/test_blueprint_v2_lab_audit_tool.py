from __future__ import annotations

import json
from pathlib import Path

from tools.blueprint_v2_lab_audit import evaluate_lab, write_outputs


def test_lab_audit_evaluates_and_writes_outputs(tmp_path: Path):
    result = evaluate_lab(include_variants=False)
    assert result["scenario_count"] >= 10
    assert result["defensible_count"] + result["non_defensible_count"] == result["scenario_count"]
    assert any(bool(row.defensible) for row in result["rows"])

    paths = write_outputs(result, tmp_path)
    json_path = Path(paths["json"])
    csv_path = Path(paths["csv"])
    md_path = Path(paths["md"])

    assert json_path.exists()
    assert csv_path.exists()
    assert md_path.exists()

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["scenario_count"] == result["scenario_count"]
    assert "rows" in payload and payload["rows"]
    assert "Blueprint v2 Lab Audit" in md_path.read_text(encoding="utf-8")


def test_lab_audit_marks_no_delta_variant_as_defensible():
    result = evaluate_lab(include_variants=True)
    rows = {(row.scenario, row.variant): row for row in result["rows"]}
    row = rows[("healthy_bullish_trend_buy_variant", "limited_variant")]
    assert row.defensible is True
    assert row.actual_status == "NO_TRADE"
    assert "NO_DELTA" in row.actual_reasons
