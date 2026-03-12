"""Render deterministic backtest commands from baseline pack profile.

This helper does not execute backtests. It only prints reproducible command lines
for manual or automated runs.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

import yaml


def _load_yaml(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Invalid YAML root in {path}")
    return data


def _to_iso(d: datetime) -> str:
    return d.strftime("%Y-%m-%d")


def _normalize_symbols(raw: Any) -> List[str]:
    if not isinstance(raw, list):
        return []
    out: List[str] = []
    for item in raw:
        s = str(item or "").strip().upper()
        if s:
            out.append(s)
    return out


def render_commands(profile_path: Path, *, ref_date: datetime | None = None) -> List[str]:
    data = _load_yaml(profile_path)
    node = data.get("baseline_pack", {})
    if not isinstance(node, dict):
        raise ValueError("Missing baseline_pack in profile")

    symbols = _normalize_symbols(node.get("symbols"))
    windows = node.get("windows", [])
    bt = node.get("backtest", {}) if isinstance(node.get("backtest"), dict) else {}
    timeframe = str(bt.get("timeframe", "H4")).upper()
    initial_balance = float(bt.get("initial_balance", 10000))

    if not symbols:
        raise ValueError("baseline_pack.symbols is empty")
    if not isinstance(windows, list) or not windows:
        raise ValueError("baseline_pack.windows is empty")

    now_utc = ref_date or datetime.now(timezone.utc)
    commands: List[str] = []
    for w in windows:
        if not isinstance(w, dict):
            continue
        lookback_days = int(w.get("lookback_days", 0) or 0)
        label = str(w.get("label", "") or f"w{lookback_days}")
        if lookback_days <= 0:
            continue
        start = now_utc - timedelta(days=lookback_days)
        end = now_utc
        cmd = (
            "python backtest/run_backtest.py "
            f"--symbols \"{','.join(symbols)}\" "
            f"--timeframe {timeframe} "
            f"--start {_to_iso(start)} "
            f"--end {_to_iso(end)} "
            f"--initial-balance {initial_balance:.2f} "
            f"--label {label}"
        )
        commands.append(cmd)
    return commands


def main() -> int:
    parser = argparse.ArgumentParser(description="Render baseline backtest commands")
    parser.add_argument(
        "--profile",
        default="config/profiles/baseline_pack.yaml",
        help="Path to baseline pack yaml profile",
    )
    args = parser.parse_args()

    profile_path = Path(args.profile)
    cmds = render_commands(profile_path)
    print(f"# Baseline commands from: {profile_path}")
    for idx, cmd in enumerate(cmds, start=1):
        print(f"{idx}. {cmd}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

