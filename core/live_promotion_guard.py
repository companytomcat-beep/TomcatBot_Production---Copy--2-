"""Mandatory promotion gate enforcement before live runtime (opt-in)."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict


def _parse_decision_from_json(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        obj = json.load(f)
    if not isinstance(obj, dict):
        return {"decision": None, "source": path}
    decision = str(obj.get("decision") or "").strip().upper()
    if not decision and isinstance(obj.get("promotion_gate"), dict):
        decision = str(obj["promotion_gate"].get("decision") or "").strip().upper()
    return {"decision": decision or None, "source": path, "raw": obj}


def _parse_decision_from_markdown(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    decision = None
    m = re.search(r"\b(NO_GO|GO)\b", text, flags=re.IGNORECASE)
    if m:
        decision = str(m.group(1)).upper()
    return {"decision": decision, "source": path}


def evaluate_live_promotion_guard(cfg: Dict[str, Any]) -> Dict[str, Any]:
    execution_cfg = cfg.get("execution", {}) if isinstance(cfg, dict) else {}
    enforce = bool(execution_cfg.get("enforce_promotion_gate_for_live", False))
    require_go = bool(execution_cfg.get("promotion_gate_require_go", True))
    fail_mode = str(execution_cfg.get("promotion_gate_fail_mode", "FORCE_SHADOW") or "FORCE_SHADOW").strip().upper()
    if fail_mode not in ("FORCE_SHADOW", "DISABLE_BOT"):
        fail_mode = "FORCE_SHADOW"

    artifact_path = str(execution_cfg.get("promotion_gate_artifact_path", "") or "").strip()

    if not enforce:
        return {
            "enabled": False,
            "allow_live": True,
            "reason": "DISABLED",
            "decision": None,
            "fail_mode": fail_mode,
            "artifact_path": artifact_path,
        }

    decision_info = {"decision": None, "source": artifact_path}
    parse_error = None

    candidate_paths = []
    if artifact_path:
        candidate_paths.append(artifact_path)
    candidate_paths.append(os.path.join("docs", "promotion_gate_decision_latest.md"))

    picked_path = None
    for p in candidate_paths:
        if p and os.path.exists(p):
            picked_path = p
            break

    if picked_path is None:
        return {
            "enabled": True,
            "allow_live": not require_go,
            "reason": "ARTIFACT_NOT_FOUND",
            "decision": None,
            "fail_mode": fail_mode,
            "artifact_path": artifact_path,
            "source": None,
        }

    try:
        if picked_path.lower().endswith(".json"):
            decision_info = _parse_decision_from_json(picked_path)
        else:
            decision_info = _parse_decision_from_markdown(picked_path)
    except Exception as exc:
        parse_error = str(exc)

    decision = str((decision_info or {}).get("decision") or "").strip().upper()
    if parse_error is not None:
        return {
            "enabled": True,
            "allow_live": not require_go,
            "reason": "ARTIFACT_PARSE_FAILED",
            "decision": None,
            "fail_mode": fail_mode,
            "artifact_path": artifact_path,
            "source": picked_path,
            "error": parse_error,
        }

    if not decision:
        return {
            "enabled": True,
            "allow_live": not require_go,
            "reason": "DECISION_MISSING",
            "decision": None,
            "fail_mode": fail_mode,
            "artifact_path": artifact_path,
            "source": picked_path,
        }

    allow_live = bool(decision == "GO" or not require_go)
    return {
        "enabled": True,
        "allow_live": allow_live,
        "reason": "GO" if allow_live else "NO_GO",
        "decision": decision,
        "fail_mode": fail_mode,
        "artifact_path": artifact_path,
        "source": picked_path,
    }
