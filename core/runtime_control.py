from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional


ROOT_DIR = Path(__file__).resolve().parents[1]
CONTROL_DIR = ROOT_DIR / "runtime"
CONTROL_FILE = CONTROL_DIR / "robot_control.json"
_LOCK = threading.RLock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _default_state() -> Dict[str, Any]:
    return {
        "enabled": True,
        "mode": "live",
        "updated_at": _now_iso(),
        "updated_by": "system_default",
        "reason": "default_on",
        "source": "default",
    }


def get_control_file_path() -> str:
    return str(CONTROL_FILE)


def read_control_state() -> Dict[str, Any]:
    with _LOCK:
        if not CONTROL_FILE.exists():
            st = _default_state()
            st["source"] = "default_missing_file"
            return st
        try:
            raw = CONTROL_FILE.read_text(encoding="utf-8")
            obj = json.loads(raw)
            if not isinstance(obj, dict):
                raise ValueError("control file root must be object")
            st = _default_state()
            st.update(obj)
            st["enabled"] = bool(st.get("enabled", True))
            mode = str(st.get("mode", "live") or "live").strip().lower()
            st["mode"] = mode if mode in ("live", "shadow") else "live"
            st["source"] = "file"
            return st
        except Exception:
            st = _default_state()
            st["source"] = "default_parse_error"
            return st


def write_control_state(
    enabled: bool,
    *,
    updated_by: str = "dashboard",
    reason: Optional[str] = None,
    mode: Optional[str] = None,
) -> Dict[str, Any]:
    with _LOCK:
        base = read_control_state()
        state = dict(base)
        state["enabled"] = bool(enabled)
        if mode is not None:
            raw_mode = str(mode or "live").strip().lower()
            state["mode"] = raw_mode if raw_mode in ("live", "shadow") else "live"
        else:
            raw_mode = str(state.get("mode", "live") or "live").strip().lower()
            state["mode"] = raw_mode if raw_mode in ("live", "shadow") else "live"
        state["updated_at"] = _now_iso()
        state["updated_by"] = str(updated_by or "dashboard")
        if reason is not None:
            state["reason"] = str(reason)

        CONTROL_DIR.mkdir(parents=True, exist_ok=True)
        tmp_path = CONTROL_FILE.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp_path, CONTROL_FILE)
        state["source"] = "file"
        return state


def is_robot_enabled() -> bool:
    try:
        st = read_control_state()
        return bool(st.get("enabled", True))
    except Exception:
        return True
