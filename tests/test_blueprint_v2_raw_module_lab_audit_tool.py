from __future__ import annotations

import json

from core.strategy_blueprint_v2.raw_scenario_pack import build_raw_module_scenarios
from core.strategy_blueprint_v2.scenario_pack import build_required_scenarios
from tools.blueprint_v2_raw_module_lab_audit import evaluate_raw_lab, write_outputs


def test_raw_scenario_pack_covers_all_base_v2_scenarios():
    raw_names = set(build_raw_module_scenarios().keys())
    v2_names = set(build_required_scenarios().keys())
    assert v2_names.issubset(raw_names)
    assert len(raw_names) > len(v2_names)


def test_raw_lab_reports_expanded_scenarios_and_core_results():
    result = evaluate_raw_lab()
    rows = {row.scenario: row for row in result["rows"]}

    assert result["scenario_count"] == len(build_raw_module_scenarios())
    assert rows["healthy_bearish_trend_sell"].defensible is True
    assert rows["ghost_primary_m15"].defensible is True
    assert "wall_bullish_fallback_pool" in rows
    assert "ghost_all_tf_neutral_blocks" in rows
    assert "avandra_optional_delta_survives" in rows


def test_raw_lab_tool_writes_reports(tmp_path):
    result = evaluate_raw_lab()
    paths = write_outputs(result, tmp_path)

    json_path = tmp_path / "blueprint_v2_raw_module_lab_audit.json"
    csv_path = tmp_path / "blueprint_v2_raw_module_lab_audit.csv"
    md_path = tmp_path / "blueprint_v2_raw_module_lab_audit.md"

    assert paths["json"] == str(json_path)
    assert paths["csv"] == str(csv_path)
    assert paths["md"] == str(md_path)
    assert json_path.exists()
    assert csv_path.exists()
    assert md_path.exists()

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["scenario_count"] == len(build_raw_module_scenarios())
    assert "healthy_bearish_trend_sell" in md_path.read_text(encoding="utf-8")
