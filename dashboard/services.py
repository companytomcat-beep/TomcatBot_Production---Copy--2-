from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import signal
from collections import Counter, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import yaml

from core.config_loader import _ConfigModel, resolve_timeframes
from core.runtime_control import (
    get_control_file_path,
    read_control_state,
    write_control_state,
)


ROOT_DIR = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT_DIR / "config" / "config.yaml"
BOT_DB_PATH = ROOT_DIR / "bot_data.db"
STATE_DB_PATH = ROOT_DIR / "bot_state.db"
LOG_DIR = ROOT_DIR / "logs"
LOG_PATH = LOG_DIR / "bot_log.txt"
DATA_HISTORY_DIR = ROOT_DIR / "data_history"
PID_FILE_PATH = ROOT_DIR / "bot.pid"
MAIN_ENTRYPOINT = ROOT_DIR / "main.py"
LAUNCHER_LOG_PATH = LOG_DIR / "dashboard_robot_launcher.log"
BACKTEST_ENTRYPOINT = ROOT_DIR / "backtest" / "run_backtest.py"
BACKTEST_OUTPUT_DIR = ROOT_DIR / "backtest" / "output"
BACKTEST_PROGRESS_DIR = ROOT_DIR / "runtime" / "backtest"
BACKTEST_LAUNCHER_LOG_PATH = LOG_DIR / "dashboard_backtest_launcher.log"

LOG_TIME_RE = re.compile(r"^\[(?P<ts>[^\]]+)\]")
_BROKER_CACHE_LOCK = threading.RLock()
_BROKER_CACHE: Dict[str, Any] = {
    "ts": 0.0,
    "snapshot": None,
}
_BROKER_CACHE_TTL_SEC = 2.0
_BROKER_HISTORY_CACHE_LOCK = threading.RLock()
_BROKER_HISTORY_CACHE: Dict[str, Dict[str, Any]] = {}
_BROKER_HISTORY_CACHE_TTL_SEC = 12.0
_MARKET_WATCH_CACHE_LOCK = threading.RLock()
_MARKET_WATCH_CACHE: Dict[str, Any] = {"ts": 0.0, "payload": None}
_MARKET_WATCH_CACHE_TTL_SEC = 2.0
_BACKTEST_JOB_LOCK = threading.RLock()
_TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))
_BACKTEST_JOB_STATE: Dict[str, Any] = {
    "running": False,
    "job_id": None,
    "run_id": None,
    "run_dir": None,
    "progress_pct": 0.0,
    "stage": "idle",
    "message": "",
    "started_at_utc": None,
    "finished_at_utc": None,
    "process_pid": None,
    "return_code": None,
    "success": None,
    "error": None,
    "progress_file": None,
    "symbols": [],
    "months": None,
    "days": None,
    "range_unit": None,
    "range_value": None,
    "timeframe": None,
    "report_path": None,
}


@dataclass
class LayerStatus:
    name: str
    status: str
    summary: str
    details: Dict[str, Any]


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _now_tehran() -> datetime:
    return _now_utc().astimezone(_TEHRAN_TZ)


def _gregorian_to_jalali(gy: int, gm: int, gd: int) -> Tuple[int, int, int]:
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355666
        + (365 * gy)
        + ((gy2 + 3) // 4)
        - ((gy2 + 99) // 100)
        + ((gy2 + 399) // 400)
        + gd
        + g_d_m[gm - 1]
    )
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + (days // 31)
        jd = 1 + (days % 31)
    else:
        jm = 7 + ((days - 186) // 30)
        jd = 1 + ((days - 186) % 30)
    return int(jy), int(jm), int(jd)


def _fmt_jalali_tehran(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    local_dt = dt.astimezone(_TEHRAN_TZ)
    jy, jm, jd = _gregorian_to_jalali(local_dt.year, local_dt.month, local_dt.day)
    return f"{jy:04d}/{jm:02d}/{jd:02d} {local_dt:%H:%M:%S}"


def _jalali_run_id() -> str:
    now_local = _now_tehran()
    jy, jm, jd = _gregorian_to_jalali(now_local.year, now_local.month, now_local.day)
    return f"{jy:04d}{jm:02d}{jd:02d}_{now_local:%H%M%S}"


def _sanitize_run_id(raw: Any) -> str:
    txt = str(raw or "").strip()
    if not txt:
        return ""
    cleaned = re.sub(r"[^0-9A-Za-z._-]+", "_", txt)
    cleaned = cleaned.strip("._-")
    return cleaned[:96]


def _read_json_file(path: Path) -> Dict[str, Any]:
    try:
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _read_tail_lines(path: Path, limit: int = 400) -> List[str]:
    if not path.exists():
        return []
    dq: deque[str] = deque(maxlen=max(1, int(limit)))
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                dq.append(line.rstrip("\n"))
    except OSError:
        return []
    return list(dq)


def _log_sources_map() -> Dict[str, Path]:
    return {
        "robot": LOG_DIR / "bot_log.txt",
        "dry_run": LOG_DIR / "dry_run.log",
        "dashboard": LOG_DIR / "dashboard.log",
        "dashboard_err": LOG_DIR / "dashboard.err.log",
    }


def resolve_log_source(source: str = "auto") -> Tuple[str, Path]:
    src = str(source or "auto").strip().lower()
    sources = _log_sources_map()
    if src in sources:
        return src, sources[src]
    existing: List[Tuple[str, Path, float]] = []
    for name, path in sources.items():
        try:
            if path.exists():
                existing.append((name, path, path.stat().st_mtime))
        except OSError:
            continue
    if existing:
        existing.sort(key=lambda x: x[2], reverse=True)
        best = existing[0]
        return best[0], best[1]
    return "robot", sources["robot"]


def get_log_sources() -> Dict[str, Any]:
    sources = _log_sources_map()
    active_name, active_path = resolve_log_source("auto")
    rows: List[Dict[str, Any]] = []
    for name, path in sources.items():
        exists = path.exists()
        mtime = None
        size = None
        if exists:
            try:
                st = path.stat()
                mtime = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat()
                size = int(st.st_size)
            except OSError:
                pass
        rows.append(
            {
                "name": name,
                "path": str(path),
                "exists": bool(exists),
                "mtime": mtime,
                "size_bytes": size,
                "is_active_auto": bool(name == active_name and path == active_path),
            }
        )
    return {
        "active_auto_source": active_name,
        "active_auto_path": str(active_path),
        "sources": rows,
    }


def _parse_log_time(line: str) -> Optional[datetime]:
    m = LOG_TIME_RE.match(str(line or ""))
    if not m:
        return None
    raw = m.group("ts").strip()
    formats = [
        "%Y-%m-%d %H:%M:%S %z",
        "%Y-%m-%d %H:%M:%S,%f",
        "%Y-%m-%d %H:%M:%S",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(raw, fmt)
            if dt.tzinfo is None:
                return dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except ValueError:
            continue
    try:
        ts = pd.to_datetime(raw, utc=True, errors="coerce")
        if pd.notna(ts):
            return ts.to_pydatetime()
    except Exception:
        pass
    return None


def _tf_to_minutes(tf: str) -> int:
    m = {
        "M1": 1,
        "M5": 5,
        "M15": 15,
        "H1": 60,
        "H4": 240,
        "D1": 1440,
    }
    return int(m.get(str(tf).upper(), 15))


def _load_config_dict() -> Dict[str, Any]:
    if not CONFIG_PATH.exists():
        return {}
    with CONFIG_PATH.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return data if isinstance(data, dict) else {}


def read_config_dict() -> Dict[str, Any]:
    return _load_config_dict()


def read_config_text() -> str:
    if not CONFIG_PATH.exists():
        return ""
    return CONFIG_PATH.read_text(encoding="utf-8")


def validate_config_dict(cfg: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    try:
        _ConfigModel(**cfg)
        return True, None
    except Exception as exc:
        return False, str(exc)


def write_config_text(yaml_text: str) -> Tuple[bool, str]:
    try:
        parsed = yaml.safe_load(yaml_text) or {}
    except Exception as exc:
        return False, f"YAML parse failed: {exc}"
    if not isinstance(parsed, dict):
        return False, "Config root must be a mapping/dict."

    ok, err = validate_config_dict(parsed)
    if not ok:
        return False, f"Validation failed: {err}"

    backup_dir = CONFIG_PATH.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = _now_utc().strftime("%Y%m%d_%H%M%S")
    backup_path = backup_dir / f"config_{stamp}.yaml"
    if CONFIG_PATH.exists():
        backup_path.write_text(CONFIG_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    CONFIG_PATH.write_text(yaml_text, encoding="utf-8")
    return True, str(backup_path)


_CONFIG_FORM_ENUM_OPTIONS: Dict[str, List[str]] = {
    "strategy.trend_tf": ["M1", "M5", "M15", "H1", "H4", "D1"],
    "strategy.confirm_tf": ["M1", "M5", "M15", "H1", "H4", "D1"],
    "strategy.entry_tf": ["M1", "M5", "M15", "H1", "H4", "D1"],
    "strategy.news_filter_fail_mode": ["ALLOW", "BLOCK"],
    "strategy.liquidity_fallback_mode": ["LEGACY", "OFF", "CONSERVATIVE"],
    "strategy.scoring_v2_tiebreaker": ["QUALITY", "CONFIDENCE"],
    "strategy.scoring_v2_selection_scope": ["PER_SYMBOL", "GLOBAL"],
    "strategy.scoring_v2_window_mode": ["NONE", "FIXED"],
    "risk.min_volume_policy": ["REJECT", "ROUND_UP_WITH_CAP"],
    "backtest.collision_resolution_policy": ["SL_FIRST", "TP_FIRST", "OPEN_DISTANCE"],
    "logging.signal_detect_log_min_level": ["DEBUG", "INFO", "WARNING", "ERROR"],
    "ai.technical_score_mode": ["BLEND", "LOCAL_ONLY", "CONTEXT_ONLY"],
}
_CONFIG_FORM_HIDDEN_PREFIXES = ("secrets.",)
_CONFIG_FORM_HIDDEN_PATHS = {"mt5.password"}


def _config_form_options_for_path(path: str) -> List[str]:
    if path in _CONFIG_FORM_ENUM_OPTIONS:
        return list(_CONFIG_FORM_ENUM_OPTIONS[path])
    if path.endswith("_tf"):
        return ["M1", "M5", "M15", "H1", "H4", "D1"]
    return []


def _is_hidden_config_path(path: str) -> bool:
    if path in _CONFIG_FORM_HIDDEN_PATHS:
        return True
    for pref in _CONFIG_FORM_HIDDEN_PREFIXES:
        if path.startswith(pref):
            return True
    return False


def _flatten_config_scalar_fields(
    obj: Any,
    prefix: str = "",
    out: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    if out is None:
        out = []
    if not isinstance(obj, dict):
        return out

    for key, value in obj.items():
        key_s = str(key)
        path = f"{prefix}.{key_s}" if prefix else key_s
        if _is_hidden_config_path(path):
            continue
        if isinstance(value, dict):
            _flatten_config_scalar_fields(value, path, out)
            continue
        if isinstance(value, list):
            continue

        section = path.split(".", 1)[0]
        options = _config_form_options_for_path(path)
        if isinstance(value, bool):
            out.append(
                {
                    "path": path,
                    "section": section,
                    "type": "bool",
                    "number_kind": None,
                    "value": bool(value),
                    "options": options,
                }
            )
            continue
        if isinstance(value, int) and not isinstance(value, bool):
            out.append(
                {
                    "path": path,
                    "section": section,
                    "type": "number",
                    "number_kind": "int",
                    "value": int(value),
                    "options": options,
                }
            )
            continue
        if isinstance(value, float):
            out.append(
                {
                    "path": path,
                    "section": section,
                    "type": "number",
                    "number_kind": "float",
                    "value": float(value),
                    "options": options,
                }
            )
            continue
        if value is None or isinstance(value, str):
            out.append(
                {
                    "path": path,
                    "section": section,
                    "type": "string",
                    "number_kind": None,
                    "value": "" if value is None else str(value),
                    "options": options,
                }
            )
            continue
    return out


def get_config_form_view() -> Dict[str, Any]:
    cfg = _load_config_dict()
    fields = _flatten_config_scalar_fields(cfg)
    fields.sort(key=lambda x: (str(x.get("section") or ""), str(x.get("path") or "")))
    section_counts: Dict[str, int] = {}
    for f in fields:
        sec = str(f.get("section") or "other")
        section_counts[sec] = section_counts.get(sec, 0) + 1
    sections = [{"name": sec, "count": cnt} for sec, cnt in sorted(section_counts.items(), key=lambda x: x[0])]
    return {
        "field_count": len(fields),
        "sections": sections,
        "fields": fields,
    }


def _get_config_leaf_ref(cfg: Dict[str, Any], path: str) -> Tuple[bool, Any, Optional[Dict[str, Any]], Optional[str]]:
    parts = [p for p in str(path).split(".") if p]
    if not parts:
        return False, None, None, None
    cur: Any = cfg
    for part in parts[:-1]:
        if not isinstance(cur, dict) or part not in cur:
            return False, None, None, None
        cur = cur.get(part)
    leaf = parts[-1]
    if not isinstance(cur, dict) or leaf not in cur:
        return False, None, None, None
    return True, cur.get(leaf), cur, leaf


def _coerce_form_value(raw: Any, expected_type: str, number_kind: Optional[str], options: List[str]) -> Any:
    if expected_type == "bool":
        if isinstance(raw, bool):
            val = raw
        else:
            txt = str(raw).strip().lower()
            if txt in ("1", "true", "yes", "on"):
                val = True
            elif txt in ("0", "false", "no", "off"):
                val = False
            else:
                raise ValueError(f"Invalid boolean value: {raw}")
        return val

    if expected_type == "number":
        if raw is None or str(raw).strip() == "":
            raise ValueError("Number value cannot be empty")
        num = float(raw)
        if number_kind == "int":
            return int(round(num))
        return num

    txt = "" if raw is None else str(raw)
    txt_u = txt.upper().strip()
    if options:
        allowed_u = {str(opt).upper(): str(opt) for opt in options}
        if txt_u in allowed_u:
            return allowed_u[txt_u]
        raise ValueError(f"Value '{txt}' is not in allowed options: {options}")
    return txt


def apply_config_form_updates(updates: Dict[str, Any]) -> Tuple[bool, str]:
    if not isinstance(updates, dict) or not updates:
        return False, "Empty updates payload."
    cfg = _load_config_dict()
    if not isinstance(cfg, dict):
        return False, "Config root must be a mapping/dict."

    for raw_path, raw_value in updates.items():
        path = str(raw_path or "").strip()
        if not path:
            continue
        if _is_hidden_config_path(path):
            continue
        exists, current, parent, leaf = _get_config_leaf_ref(cfg, path)
        if not exists or parent is None or leaf is None:
            return False, f"Unknown config path: {path}"
        if isinstance(current, (dict, list)):
            return False, f"Path is not a scalar field: {path}"

        if isinstance(current, bool):
            expected_type = "bool"
            number_kind = None
        elif isinstance(current, int):
            expected_type = "number"
            number_kind = "int"
        elif isinstance(current, float):
            expected_type = "number"
            number_kind = "float"
        else:
            expected_type = "string"
            number_kind = None

        options = _config_form_options_for_path(path)
        try:
            coerced = _coerce_form_value(raw_value, expected_type, number_kind, options)
        except Exception as exc:
            return False, f"Invalid value for {path}: {exc}"
        parent[leaf] = coerced

    ok, err = validate_config_dict(cfg)
    if not ok:
        return False, f"Validation failed: {err}"

    try:
        yaml_text = yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False)
    except Exception as exc:
        return False, f"YAML serialization failed: {exc}"
    return write_config_text(yaml_text)


def _parse_iso_utc(raw: Any) -> Optional[datetime]:
    if not raw:
        return None
    try:
        dt = pd.to_datetime(raw, utc=True, errors="coerce")
        if pd.isna(dt):
            return None
        py = dt.to_pydatetime()
        if py.tzinfo is None:
            py = py.replace(tzinfo=timezone.utc)
        return py.astimezone(timezone.utc)
    except Exception:
        return None


def _copy_backtest_state() -> Dict[str, Any]:
    with _BACKTEST_JOB_LOCK:
        return json.loads(json.dumps(_BACKTEST_JOB_STATE, ensure_ascii=False, default=str))


def _set_backtest_state(**updates: Any) -> Dict[str, Any]:
    with _BACKTEST_JOB_LOCK:
        _BACKTEST_JOB_STATE.update(updates)
        return json.loads(json.dumps(_BACKTEST_JOB_STATE, ensure_ascii=False, default=str))


def _resolve_backtest_symbols(payload_symbols: Any, all_symbols: bool) -> List[str]:
    cfg = _load_config_dict()
    cfg_symbols = [str(s).strip().upper() for s in (cfg.get("symbols") or []) if str(s).strip()]
    if all_symbols:
        return list(dict.fromkeys(cfg_symbols))
    if not payload_symbols:
        return []
    if isinstance(payload_symbols, str):
        raw_list = [x.strip().upper() for x in payload_symbols.split(",") if str(x).strip()]
    elif isinstance(payload_symbols, list):
        raw_list = [str(x).strip().upper() for x in payload_symbols if str(x).strip()]
    else:
        raw_list = []
    if not raw_list:
        return list(dict.fromkeys(cfg_symbols))
    cfg_set = set(cfg_symbols)
    filtered = [s for s in raw_list if s in cfg_set]
    return list(dict.fromkeys(filtered))


def get_backtest_options() -> Dict[str, Any]:
    cfg = _load_config_dict()
    tf_cfg = resolve_timeframes(cfg)
    symbols = [str(s).strip().upper() for s in (cfg.get("symbols") or []) if str(s).strip()]
    default_tf = str(tf_cfg.get("entry_tf") or "M15").upper()
    allowed_tf = ["M15", "H1", "H4", "D1"]
    if default_tf not in allowed_tf:
        default_tf = "M15"
    return {
        "symbols": list(dict.fromkeys(symbols)),
        "timeframes": allowed_tf,
        "default_months": 1,
        "default_days": 7,
        "default_range_unit": "day",
        "default_range_value": 7,
        "default_timeframe": default_tf,
        "default_all_symbols": True,
        "running_job": _copy_backtest_state(),
    }


def _backtest_summary_from_report(run_dir: Path, report: Dict[str, Any]) -> Dict[str, Any]:
    meta = report.get("run_metadata", {}) if isinstance(report, dict) else {}
    summary = report.get("summary", {}) if isinstance(report, dict) else {}
    drawdown = report.get("drawdown", {}) if isinstance(report, dict) else {}

    def _to_float_or_none(value: Any) -> Optional[float]:
        try:
            out = float(value)
        except Exception:
            return None
        if pd.isna(out):
            return None
        return out

    def _summary_float(*keys: str, default: float = 0.0) -> float:
        for key in keys:
            if key in summary:
                parsed = _to_float_or_none(summary.get(key))
                if parsed is not None:
                    return float(parsed)
        return float(default)

    pf_value = _to_float_or_none(summary.get("profit_factor"))
    pf_infinite = bool(summary.get("profit_factor_infinite", False))
    if pf_value is None:
        gross_profit_v = _summary_float("gross_profit", default=0.0)
        gross_loss_abs_v = abs(_summary_float("gross_loss", default=0.0))
        if gross_profit_v > 0 and gross_loss_abs_v <= 0:
            pf_infinite = True

    generated_utc_raw = meta.get("generated_at_utc")
    generated_utc_dt = _parse_iso_utc(generated_utc_raw)
    if generated_utc_dt is None:
        try:
            generated_utc_dt = datetime.fromtimestamp(run_dir.stat().st_mtime, tz=timezone.utc)
        except Exception:
            generated_utc_dt = _now_utc()
    generated_utc = generated_utc_dt.isoformat()
    generated_tehran_jalali = _fmt_jalali_tehran(generated_utc_dt)
    return {
        "run_id": str(run_dir.name),
        "run_dir": str(run_dir),
        "generated_at_utc": generated_utc,
        "generated_at_tehran_jalali": generated_tehran_jalali,
        "months": int(meta.get("months", 0) or 0),
        "days": int(meta.get("days", 0) or 0),
        "range_unit": str(meta.get("range_unit") or ""),
        "range_value": int(meta.get("range_value", 0) or 0),
        "timeframe": str(meta.get("timeframe") or ""),
        "entry_tf": str(meta.get("entry_tf") or ""),
        "trend_tf": str(meta.get("trend_tf") or ""),
        "confirm_tf_enabled": bool(meta.get("confirm_tf_enabled", False)),
        "symbols_count": len(meta.get("symbols_with_data") or []),
        "symbols_with_data": list(meta.get("symbols_with_data") or []),
        "total_trades": int(summary.get("total_trades", 0) or 0),
        "net_profit": _summary_float("net_profit", default=0.0),
        "net_profit_pct": _summary_float("net_profit_pct", default=0.0),
        "profit_factor": pf_value,
        "profit_factor_infinite": bool(pf_infinite),
        "win_rate_pct": _summary_float("win_rate_pct", "win_rate_percent", "win_rate", default=0.0),
        "expectancy_per_trade": _summary_float("expectancy_per_trade", "expectancy", "avg_trade_pnl", default=0.0),
        "max_drawdown_pct": float(drawdown.get("max_drawdown_pct", 0.0) or 0.0),
        "avg_rr_realized": _summary_float("avg_rr_realized", default=0.0),
        "initial_balance": _summary_float("initial_balance", default=0.0),
        "final_balance": _summary_float("final_balance", default=0.0),
    }


def list_backtest_runs(limit: int = 40) -> Dict[str, Any]:
    lim = max(1, min(300, int(limit)))
    rows: List[Dict[str, Any]] = []
    if BACKTEST_OUTPUT_DIR.exists():
        for d in BACKTEST_OUTPUT_DIR.iterdir():
            if not d.is_dir():
                continue
            report = _read_json_file(d / "backtest_report.json")
            if report:
                rows.append(_backtest_summary_from_report(d, report))
            else:
                try:
                    mdt = datetime.fromtimestamp(d.stat().st_mtime, tz=timezone.utc)
                except Exception:
                    mdt = _now_utc()
                rows.append(
                    {
                        "run_id": str(d.name),
                        "run_dir": str(d),
                        "generated_at_utc": mdt.isoformat(),
                        "generated_at_tehran_jalali": _fmt_jalali_tehran(mdt),
                        "months": 0,
                        "days": 0,
                        "range_unit": "",
                        "range_value": 0,
                        "timeframe": "",
                        "entry_tf": "",
                        "trend_tf": "",
                        "confirm_tf_enabled": False,
                        "symbols_count": 0,
                        "symbols_with_data": [],
                        "total_trades": 0,
                        "net_profit": 0.0,
                        "net_profit_pct": 0.0,
                        "profit_factor": None,
                        "profit_factor_infinite": False,
                        "win_rate_pct": 0.0,
                        "expectancy_per_trade": 0.0,
                        "max_drawdown_pct": 0.0,
                        "avg_rr_realized": 0.0,
                        "initial_balance": 0.0,
                        "final_balance": 0.0,
                    }
                )
    rows.sort(key=lambda x: str(x.get("generated_at_utc") or ""), reverse=True)
    return {
        "count": len(rows[:lim]),
        "rows": rows[:lim],
        "running_job": _copy_backtest_state(),
    }


def get_backtest_run_details(run_id: str) -> Dict[str, Any]:
    rid = _sanitize_run_id(run_id)
    if not rid:
        return {"ok": False, "error": "invalid_run_id"}
    run_dir = (BACKTEST_OUTPUT_DIR / rid).resolve()
    try:
        run_dir.relative_to(BACKTEST_OUTPUT_DIR.resolve())
    except Exception:
        return {"ok": False, "error": "invalid_run_path"}
    if not run_dir.exists() or not run_dir.is_dir():
        return {"ok": False, "error": "run_not_found"}

    report = _read_json_file(run_dir / "backtest_report.json")
    summary_row = _backtest_summary_from_report(run_dir, report) if report else None
    symbol_rows: List[Dict[str, Any]] = []
    symbol_csv = run_dir / "symbol_performance.csv"
    if symbol_csv.exists():
        try:
            df = pd.read_csv(symbol_csv)
            if not df.empty:
                symbol_rows = df.fillna("").to_dict(orient="records")
        except Exception:
            symbol_rows = []
    files = {
        "report_path": str(run_dir / "backtest_report.json"),
        "trades_path": str(run_dir / "backtest_trades.csv"),
        "equity_curve_path": str(run_dir / "equity_curve.csv"),
        "symbol_performance_path": str(symbol_csv),
        "management_events_path": str(run_dir / "management_events.csv"),
        "scoring_v2_path": str(run_dir / "scoring_v2.csv"),
    }
    return {
        "ok": True,
        "run_id": rid,
        "run_dir": str(run_dir),
        "summary_row": summary_row,
        "report": report,
        "symbol_performance_rows": symbol_rows,
        "files": files,
    }


def _update_backtest_progress_from_file(job_id: str, progress_file: Path) -> None:
    payload = _read_json_file(progress_file)
    if not payload:
        return
    with _BACKTEST_JOB_LOCK:
        if str(_BACKTEST_JOB_STATE.get("job_id") or "") != str(job_id):
            return
        pct = float(payload.get("progress_pct", _BACKTEST_JOB_STATE.get("progress_pct", 0.0)) or 0.0)
        _BACKTEST_JOB_STATE["progress_pct"] = max(0.0, min(100.0, pct))
        _BACKTEST_JOB_STATE["stage"] = str(payload.get("stage") or _BACKTEST_JOB_STATE.get("stage") or "running")
        _BACKTEST_JOB_STATE["message"] = str(payload.get("message") or _BACKTEST_JOB_STATE.get("message") or "")
        run_dir = payload.get("run_dir")
        if run_dir:
            _BACKTEST_JOB_STATE["run_dir"] = str(run_dir)
        run_id = payload.get("run_id")
        if run_id:
            _BACKTEST_JOB_STATE["run_id"] = str(run_id)


def _monitor_backtest_job(job_id: str, proc: subprocess.Popen[Any], progress_file: Path) -> None:
    while True:
        _update_backtest_progress_from_file(job_id, progress_file)
        rc = proc.poll()
        if rc is not None:
            break
        time.sleep(0.8)
    _update_backtest_progress_from_file(job_id, progress_file)
    with _BACKTEST_JOB_LOCK:
        if str(_BACKTEST_JOB_STATE.get("job_id") or "") != str(job_id):
            return
        _BACKTEST_JOB_STATE["running"] = False
        _BACKTEST_JOB_STATE["finished_at_utc"] = _now_utc().isoformat()
        _BACKTEST_JOB_STATE["process_pid"] = None
        _BACKTEST_JOB_STATE["return_code"] = int(proc.returncode or 0)
        _BACKTEST_JOB_STATE["success"] = bool((proc.returncode or 0) == 0)
        if _BACKTEST_JOB_STATE["success"]:
            _BACKTEST_JOB_STATE["progress_pct"] = 100.0
            _BACKTEST_JOB_STATE["stage"] = "completed"
            _BACKTEST_JOB_STATE["message"] = "Backtest completed"
        else:
            _BACKTEST_JOB_STATE["stage"] = "failed"
            _BACKTEST_JOB_STATE["message"] = "Backtest failed"
            _BACKTEST_JOB_STATE["error"] = f"return_code={proc.returncode}"
        run_id = str(_BACKTEST_JOB_STATE.get("run_id") or "")
        if run_id:
            run_dir = BACKTEST_OUTPUT_DIR / run_id
            if run_dir.exists():
                _BACKTEST_JOB_STATE["run_dir"] = str(run_dir)
                rpt = run_dir / "backtest_report.json"
                if rpt.exists():
                    _BACKTEST_JOB_STATE["report_path"] = str(rpt)


def get_backtest_job_status() -> Dict[str, Any]:
    return _copy_backtest_state()


def start_backtest_job(payload: Dict[str, Any]) -> Dict[str, Any]:
    data = payload if isinstance(payload, dict) else {}
    with _BACKTEST_JOB_LOCK:
        if bool(_BACKTEST_JOB_STATE.get("running", False)):
            return {"ok": False, "error": "backtest_already_running", "job": _copy_backtest_state()}
    range_unit_raw = str(data.get("range_unit") or "").strip().lower()
    range_unit = "day" if range_unit_raw in ("day", "days", "daily", "d") else "month"
    range_value_raw = data.get("range_value")
    months_raw = data.get("months")
    days_raw = data.get("days")
    if range_unit == "day":
        try:
            if range_value_raw is not None and str(range_value_raw).strip() != "":
                days = int(range_value_raw)
            elif days_raw is not None and str(days_raw).strip() != "":
                days = int(days_raw)
            else:
                days = 7
        except Exception:
            days = 7
        days = max(1, min(365, days))
        months = max(1, min(24, int((days + 29) // 30)))
        range_value = int(days)
    else:
        try:
            if range_value_raw is not None and str(range_value_raw).strip() != "":
                months = int(range_value_raw)
            elif months_raw is not None and str(months_raw).strip() != "":
                months = int(months_raw)
            else:
                months = 1
        except Exception:
            months = 1
        months = max(1, min(24, months))
        days = None
        range_value = int(months)
    timeframe = str(data.get("timeframe") or "M15").strip().upper()
    if timeframe not in ("M15", "H1", "H4", "D1"):
        timeframe = "M15"
    all_symbols = bool(data.get("all_symbols", True))
    symbols = _resolve_backtest_symbols(data.get("symbols"), all_symbols=all_symbols)
    if not symbols:
        return {"ok": False, "error": "no_symbols_selected", "job": _copy_backtest_state()}

    initial_balance = data.get("initial_balance")
    run_id = _sanitize_run_id(data.get("run_id")) or _jalali_run_id()
    if not _sanitize_run_id(data.get("run_id")):
        base_run_id = str(run_id)
        seq = 1
        while (BACKTEST_OUTPUT_DIR / run_id).exists() or (BACKTEST_PROGRESS_DIR / f"{run_id}.progress.json").exists():
            run_id = f"{base_run_id}_{seq:02d}"
            seq += 1
    output_dir = str(data.get("output_dir") or "").strip()
    if not output_dir:
        output_dir = str(BACKTEST_OUTPUT_DIR)
    BACKTEST_PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    progress_file = BACKTEST_PROGRESS_DIR / f"{run_id}.progress.json"

    cmd: List[str] = [
        sys.executable,
        str(BACKTEST_ENTRYPOINT),
        "--months",
        str(months),
        "--timeframe",
        timeframe,
        "--symbols",
        ",".join(symbols),
        "--output-dir",
        str(output_dir),
        "--run-id",
        str(run_id),
        "--progress-file",
        str(progress_file),
        "--log-level",
        "INFO",
    ]
    if days is not None:
        cmd.extend(["--days", str(days)])
    try:
        if initial_balance is not None and str(initial_balance).strip() != "":
            cmd.extend(["--initial-balance", str(float(initial_balance))])
    except Exception:
        pass

    if not BACKTEST_ENTRYPOINT.exists():
        return {
            "ok": False,
            "error": f"backtest_entrypoint_missing: {BACKTEST_ENTRYPOINT}",
            "job": _copy_backtest_state(),
        }

    creationflags = 0
    if os.name == "nt":
        creationflags = int(getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))

    try:
        with BACKTEST_LAUNCHER_LOG_PATH.open("a", encoding="utf-8") as out:
            out.write(
                f"[{_now_utc().isoformat()}] [DASHBOARD] starting backtest run_id={run_id} cmd={' '.join(cmd)}\n"
            )
            out.flush()
            proc = subprocess.Popen(
                cmd,
                cwd=str(ROOT_DIR),
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=out,
                close_fds=True,
                creationflags=creationflags,
            )
    except Exception as exc:
        return {"ok": False, "error": f"backtest_start_failed: {exc}", "job": _copy_backtest_state()}

    job_id = f"{run_id}-{int(time.time())}"
    started = _now_utc()
    _set_backtest_state(
        running=True,
        job_id=job_id,
        run_id=run_id,
        run_dir=str(Path(output_dir) / run_id),
        progress_pct=1.0,
        stage="queued",
        message="Backtest queued",
        started_at_utc=started.isoformat(),
        finished_at_utc=None,
        process_pid=int(proc.pid),
        return_code=None,
        success=None,
        error=None,
        progress_file=str(progress_file),
        symbols=list(symbols),
        months=int(months),
        days=int(days) if days is not None else None,
        range_unit=str(range_unit),
        range_value=int(range_value),
        timeframe=str(timeframe),
        report_path=None,
    )
    worker = threading.Thread(
        target=_monitor_backtest_job,
        args=(job_id, proc, progress_file),
        daemon=True,
        name=f"backtest-monitor-{run_id}",
    )
    worker.start()
    return {"ok": True, "job": _copy_backtest_state()}


def cancel_backtest_job() -> Dict[str, Any]:
    state = _copy_backtest_state()
    if not bool(state.get("running", False)):
        return {"ok": False, "error": "no_running_backtest", "job": state}
    pid = int(state.get("process_pid") or 0)
    if pid <= 0:
        return {"ok": False, "error": "missing_process_pid", "job": state}
    try:
        if os.name == "nt":
            os.kill(pid, signal.SIGINT)
        else:
            os.kill(pid, signal.SIGTERM)
    except Exception as exc:
        return {"ok": False, "error": f"cancel_failed: {exc}", "job": _copy_backtest_state()}
    _set_backtest_state(message="Backtest cancel signal sent")
    return {"ok": True, "job": _copy_backtest_state()}


def _read_last_candle_time(csv_path: Path) -> Optional[datetime]:
    if not csv_path.exists():
        return None
    try:
        df = pd.read_csv(csv_path, usecols=["time"])
        if df.empty:
            return None
        ts = pd.to_datetime(df["time"].iloc[-1], utc=True, errors="coerce")
        if pd.isna(ts):
            return None
        return ts.to_pydatetime()
    except Exception:
        return None


def _query_rows(db_path: Path, sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
    if not db_path.exists():
        return []
    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        cur = conn.execute(sql, params)
        rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        return rows
    except Exception:
        return []


def _resolve_mt5_credentials() -> Tuple[Optional[Any], Optional[str], Optional[str]]:
    cfg = _load_config_dict()
    mt5_cfg = cfg.get("mt5", {}) if isinstance(cfg, dict) else {}
    secrets = cfg.get("secrets", {}) if isinstance(cfg, dict) else {}
    if not isinstance(mt5_cfg, dict):
        mt5_cfg = {}
    if not isinstance(secrets, dict):
        secrets = {}

    login_val: Any = os.getenv("MT5_LOGIN") or secrets.get("MT5_LOGIN") or mt5_cfg.get("login")
    password_val: Optional[str] = os.getenv("MT5_PASSWORD") or secrets.get("MT5_PASSWORD") or mt5_cfg.get("password")
    server_val: Optional[str] = os.getenv("MT5_SERVER") or secrets.get("MT5_SERVER") or mt5_cfg.get("server")
    if login_val is not None:
        try:
            login_val = int(str(login_val).strip())
        except Exception:
            pass
    return login_val, password_val, server_val


def _resolve_symbols(cfg: Dict[str, Any]) -> List[str]:
    raw = cfg.get("symbols") if isinstance(cfg, dict) else []
    out: List[str] = []
    seen = set()
    for item in (raw or []):
        sym = str(item or "").strip().upper()
        if not sym or sym in seen:
            continue
        seen.add(sym)
        out.append(sym)
    return out


def _normalize_broker_position_row(raw: Any) -> Dict[str, Any]:
    side = str(getattr(raw, "type", "")).upper()
    try:
        import MetaTrader5 as mt5  # type: ignore

        if getattr(raw, "type", None) == getattr(mt5, "POSITION_TYPE_BUY", 0):
            side = "BUY"
        elif getattr(raw, "type", None) == getattr(mt5, "POSITION_TYPE_SELL", 1):
            side = "SELL"
    except Exception:
        pass

    opened_at = None
    try:
        t = getattr(raw, "time", None)
        if t is not None:
            opened_at = datetime.fromtimestamp(float(t), tz=timezone.utc).isoformat()
    except Exception:
        opened_at = None

    return {
        "ticket": getattr(raw, "ticket", None),
        "symbol": getattr(raw, "symbol", None),
        "entry": getattr(raw, "price_open", None),
        "sl": getattr(raw, "sl", None),
        "tp": getattr(raw, "tp", None),
        "volume": getattr(raw, "volume", None),
        "profit": getattr(raw, "profit", None),
        "reason": "broker_live",
        "status": "broker_open",
        "partial_taken": 0,
        "opened_at": opened_at,
        "type": side,
        "direction": side,
    }


def _fetch_broker_snapshot() -> Dict[str, Any]:
    try:
        import MetaTrader5 as mt5  # type: ignore
    except Exception as exc:
        return {
            "available": False,
            "connected": False,
            "error": f"MetaTrader5 import failed: {exc}",
            "positions": [],
            "position_count": 0,
            "account": None,
        }

    login, password, server = _resolve_mt5_credentials()
    connected = False
    error_msg = None
    acct_info: Dict[str, Any] = {}
    positions_out: List[Dict[str, Any]] = []
    try:
        if login is not None and password and server:
            connected = bool(mt5.initialize(login=login, password=password, server=server))
        else:
            connected = bool(mt5.initialize())
        if not connected:
            err = mt5.last_error()
            error_msg = f"initialize failed: {err}"
            return {
                "available": True,
                "connected": False,
                "error": error_msg,
                "positions": [],
                "position_count": 0,
                "account": None,
            }

        raw_acc = mt5.account_info()
        if raw_acc is not None:
            acct_info = {
                "login": getattr(raw_acc, "login", None),
                "server": getattr(raw_acc, "server", None),
                "company": getattr(raw_acc, "company", None),
                "trade_mode": getattr(raw_acc, "trade_mode", None),
                "margin_free": getattr(raw_acc, "margin_free", None),
                "balance": getattr(raw_acc, "balance", None),
                "equity": getattr(raw_acc, "equity", None),
            }

        raw_positions = mt5.positions_get()
        if raw_positions is None:
            raw_positions = []
        positions_out = [_normalize_broker_position_row(p) for p in list(raw_positions)]
        return {
            "available": True,
            "connected": True,
            "error": None,
            "positions": positions_out,
            "position_count": len(positions_out),
            "account": acct_info,
        }
    except Exception as exc:
        return {
            "available": True,
            "connected": False,
            "error": str(exc),
            "positions": [],
            "position_count": 0,
            "account": acct_info or None,
        }
    finally:
        try:
            mt5.shutdown()
        except Exception:
            pass


def get_broker_snapshot(*, force_refresh: bool = False) -> Dict[str, Any]:
    now_ts = time.time()
    with _BROKER_CACHE_LOCK:
        ts = float(_BROKER_CACHE.get("ts", 0.0) or 0.0)
        snap = _BROKER_CACHE.get("snapshot")
        if (not force_refresh) and snap and (now_ts - ts) <= _BROKER_CACHE_TTL_SEC:
            return dict(snap)

    fresh = _fetch_broker_snapshot()
    fresh["snapshot_time"] = datetime.now(timezone.utc).isoformat()
    with _BROKER_CACHE_LOCK:
        _BROKER_CACHE["ts"] = now_ts
        _BROKER_CACHE["snapshot"] = dict(fresh)
    return fresh


def _is_fx_market_open(now_utc: datetime) -> bool:
    dt = now_utc.astimezone(timezone.utc)
    weekday = dt.weekday()  # Monday=0 ... Sunday=6
    hour_float = dt.hour + (dt.minute / 60.0) + (dt.second / 3600.0)
    if weekday == 5:  # Saturday
        return False
    if weekday == 6:  # Sunday opens at 22:00 UTC
        return hour_float >= 22.0
    if weekday == 4:  # Friday closes at 22:00 UTC
        return hour_float < 22.0
    return True


def _active_fx_sessions(now_utc: datetime, *, market_open: bool) -> List[str]:
    if not market_open:
        return []
    dt = now_utc.astimezone(timezone.utc)
    hour_float = dt.hour + (dt.minute / 60.0) + (dt.second / 3600.0)
    windows = [
        ("Sydney", 22.0, 7.0),
        ("Tokyo", 0.0, 9.0),
        ("London", 8.0, 17.0),
        ("NewYork", 13.0, 22.0),
    ]
    active: List[str] = []
    for name, start_h, end_h in windows:
        if start_h < end_h:
            inside = start_h <= hour_float < end_h
        else:
            inside = hour_float >= start_h or hour_float < end_h
        if inside:
            active.append(name)
    return active


def _next_fx_open_utc(now_utc: datetime) -> datetime:
    dt = now_utc.astimezone(timezone.utc)
    weekday = dt.weekday()
    if weekday == 6 and dt.hour < 22:
        return dt.replace(hour=22, minute=0, second=0, microsecond=0)
    if weekday == 5:
        return (dt + timedelta(days=1)).replace(hour=22, minute=0, second=0, microsecond=0)
    if weekday == 4 and dt.hour >= 22:
        return (dt + timedelta(days=2)).replace(hour=22, minute=0, second=0, microsecond=0)

    days_until_sunday = (6 - weekday) % 7
    candidate = (dt + timedelta(days=days_until_sunday)).replace(hour=22, minute=0, second=0, microsecond=0)
    if candidate <= dt:
        candidate = candidate + timedelta(days=7)
    return candidate


def _next_fx_close_utc(now_utc: datetime) -> datetime:
    dt = now_utc.astimezone(timezone.utc)
    friday_close = dt.replace(hour=22, minute=0, second=0, microsecond=0)
    days_to_friday = (4 - dt.weekday()) % 7
    if days_to_friday == 0 and dt >= friday_close:
        days_to_friday = 7
    return (dt + timedelta(days=days_to_friday)).replace(hour=22, minute=0, second=0, microsecond=0)


def _build_market_session_snapshot(now_utc: datetime) -> Dict[str, Any]:
    is_open = _is_fx_market_open(now_utc)
    active_sessions = _active_fx_sessions(now_utc, market_open=is_open)
    next_open = None if is_open else _next_fx_open_utc(now_utc).isoformat()
    next_close = _next_fx_close_utc(now_utc).isoformat()
    weekend_now = now_utc.weekday() in (5, 6)
    return {
        "is_fx_open": bool(is_open),
        "status": "open" if is_open else "closed",
        "active_sessions": active_sessions,
        "next_open_utc": next_open,
        "next_close_utc": next_close,
        "is_weekend_now": bool(weekend_now),
        "server_time_utc": now_utc.astimezone(timezone.utc).isoformat(),
    }


def _fetch_market_watch_snapshot(cfg: Dict[str, Any]) -> Dict[str, Any]:
    now_utc = _now_utc()
    symbols = _resolve_symbols(cfg)
    session = _build_market_session_snapshot(now_utc)

    payload_base = {
        "available": False,
        "connected": False,
        "error": None,
        "requested_symbol_count": len(symbols),
        "price_count": 0,
        "prices": [],
        "account": {},
        "session": session,
        "snapshot_time": now_utc.isoformat(),
    }

    try:
        import MetaTrader5 as mt5  # type: ignore
    except Exception as exc:
        payload_base["error"] = f"MetaTrader5 import failed: {exc}"
        return payload_base

    login, password, server = _resolve_mt5_credentials()
    connected = False
    account: Dict[str, Any] = {}
    rows: List[Dict[str, Any]] = []
    error_msg: Optional[str] = None

    try:
        if login is not None and password and server:
            connected = bool(mt5.initialize(login=login, password=password, server=server))
        else:
            connected = bool(mt5.initialize())

        if not connected:
            error_msg = f"initialize failed: {mt5.last_error()}"
        else:
            raw_acc = mt5.account_info()
            if raw_acc is not None:
                account = {
                    "login": getattr(raw_acc, "login", None),
                    "server": getattr(raw_acc, "server", None),
                    "company": getattr(raw_acc, "company", None),
                    "currency": getattr(raw_acc, "currency", None),
                    "leverage": getattr(raw_acc, "leverage", None),
                    "balance": getattr(raw_acc, "balance", None),
                    "equity": getattr(raw_acc, "equity", None),
                    "profit": getattr(raw_acc, "profit", None),
                    "margin": getattr(raw_acc, "margin", None),
                    "margin_free": getattr(raw_acc, "margin_free", None),
                    "margin_level": getattr(raw_acc, "margin_level", None),
                }

            for symbol in symbols:
                tick = None
                info = None
                try:
                    tick = mt5.symbol_info_tick(symbol)
                    info = mt5.symbol_info(symbol)
                    if tick is None:
                        mt5.symbol_select(symbol, True)
                        tick = mt5.symbol_info_tick(symbol)
                        info = mt5.symbol_info(symbol)
                except Exception:
                    tick = None
                    info = None

                if tick is None:
                    rows.append(
                        {
                            "symbol": symbol,
                            "bid": None,
                            "ask": None,
                            "last": None,
                            "spread_price": None,
                            "spread_points": None,
                            "digits": None,
                            "point": None,
                            "tick_time": None,
                            "ok": False,
                        }
                    )
                    continue

                tick_time = None
                ts_msc = getattr(tick, "time_msc", None)
                ts = getattr(tick, "time", None)
                try:
                    if ts_msc is not None:
                        tick_time = datetime.fromtimestamp(float(ts_msc) / 1000.0, tz=timezone.utc).isoformat()
                    elif ts is not None:
                        tick_time = datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat()
                except Exception:
                    tick_time = None

                bid = float(getattr(tick, "bid", 0.0) or 0.0)
                ask = float(getattr(tick, "ask", 0.0) or 0.0)
                last = float(getattr(tick, "last", 0.0) or 0.0)
                point = float(getattr(info, "point", 0.0) or 0.0) if info is not None else 0.0
                digits = int(getattr(info, "digits", 0) or 0) if info is not None else 0
                spread_price = (ask - bid) if (ask > 0 and bid > 0) else None
                spread_points = (spread_price / point) if (spread_price is not None and point > 0) else None

                rows.append(
                    {
                        "symbol": symbol,
                        "bid": bid if bid > 0 else None,
                        "ask": ask if ask > 0 else None,
                        "last": last if last > 0 else None,
                        "spread_price": spread_price,
                        "spread_points": spread_points,
                        "digits": digits if digits >= 0 else None,
                        "point": point if point > 0 else None,
                        "tick_time": tick_time,
                        "ok": True,
                    }
                )
    except Exception as exc:
        error_msg = str(exc)
    finally:
        try:
            mt5.shutdown()
        except Exception:
            pass

    price_count = sum(1 for r in rows if r.get("ok"))
    return {
        "available": True,
        "connected": bool(connected),
        "error": error_msg,
        "requested_symbol_count": len(symbols),
        "price_count": price_count,
        "prices": rows,
        "account": account,
        "session": session,
        "snapshot_time": _now_utc().isoformat(),
    }


def get_market_watch_snapshot(cfg: Dict[str, Any], *, force_refresh: bool = False) -> Dict[str, Any]:
    now_ts = time.time()
    with _MARKET_WATCH_CACHE_LOCK:
        ts = float(_MARKET_WATCH_CACHE.get("ts", 0.0) or 0.0)
        payload = _MARKET_WATCH_CACHE.get("payload")
        if (not force_refresh) and payload and (now_ts - ts) <= _MARKET_WATCH_CACHE_TTL_SEC:
            return dict(payload)

    fresh = _fetch_market_watch_snapshot(cfg)
    with _MARKET_WATCH_CACHE_LOCK:
        _MARKET_WATCH_CACHE["ts"] = now_ts
        _MARKET_WATCH_CACHE["payload"] = dict(fresh)
    return fresh


def _normalize_history_range(range_key: str) -> str:
    raw = str(range_key or "").strip().lower()
    aliases = {
        "daily": "daily",
        "day": "daily",
        "1d": "daily",
        "3d": "three_day",
        "3day": "three_day",
        "three_day": "three_day",
        "weekly": "weekly",
        "week": "weekly",
        "7d": "weekly",
        "monthly": "monthly",
        "month": "monthly",
        "30d": "monthly",
        "three_month": "three_month",
        "3m": "three_month",
        "90d": "three_month",
        "quarterly": "three_month",
    }
    return aliases.get(raw, "daily")


def _history_days_for_range(range_key: str) -> int:
    normalized = _normalize_history_range(range_key)
    mapping = {
        "daily": 1,
        "three_day": 3,
        "weekly": 7,
        "monthly": 30,
        "three_month": 90,
    }
    return int(mapping.get(normalized, 1))


def get_broker_trade_history(range_key: str = "daily", limit: int = 300, *, force_refresh: bool = False) -> Dict[str, Any]:
    normalized_range = _normalize_history_range(range_key)
    lim = max(10, min(5000, int(limit)))
    cache_key = f"{normalized_range}:{lim}"
    now_ts = time.time()

    with _BROKER_HISTORY_CACHE_LOCK:
        cached = _BROKER_HISTORY_CACHE.get(cache_key)
        if (not force_refresh) and cached:
            cached_ts = float(cached.get("ts", 0.0) or 0.0)
            if (now_ts - cached_ts) <= _BROKER_HISTORY_CACHE_TTL_SEC:
                return dict(cached.get("payload") or {})

    days = _history_days_for_range(normalized_range)
    now_utc = _now_utc()
    start_utc = now_utc - timedelta(days=days)

    try:
        import MetaTrader5 as mt5  # type: ignore
    except Exception as exc:
        payload = {
            "ok": False,
            "range": normalized_range,
            "from": start_utc.isoformat(),
            "to": now_utc.isoformat(),
            "count": 0,
            "rows": [],
            "summary": {
                "total_closed": 0,
                "wins": 0,
                "losses": 0,
                "gross_profit": 0.0,
                "gross_loss": 0.0,
                "net_profit": 0.0,
                "profit_factor": None,
                "win_rate_percent": 0.0,
                "avg_win": 0.0,
                "avg_loss": 0.0,
                "expectancy_per_trade": 0.0,
            },
            "error": f"MetaTrader5 import failed: {exc}",
        }
        return payload

    login, password, server = _resolve_mt5_credentials()
    connected = False
    rows: List[Dict[str, Any]] = []
    error_msg: Optional[str] = None
    try:
        if login is not None and password and server:
            connected = bool(mt5.initialize(login=login, password=password, server=server))
        else:
            connected = bool(mt5.initialize())
        if not connected:
            error_msg = f"initialize failed: {mt5.last_error()}"
        else:
            deals = mt5.history_deals_get(start_utc, now_utc)
            if deals is None:
                error_msg = f"history_deals_get failed: {mt5.last_error()}"
                deals = []

            exit_entries = set()
            for attr_name in ("DEAL_ENTRY_OUT", "DEAL_ENTRY_OUT_BY"):
                val = getattr(mt5, attr_name, None)
                if val is not None:
                    exit_entries.add(val)
            if not exit_entries:
                exit_entries = {1, 3}

            type_buy = getattr(mt5, "DEAL_TYPE_BUY", 0)
            type_sell = getattr(mt5, "DEAL_TYPE_SELL", 1)

            for d in list(deals):
                try:
                    entry_val = getattr(d, "entry", None)
                    if entry_val not in exit_entries:
                        continue

                    ts_msc = getattr(d, "time_msc", None)
                    ts = getattr(d, "time", None)
                    closed_at = None
                    if ts_msc is not None:
                        closed_at = datetime.fromtimestamp(float(ts_msc) / 1000.0, tz=timezone.utc).isoformat()
                    elif ts is not None:
                        closed_at = datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat()

                    profit = float(getattr(d, "profit", 0.0) or 0.0)
                    commission = float(getattr(d, "commission", 0.0) or 0.0)
                    swap = float(getattr(d, "swap", 0.0) or 0.0)
                    fee = float(getattr(d, "fee", 0.0) or 0.0)
                    net_profit = profit + commission + swap + fee

                    deal_type = getattr(d, "type", None)
                    if deal_type == type_buy:
                        side = "BUY"
                    elif deal_type == type_sell:
                        side = "SELL"
                    else:
                        side = str(deal_type)

                    rows.append(
                        {
                            "deal_ticket": getattr(d, "ticket", None),
                            "position_id": getattr(d, "position_id", None),
                            "symbol": getattr(d, "symbol", None),
                            "direction": side,
                            "volume": float(getattr(d, "volume", 0.0) or 0.0),
                            "entry_price": None,
                            "exit_price": float(getattr(d, "price", 0.0) or 0.0),
                            "profit": profit,
                            "commission": commission,
                            "swap": swap,
                            "fee": fee,
                            "net_profit": net_profit,
                            "closed_at": closed_at,
                        }
                    )
                except Exception:
                    continue
    except Exception as exc:
        error_msg = str(exc)
    finally:
        try:
            mt5.shutdown()
        except Exception:
            pass

    rows.sort(
        key=lambda x: str(x.get("closed_at") or ""),
        reverse=True,
    )
    summary_rows = list(rows)
    rows = rows[:lim]

    net_values = [float(r.get("net_profit", 0.0) or 0.0) for r in summary_rows]
    wins = [x for x in net_values if x > 0]
    losses = [x for x in net_values if x < 0]
    gross_profit = float(sum(wins))
    gross_loss = float(abs(sum(losses)))
    if gross_loss > 0:
        profit_factor: Optional[float] = gross_profit / gross_loss
        profit_factor_infinite = False
    elif gross_profit > 0:
        profit_factor = None
        profit_factor_infinite = True
    else:
        profit_factor = None
        profit_factor_infinite = False
    total_closed = len(net_values)
    win_rate = (len(wins) / total_closed * 100.0) if total_closed > 0 else 0.0
    avg_win = (gross_profit / len(wins)) if len(wins) > 0 else 0.0
    avg_loss = (abs(sum(losses)) / len(losses)) if len(losses) > 0 else 0.0
    expectancy_per_trade = (float(sum(net_values)) / total_closed) if total_closed > 0 else 0.0

    payload = {
        "ok": bool(connected and error_msg is None),
        "range": normalized_range,
        "from": start_utc.isoformat(),
        "to": now_utc.isoformat(),
        "count": len(rows),
        "rows": rows,
        "summary": {
            "total_closed": total_closed,
            "wins": len(wins),
            "losses": len(losses),
            "gross_profit": gross_profit,
            "gross_loss": gross_loss,
            "net_profit": float(sum(net_values)),
            "profit_factor": profit_factor,
            "profit_factor_infinite": profit_factor_infinite,
            "win_rate_percent": win_rate,
            "avg_win": float(avg_win),
            "avg_loss": float(avg_loss),
            "expectancy_per_trade": float(expectancy_per_trade),
        },
        "error": error_msg,
    }

    with _BROKER_HISTORY_CACHE_LOCK:
        _BROKER_HISTORY_CACHE[cache_key] = {"ts": now_ts, "payload": dict(payload)}

    return payload


def get_health_status() -> Dict[str, Any]:
    lines = _read_tail_lines(LOG_PATH, limit=1500)
    last_log_time: Optional[datetime] = None
    last_heartbeat_time: Optional[datetime] = None
    for line in lines:
        ts = _parse_log_time(line)
        if ts is not None:
            last_log_time = ts
        if "[HEARTBEAT] Scan complete:" in line:
            hb_ts = _parse_log_time(line)
            if hb_ts is not None:
                last_heartbeat_time = hb_ts

    now = _now_utc()
    hb_age_sec: Optional[float] = None
    if last_heartbeat_time is not None:
        hb_age_sec = max(0.0, (now - last_heartbeat_time).total_seconds())
    log_age_sec: Optional[float] = None
    if last_log_time is not None:
        log_age_sec = max(0.0, (now - last_log_time).total_seconds())

    status = "ok"
    if not LOG_PATH.exists():
        status = "error"
    elif hb_age_sec is None:
        status = "warn"
    elif hb_age_sec > 360:
        status = "warn"

    broker = get_broker_snapshot(force_refresh=False)

    return {
        "status": status,
        "log_file_exists": LOG_PATH.exists(),
        "bot_db_exists": BOT_DB_PATH.exists(),
        "state_db_exists": STATE_DB_PATH.exists(),
        "config_exists": CONFIG_PATH.exists(),
        "last_log_time": last_log_time.isoformat() if last_log_time else None,
        "last_heartbeat_time": last_heartbeat_time.isoformat() if last_heartbeat_time else None,
        "log_age_sec": log_age_sec,
        "heartbeat_age_sec": hb_age_sec,
        "broker_connected": bool(broker.get("connected", False)),
        "broker_open_positions": int(broker.get("position_count", 0) or 0),
        "broker_error": broker.get("error"),
    }


def get_data_layer_status(cfg: Dict[str, Any]) -> LayerStatus:
    tf_cfg = resolve_timeframes(cfg)
    symbols = [str(s).upper() for s in (cfg.get("symbols") or [])]
    trend_tf = str(tf_cfg.get("trend_tf") or "H4").upper()
    entry_tf = str(tf_cfg.get("entry_tf") or "M15").upper()
    tfs: List[str] = [trend_tf, entry_tf]
    if bool(tf_cfg.get("confirm_tf_enabled", False)):
        tfs.append(str(tf_cfg.get("confirm_tf") or "H1").upper())

    now = _now_utc()
    per_tf: Dict[str, Dict[str, Any]] = {}
    stale_samples: List[Dict[str, Any]] = []
    for tf in sorted(set(tfs)):
        tf_minutes = _tf_to_minutes(tf)
        fresh_limit = tf_minutes * 3
        files_ok = 0
        stale = 0
        missing = 0
        max_age = None
        for symbol in symbols:
            path = DATA_HISTORY_DIR / f"{symbol}_{tf}.csv"
            ts = _read_last_candle_time(path)
            if ts is None:
                missing += 1
                continue
            files_ok += 1
            age_min = max(0.0, (now - ts).total_seconds() / 60.0)
            max_age = age_min if max_age is None else max(max_age, age_min)
            if age_min > fresh_limit:
                stale += 1
                if len(stale_samples) < 20:
                    stale_samples.append(
                        {
                            "symbol": symbol,
                            "timeframe": tf,
                            "age_minutes": round(age_min, 1),
                            "fresh_limit_minutes": fresh_limit,
                        }
                    )
        per_tf[tf] = {
            "symbols_total": len(symbols),
            "files_ok": files_ok,
            "missing": missing,
            "stale": stale,
            "fresh_limit_minutes": fresh_limit,
            "max_age_minutes": round(max_age, 1) if max_age is not None else None,
        }

    total_stale = sum(int(v.get("stale", 0)) for v in per_tf.values())
    total_missing = sum(int(v.get("missing", 0)) for v in per_tf.values())
    status = "ok"
    if total_missing > 0 or total_stale > 0:
        status = "warn"
    summary = f"{len(symbols)} symbols | missing={total_missing} | stale={total_stale}"
    return LayerStatus(
        name="data_layer",
        status=status,
        summary=summary,
        details={"timeframes": per_tf, "stale_samples": stale_samples},
    )


def _scan_log_counters(lines: List[str]) -> Dict[str, Any]:
    counts = Counter()
    recent_errors: List[str] = []
    for line in lines:
        up = line.upper()
        # Support both legacy underscore tags and current bracketed tags.
        if ("SIGNAL_DETECTED" in up) or ("SIGNAL DETECTED" in up):
            counts["signal_detected"] += 1
        if ("SIGNAL_ACCEPTED" in up) or ("SIGNAL ACCEPTED" in up) or ("SIGNAL READY" in up):
            counts["signal_accepted"] += 1
        if ("SIGNAL_REJECTED" in up) or ("SIGNAL REJECTED" in up) or ("; REJECTING" in up):
            counts["signal_rejected"] += 1
        if "ERROR:" in up or " EXCEPTION" in up or "TRACEBACK" in up:
            counts["errors"] += 1
            if len(recent_errors) < 20:
                recent_errors.append(line)
        if "RISK_CALC_" in up:
            counts["risk_rejects"] += 1
        if "INVALID_LEVELS_" in up:
            counts["invalid_levels_rejects"] += 1
    return {"counts": dict(counts), "recent_errors": recent_errors}


def get_signal_layer_status(cfg: Dict[str, Any]) -> LayerStatus:
    lines = _read_tail_lines(LOG_PATH, limit=3000)
    log_scan = _scan_log_counters(lines)
    db_count = _query_rows(BOT_DB_PATH, "SELECT COUNT(*) AS c FROM signals")
    total_signals_db = int(db_count[0]["c"]) if db_count else 0
    last_signals = _query_rows(
        BOT_DB_PATH,
        "SELECT pair, timeframe, side, price, timestamp, confidence FROM signals ORDER BY timestamp DESC LIMIT 5",
    )
    counts = log_scan["counts"]
    status = "ok"
    if counts.get("signal_detected", 0) == 0 and total_signals_db == 0:
        status = "warn"
    summary = (
        f"log detected={counts.get('signal_detected', 0)} | "
        f"accepted={counts.get('signal_accepted', 0)} | rejected={counts.get('signal_rejected', 0)}"
    )
    return LayerStatus(
        name="signal_layer",
        status=status,
        summary=summary,
        details={
            "log_counts": counts,
            "signals_in_db": total_signals_db,
            "last_signals": last_signals,
        },
    )


def get_execution_layer_status() -> LayerStatus:
    ctrl = read_control_state()
    mode = str(ctrl.get("mode", "live") or "live").strip().lower()
    if mode not in ("live", "shadow"):
        mode = "live"

    broker = get_broker_snapshot(force_refresh=False)
    broker_positions = list(broker.get("positions") or [])
    open_state_rows = _query_rows(
        STATE_DB_PATH,
        "SELECT ticket, symbol, entry, sl, tp, volume, status, opened_at FROM open_trades ORDER BY opened_at DESC",
    )
    open_db_rows = _query_rows(
        BOT_DB_PATH,
        "SELECT trade_id, pair, timeframe, entry_price, status, opened_at FROM trades WHERE status IN ('open','active') ORDER BY opened_at DESC LIMIT 100",
    )
    pnl_24h_rows = _query_rows(
        BOT_DB_PATH,
        "SELECT COUNT(*) AS closed_count, COALESCE(SUM(profit), 0.0) AS pnl "
        "FROM trades WHERE closed_at IS NOT NULL AND closed_at >= ?",
        ((_now_utc() - timedelta(hours=24)).isoformat(),),
    )
    closed_count = int(pnl_24h_rows[0]["closed_count"]) if pnl_24h_rows else 0
    pnl_24h = float(pnl_24h_rows[0]["pnl"]) if pnl_24h_rows else 0.0

    def _is_sim_ticket(row: Dict[str, Any]) -> bool:
        ticket = str(row.get("ticket") or "").strip().lower()
        return bool(ticket.startswith("sim-"))

    local_rows_effective = list(open_state_rows)
    if mode == "live":
        local_rows_effective = [r for r in open_state_rows if not _is_sim_ticket(r)]

    if mode == "shadow":
        open_display_rows = local_rows_effective
    elif bool(broker.get("connected", False)):
        open_display_rows = broker_positions
    else:
        open_display_rows = local_rows_effective

    stale_local_count = 0
    if bool(broker.get("connected", False)):
        stale_local_count = max(0, len(local_rows_effective) - len(broker_positions))

    summary = (
        f"mode={mode} | "
        f"open_display={len(open_display_rows)} | "
        f"open_live_broker={len(broker_positions)} | "
        f"local_state_cache={len(local_rows_effective)} | "
        f"bot_db_open={len(open_db_rows)} | stale_local={stale_local_count} | "
        f"closed_24h={closed_count} | pnl_24h={pnl_24h:.2f}"
    )
    status = "ok"
    if len(local_rows_effective) != len(open_db_rows):
        status = "warn"
    if mode == "live" and bool(broker.get("connected", False)) and len(broker_positions) != len(local_rows_effective):
        status = "warn"

    return LayerStatus(
        name="execution_layer",
        status=status,
        summary=summary,
        details={
            "open_trades_broker": broker_positions[:50],
            "open_trades_state_db": local_rows_effective[:50],
            "open_trades_display": open_display_rows[:50],
            "open_trades_bot_db": open_db_rows[:50],
            "closed_trades_24h": closed_count,
            "pnl_24h": pnl_24h,
            "broker_connected": bool(broker.get("connected", False)),
            "broker_error": broker.get("error"),
            "stale_local_count": stale_local_count,
            "mode": mode,
        },
    )


def get_exception_layer_status() -> LayerStatus:
    lines = _read_tail_lines(LOG_PATH, limit=4000)
    error_lines = [ln for ln in lines if ("ERROR:" in ln.upper() or "TRACEBACK" in ln.upper())]
    status = "ok" if len(error_lines) == 0 else "warn"
    return LayerStatus(
        name="exception_layer",
        status=status,
        summary=f"errors_recent={len(error_lines)}",
        details={"recent_errors": error_lines[-40:]},
    )


def get_dashboard_snapshot() -> Dict[str, Any]:
    cfg = _load_config_dict()
    health = get_health_status()
    control = get_robot_control_status()
    market = get_market_watch_snapshot(cfg, force_refresh=False)
    layers = [
        get_data_layer_status(cfg),
        get_signal_layer_status(cfg),
        get_execution_layer_status(),
        get_exception_layer_status(),
    ]
    return {
        "timestamp": _now_utc().isoformat(),
        "health": health,
        "control": control,
        "market": market,
        "layers": [
            {
                "name": layer.name,
                "status": layer.status,
                "summary": layer.summary,
                "details": layer.details,
            }
            for layer in layers
        ],
    }


def list_recent_signals(limit: int = 100) -> List[Dict[str, Any]]:
    return _query_rows(
        BOT_DB_PATH,
        "SELECT signal_id, pair, timeframe, side, price, timestamp, confidence FROM signals "
        "ORDER BY timestamp DESC LIMIT ?",
        (max(1, int(limit)),),
    )


def list_open_trades(limit: int = 200) -> List[Dict[str, Any]]:
    lim = max(1, int(limit))
    ctrl = read_control_state()
    mode = str(ctrl.get("mode", "live") or "live").strip().lower()
    if mode not in ("live", "shadow"):
        mode = "live"
    broker = get_broker_snapshot(force_refresh=False)
    broker_rows = list(broker.get("positions") or [])
    state_rows = _query_rows(
        STATE_DB_PATH,
        "SELECT ticket, symbol, entry, sl, tp, volume, reason, status, partial_taken, opened_at, "
        "NULL AS type, NULL AS direction, NULL AS profit "
        "FROM open_trades ORDER BY opened_at DESC LIMIT ?",
        (lim,),
    )
    if mode == "shadow":
        return state_rows[:lim]

    if broker.get("connected", False):
        return broker_rows[:lim]

    filtered = []
    for row in state_rows:
        ticket = str(row.get("ticket") or "").strip().lower()
        if ticket.startswith("sim-"):
            continue
        filtered.append(row)
    return filtered[:lim]


def list_recent_trades(limit: int = 200) -> List[Dict[str, Any]]:
    return _query_rows(
        BOT_DB_PATH,
        "SELECT trade_id, pair, timeframe, entry_price, exit_price, status, opened_at, closed_at, profit "
        "FROM trades ORDER BY opened_at DESC LIMIT ?",
        (max(1, int(limit)),),
    )


def read_logs_tail(lines: int = 400, source: str = "auto") -> Dict[str, Any]:
    src_name, src_path = resolve_log_source(source=source)
    rows = _read_tail_lines(src_path, limit=max(10, int(lines)))
    return {
        "source": src_name,
        "source_path": str(src_path),
        "rows": rows,
        "count": len(rows),
    }


def _read_pid_from_file() -> Optional[int]:
    if not PID_FILE_PATH.exists():
        return None
    try:
        raw = PID_FILE_PATH.read_text(encoding="utf-8").strip()
        if not raw:
            return None
        pid = int(raw)
        if pid <= 0:
            return None
        return pid
    except Exception:
        return None


def _get_pid_commandline(pid: int) -> str:
    try:
        pid_i = int(pid)
    except Exception:
        return ""
    if pid_i <= 0:
        return ""

    if os.name == "nt":
        ps_cmd = (
            f"$p = Get-CimInstance Win32_Process -Filter \\\"ProcessId = {pid_i}\\\" -ErrorAction SilentlyContinue; "
            "if ($p) { $p.CommandLine }"
        )
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                check=False,
                capture_output=True,
                text=True,
                timeout=3,
            )
            return str((out.stdout or "").strip())
        except Exception:
            return ""

    proc_cmd = Path("/proc") / str(pid_i) / "cmdline"
    try:
        raw = proc_cmd.read_bytes()
        return raw.replace(b"\x00", b" ").decode("utf-8", errors="ignore").strip()
    except Exception:
        return ""


def _is_robot_cmdline(cmdline: str) -> bool:
    low_norm = str(cmdline or "").lower().replace("\\", "/")
    if not low_norm:
        return False
    main_name = str(MAIN_ENTRYPOINT.name).lower()
    main_path = str(MAIN_ENTRYPOINT).lower().replace("\\", "/")
    return bool((main_name in low_norm) and (main_path.rsplit("/", 1)[0] in low_norm))


def _list_robot_process_ids() -> List[int]:
    pids: List[int] = []
    if os.name == "nt":
        ps_cmd = (
            "Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | "
            "Where-Object { $_.Name -match 'python' -and $_.CommandLine } | "
            "Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"
        )
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                check=False,
                capture_output=True,
                text=True,
                timeout=5,
            )
            raw = str((out.stdout or "").strip())
            if raw:
                parsed = json.loads(raw)
                rows = parsed if isinstance(parsed, list) else [parsed]
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    cmd = str(row.get("CommandLine") or "")
                    if not _is_robot_cmdline(cmd):
                        continue
                    try:
                        pid_i = int(row.get("ProcessId"))
                    except Exception:
                        continue
                    if pid_i > 0:
                        pids.append(pid_i)
        except Exception:
            return []
    else:
        try:
            out = subprocess.run(
                ["ps", "-eo", "pid=,command="],
                check=False,
                capture_output=True,
                text=True,
                timeout=5,
            )
            for line in str(out.stdout or "").splitlines():
                line = line.strip()
                if not line:
                    continue
                parts = line.split(maxsplit=1)
                if len(parts) != 2:
                    continue
                try:
                    pid_i = int(parts[0])
                except Exception:
                    continue
                cmd = parts[1]
                if _is_robot_cmdline(cmd):
                    pids.append(pid_i)
        except Exception:
            return []
    uniq = sorted({int(p) for p in pids if int(p) > 0})
    return uniq


def get_robot_process_status() -> Dict[str, Any]:
    pidfile_pid = _read_pid_from_file()
    process_pids = _list_robot_process_ids()
    running = bool(process_pids)

    selected_pid: Optional[int] = None
    if pidfile_pid is not None and pidfile_pid in process_pids:
        selected_pid = int(pidfile_pid)
    elif process_pids:
        selected_pid = int(process_pids[0])

    stale_pidfile = bool(pidfile_pid is not None and pidfile_pid not in process_pids)
    if stale_pidfile and PID_FILE_PATH.exists():
        try:
            PID_FILE_PATH.unlink(missing_ok=True)
        except Exception:
            pass

    return {
        "process_running": bool(running),
        "process_pid": int(selected_pid) if selected_pid is not None else None,
        "process_pids": process_pids,
        "process_count": int(len(process_pids)),
        "stale_pidfile": stale_pidfile,
        "pidfile_exists": PID_FILE_PATH.exists(),
        "pidfile_path": str(PID_FILE_PATH),
        "main_entrypoint": str(MAIN_ENTRYPOINT),
        "launcher_log_path": str(LAUNCHER_LOG_PATH),
    }


def _start_robot_process_if_needed() -> Dict[str, Any]:
    status_before = get_robot_process_status()
    if bool(status_before.get("process_running", False)):
        return {
            "started": False,
            "already_running": True,
            "launch_pid": status_before.get("process_pid"),
            "status": status_before,
            "message": "robot process already running",
        }

    if not MAIN_ENTRYPOINT.exists():
        return {
            "started": False,
            "already_running": False,
            "launch_pid": None,
            "status": status_before,
            "message": f"main entrypoint not found: {MAIN_ENTRYPOINT}",
        }

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    creationflags = 0
    if os.name == "nt":
        creationflags = int(getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)) | int(
            getattr(subprocess, "DETACHED_PROCESS", 0)
        )

    launch_pid: Optional[int] = None
    try:
        with LAUNCHER_LOG_PATH.open("a", encoding="utf-8") as out:
            out.write(f"[{datetime.now(timezone.utc).isoformat()}] [DASHBOARD] starting robot process\n")
            out.flush()
            proc = subprocess.Popen(
                [sys.executable, str(MAIN_ENTRYPOINT)],
                cwd=str(ROOT_DIR),
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=out,
                close_fds=True,
                creationflags=creationflags,
            )
            launch_pid = int(proc.pid)
    except Exception as exc:
        return {
            "started": False,
            "already_running": False,
            "launch_pid": launch_pid,
            "status": get_robot_process_status(),
            "message": f"failed starting process: {exc}",
        }

    deadline = time.time() + 8.0
    while time.time() < deadline:
        cur = get_robot_process_status()
        if bool(cur.get("process_running", False)):
            return {
                "started": True,
                "already_running": False,
                "launch_pid": launch_pid,
                "status": cur,
                "message": "robot process started",
            }
        time.sleep(0.25)

    return {
        "started": False,
        "already_running": False,
        "launch_pid": launch_pid,
        "status": get_robot_process_status(),
        "message": "start requested but process not confirmed (check launcher and bot logs)",
    }


def _stop_robot_process_if_running(timeout_sec: float = 8.0) -> Dict[str, Any]:
    status_before = get_robot_process_status()
    pids = [int(p) for p in list(status_before.get("process_pids") or []) if int(p) > 0]
    if not bool(status_before.get("process_running", False)) or not pids:
        return {
            "stopped": False,
            "already_stopped": True,
            "pids": [],
            "status": status_before,
            "message": "robot process is not running",
        }

    stop_errors: List[str] = []
    for pid_i in pids:
        try:
            if os.name == "nt":
                os.kill(pid_i, signal.SIGINT)
            else:
                os.kill(pid_i, signal.SIGTERM)
        except Exception as exc:
            stop_errors.append(f"signal stop failed pid={pid_i}: {exc}")

    deadline = time.time() + max(1.0, float(timeout_sec))
    while time.time() < deadline:
        cur = get_robot_process_status()
        if not bool(cur.get("process_running", False)):
            return {
                "stopped": True,
                "already_stopped": False,
                "pids": pids,
                "status": cur,
                "message": "robot process stopped gracefully",
            }
        time.sleep(0.25)

    # Fallback hard stop.
    for pid_i in pids:
        try:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(pid_i), "/F", "/T"],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                os.kill(pid_i, signal.SIGKILL)
        except Exception as exc:
            stop_errors.append(f"hard stop failed pid={pid_i}: {exc}")

    cur = get_robot_process_status()
    return {
        "stopped": not bool(cur.get("process_running", False)),
        "already_stopped": False,
        "pids": pids,
        "status": cur,
        "message": "robot process hard-stopped" if not bool(cur.get("process_running", False)) else "failed to stop robot process",
        "errors": stop_errors,
    }


def get_robot_control_status() -> Dict[str, Any]:
    state = read_control_state()
    mode = str(state.get("mode", "live") or "live").strip().lower()
    state["mode"] = mode if mode in ("live", "shadow") else "live"
    state["control_file"] = get_control_file_path()
    state["control_file_exists"] = Path(get_control_file_path()).exists()
    proc = get_robot_process_status()
    state.update(proc)
    return state


def set_robot_enabled(
    enabled: bool,
    *,
    updated_by: str = "dashboard",
    reason: Optional[str] = None,
    mode: Optional[str] = None,
) -> Dict[str, Any]:
    mode_norm = None
    if mode is not None:
        raw_mode = str(mode or "live").strip().lower()
        mode_norm = raw_mode if raw_mode in ("live", "shadow") else "live"
    state = write_control_state(enabled=bool(enabled), updated_by=updated_by, reason=reason, mode=mode_norm)
    mode_eff = str(state.get("mode", "live") or "live").strip().lower()
    state["mode"] = mode_eff if mode_eff in ("live", "shadow") else "live"
    state["control_file"] = get_control_file_path()
    state["control_file_exists"] = Path(get_control_file_path()).exists()
    if bool(enabled):
        state["start_action"] = _start_robot_process_if_needed()
    else:
        state["stop_action"] = _stop_robot_process_if_running()
    state.update(get_robot_process_status())
    return state
