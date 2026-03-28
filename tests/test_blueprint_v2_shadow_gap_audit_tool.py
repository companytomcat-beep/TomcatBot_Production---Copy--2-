from __future__ import annotations

import json

import pandas as pd

from tools.blueprint_v2_shadow_gap_audit import evaluate_shadow_gap, write_outputs


def test_shadow_gap_audit_classifies_changed_rows(tmp_path):
    csv_path = tmp_path / "blueprint_candle_audit.csv"
    df = pd.DataFrame(
        [
            {
                "time": "2026-02-10T00:00:00Z",
                "symbol": "USDJPY",
                "engine_version": "v2_shadow",
                "shadow_v1_count": 1,
                "shadow_v2_count": 0,
                "shadow_accepted_changed": True,
                "shadow_direction_changed": False,
                "shadow_entry_delta": 0.0,
                "shadow_sl_delta": 0.0,
                "shadow_tp_delta": 0.0,
                "shadow_v1_state": "EXECUTE_READY",
                "shadow_v2_state": "NO_TRADE",
                "shadow_diff_json": json.dumps({"v2_reasons": ["ITEE_UNCERTAIN", "NO_TRIGGER"]}),
                "itee_json": json.dumps({"combined_bias": "BULLISH_TREND"}),
                "avandra_json": json.dumps({"status": "OBSERVATION", "reason": "NO_TRIGGER"}),
                "ghost_sl_json": json.dumps({"blocking_reason": "OK", "selected_tf": "M15"}),
                "wall_hunter_json": json.dumps({"projected_path": "BULLISH_CONTINUATION_TO_BUY_SIDE_LIQUIDITY"}),
            },
            {
                "time": "2026-02-10T00:15:00Z",
                "symbol": "USDJPY",
                "engine_version": "v2_shadow",
                "shadow_v1_count": 0,
                "shadow_v2_count": 0,
                "shadow_accepted_changed": False,
                "shadow_direction_changed": False,
                "shadow_entry_delta": 0.0,
                "shadow_sl_delta": 0.0,
                "shadow_tp_delta": 0.0,
                "shadow_v1_state": "OBSERVATION",
                "shadow_v2_state": "NO_TRADE",
                "shadow_diff_json": json.dumps({"v2_reasons": ["ASIA_WINDOW_INSUFFICIENT_CANDLES"]}),
                "itee_json": json.dumps({"combined_bias": "NONE"}),
                "avandra_json": json.dumps({"status": "OBSERVATION", "reason": "WAIT"}),
                "ghost_sl_json": json.dumps({"blocking_reason": "NO_PASSING_GHOST_STOP", "selected_tf": "NONE"}),
                "wall_hunter_json": json.dumps({"projected_path": "FALLBACK_TO_HIGHEST_SCORE_POOL"}),
            },
        ]
    )
    df.to_csv(csv_path, index=False)

    result = evaluate_shadow_gap(csv_path)

    assert result["row_count"] == 2
    assert result["changed_row_count"] == 1
    assert result["summary"]["gap_type_top"][0]["value"] == "v1_trade_v2_block"
    assert result["summary"]["v2_reason_top"][0]["value"] == "ITEE_UNCERTAIN"
    assert result["representative_rows"][0]["avandra_reason"] == "NO_TRIGGER"


def test_shadow_gap_audit_writes_outputs(tmp_path):
    csv_path = tmp_path / "blueprint_candle_audit.csv"
    pd.DataFrame(
        [
            {
                "time": "2026-02-10T00:00:00Z",
                "symbol": "USDJPY",
                "engine_version": "v2_shadow",
                "shadow_v1_count": 1,
                "shadow_v2_count": 0,
                "shadow_accepted_changed": True,
                "shadow_direction_changed": False,
                "shadow_entry_delta": 0.0,
                "shadow_sl_delta": 0.0,
                "shadow_tp_delta": 0.0,
                "shadow_v1_state": "EXECUTE_READY",
                "shadow_v2_state": "NO_TRADE",
                "shadow_diff_json": json.dumps({"v2_reasons": ["D1_RANGE"]}),
                "itee_json": "{}",
                "avandra_json": "{}",
                "ghost_sl_json": "{}",
                "wall_hunter_json": "{}",
            }
        ]
    ).to_csv(csv_path, index=False)

    result = evaluate_shadow_gap(csv_path)
    paths = write_outputs(result, tmp_path / "out")

    assert (tmp_path / "out" / "blueprint_v2_shadow_gap_audit.json").exists()
    assert (tmp_path / "out" / "blueprint_v2_shadow_gap_audit.md").exists()
    assert paths["json"].endswith("blueprint_v2_shadow_gap_audit.json")
