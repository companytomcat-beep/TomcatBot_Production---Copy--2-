"""Per-symbol runtime config profile resolver.

This module applies optional symbol-specific overrides without mutating the
shared base config dict. Profiles are OFF by default and only active when
`strategy.symbol_profiles_enabled` is true.
"""

from __future__ import annotations

from copy import deepcopy
import re
from typing import Any, Dict, Iterable, Optional


_PROFILE_SECTION_KEYS = {
    "strategy",
    "risk",
    "execution",
    "strategy_blueprint",
    "modules",
    "itee",
    "avandra",
    "ghost_sl",
    "wall_hunter",
    "ai",
    "logging",
    "backtest",
}


def _norm_symbol_key(symbol: Any) -> str:
    raw = str(symbol or "").strip().upper()
    if not raw:
        return ""
    return re.sub(r"[^A-Z0-9]", "", raw)


def _symbol_candidates(symbol: Any) -> Iterable[str]:
    raw = str(symbol or "").strip().upper()
    norm = _norm_symbol_key(raw)
    out = []
    if raw:
        out.append(raw)
    if norm and norm != raw:
        out.append(norm)
    # Common broker suffix forms: XAUUSD.m, EURUSD_pro, etc.
    head = re.split(r"[.\-_/:]+", raw)[0] if raw else ""
    head_norm = _norm_symbol_key(head)
    if head and head not in out:
        out.append(head)
    if head_norm and head_norm not in out:
        out.append(head_norm)
    # Common FX/metal 6-letter base extracted from normalized key.
    m6 = re.match(r"^([A-Z]{6})", norm or "")
    if m6:
        base6 = m6.group(1)
        if base6 not in out:
            out.append(base6)
    return out


def _deep_merge_dict(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge_dict(out.get(k, {}), v)
        else:
            out[k] = deepcopy(v)
    return out


def get_symbol_profile(cfg: Dict[str, Any], symbol: str) -> Dict[str, Any]:
    if not isinstance(cfg, dict):
        return {}
    strategy_cfg = cfg.get("strategy", {})
    if not isinstance(strategy_cfg, dict):
        return {}
    if not bool(strategy_cfg.get("symbol_profiles_enabled", False)):
        return {}
    profiles = strategy_cfg.get("symbol_profiles", {})
    if not isinstance(profiles, dict):
        return {}
    for key in _symbol_candidates(symbol):
        prof = profiles.get(key)
        if isinstance(prof, dict):
            return deepcopy(prof)
    return {}


def apply_symbol_profile(cfg: Dict[str, Any], symbol: str) -> Dict[str, Any]:
    if not isinstance(cfg, dict):
        return {}
    profile = get_symbol_profile(cfg, symbol)
    if not profile:
        return cfg
    if isinstance(profile.get("enabled"), bool) and not bool(profile.get("enabled")):
        return cfg

    out = deepcopy(cfg)

    # Sectioned profile: {"strategy": {...}, "risk": {...}, ...}
    has_sections = any(k in _PROFILE_SECTION_KEYS for k in profile.keys())
    if has_sections:
        for sec in _PROFILE_SECTION_KEYS:
            sec_patch = profile.get(sec)
            if not isinstance(sec_patch, dict):
                continue
            base_sec = out.get(sec, {})
            if not isinstance(base_sec, dict):
                base_sec = {}
            out[sec] = _deep_merge_dict(base_sec, sec_patch)
        return out

    # Flat profile defaults to strategy overrides for convenience.
    strategy_base = out.get("strategy", {})
    if not isinstance(strategy_base, dict):
        strategy_base = {}
    out["strategy"] = _deep_merge_dict(strategy_base, profile)
    return out


def build_symbol_cfg_map(cfg: Dict[str, Any], symbols: Iterable[str]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for sym in symbols or []:
        key = str(sym or "").strip().upper()
        if not key:
            continue
        out[key] = apply_symbol_profile(cfg, key)
    return out
