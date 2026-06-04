import json

from core.live_promotion_guard import evaluate_live_promotion_guard


def test_promotion_guard_disabled_allows_live(tmp_path):
    cfg = {"execution": {"enforce_promotion_gate_for_live": False}}
    out = evaluate_live_promotion_guard(cfg)
    assert out["enabled"] is False
    assert out["allow_live"] is True


def test_promotion_guard_blocks_on_no_go_json(tmp_path):
    art = tmp_path / "promotion_gate.json"
    art.write_text(json.dumps({"decision": "NO_GO"}), encoding="utf-8")
    cfg = {
        "execution": {
            "enforce_promotion_gate_for_live": True,
            "promotion_gate_require_go": True,
            "promotion_gate_fail_mode": "FORCE_SHADOW",
            "promotion_gate_artifact_path": str(art),
        }
    }
    out = evaluate_live_promotion_guard(cfg)
    assert out["enabled"] is True
    assert out["allow_live"] is False
    assert out["reason"] == "NO_GO"


def test_promotion_guard_allows_on_go_json(tmp_path):
    art = tmp_path / "promotion_gate.json"
    art.write_text(json.dumps({"decision": "GO"}), encoding="utf-8")
    cfg = {
        "execution": {
            "enforce_promotion_gate_for_live": True,
            "promotion_gate_require_go": True,
            "promotion_gate_fail_mode": "FORCE_SHADOW",
            "promotion_gate_artifact_path": str(art),
        }
    }
    out = evaluate_live_promotion_guard(cfg)
    assert out["enabled"] is True
    assert out["allow_live"] is True
    assert out["reason"] == "GO"
