"""Ensure experiment configs differ by at most one variable.

Usage:
  python tools/check_single_variable_change.py --base config_a.yaml --candidate config_b.yaml
Exit codes:
  0: pass (0 or 1 changed fields)
  2: fail (>1 changed fields)
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict, List, Tuple

import yaml


def _load_yaml(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Invalid YAML root: {path}")
    return data


def _flatten(node: Any, prefix: str = "") -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if isinstance(node, dict):
        for k, v in node.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            out.update(_flatten(v, key))
    elif isinstance(node, list):
        out[prefix] = list(node)
    else:
        out[prefix] = node
    return out


def compare(base: Dict[str, Any], candidate: Dict[str, Any]) -> List[Tuple[str, Any, Any]]:
    b = _flatten(base)
    c = _flatten(candidate)
    keys = sorted(set(b.keys()) | set(c.keys()))
    changes: List[Tuple[str, Any, Any]] = []
    for k in keys:
        bv = b.get(k, "__MISSING__")
        cv = c.get(k, "__MISSING__")
        if bv != cv:
            changes.append((k, bv, cv))
    return changes


def main() -> int:
    parser = argparse.ArgumentParser(description="Check one-variable experiment rule")
    parser.add_argument("--base", required=True, help="Base YAML file")
    parser.add_argument("--candidate", required=True, help="Candidate YAML file")
    parser.add_argument("--allow", type=int, default=1, help="Allowed changed variables count (default=1)")
    args = parser.parse_args()

    base = _load_yaml(Path(args.base))
    cand = _load_yaml(Path(args.candidate))
    changes = compare(base, cand)

    print(f"Changed fields: {len(changes)}")
    for k, bv, cv in changes[:50]:
        print(f"- {k}: {bv!r} -> {cv!r}")

    return 0 if len(changes) <= int(args.allow) else 2


if __name__ == "__main__":
    raise SystemExit(main())

