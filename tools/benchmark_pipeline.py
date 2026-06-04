"""Repeatable live/backtest pipeline benchmarks (TASK-0284)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

DEFAULT_BACKTEST_PROFILE = os.path.join(
    BASE_DIR, "config", "profiles", "blueprint_v2_active_fast.yaml"
)


def _benchmark_dir() -> str:
    out = os.path.join(BASE_DIR, "runtime", "benchmarks")
    os.makedirs(out, exist_ok=True)
    return out


def _write_result(payload: Dict[str, Any], prefix: str) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    path = os.path.join(_benchmark_dir(), f"{prefix}_{ts}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, default=str)
    return path


def benchmark_live(*, skip_mt5: bool = True, verbose: bool = False, max_symbols: int | None = None) -> Dict[str, Any]:
    from core import config_loader
    from core.mt5_manager import init_engine
    import main as main_mod

    cfg = config_loader.config.load() or {}
    symbols = list(cfg.get("symbols") or [])
    if max_symbols is not None and max_symbols > 0:
        symbols = symbols[: int(max_symbols)]

    t0 = time.perf_counter()
    engine = init_engine(skip_mt5, BASE_DIR)
    t_init = time.perf_counter() - t0

    t1 = time.perf_counter()
    sent = int(main_mod.run_cycle(engine, symbols, verbose=verbose))
    t_cycle = time.perf_counter() - t1

    payload = {
        "mode": "live_cycle",
        "skip_mt5": bool(skip_mt5),
        "symbols_count": len(symbols),
        "symbols": symbols,
        "signals_sent": sent,
        "timings_sec": {
            "init_engine": round(t_init, 4),
            "run_cycle_total": round(t_cycle, 4),
            "total": round(t_init + t_cycle, 4),
        },
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    payload["output_path"] = _write_result(payload, "live_cycle")
    return payload


def benchmark_backtest(
    *,
    config_path: str = DEFAULT_BACKTEST_PROFILE,
    symbols: str = "USDJPY",
    days: int = 7,
) -> Dict[str, Any]:
    from backtest.run_backtest import parse_args, run_backtest

    argv = [
        "--config-path",
        config_path,
        "--symbols",
        symbols,
        "--days",
        str(int(days)),
        "--skip-post-backtest",
        "--log-level",
        "WARNING",
    ]
    old_argv = sys.argv
    sys.argv = ["benchmark_pipeline.py", *argv]
    try:
        args = parse_args()
    finally:
        sys.argv = old_argv

    t0 = time.perf_counter()
    result = run_backtest(args)
    elapsed = time.perf_counter() - t0
    summary = result.get("summary", {}) if isinstance(result, dict) else {}
    runtime_stats = result.get("runtime_flow_stats", {}) if isinstance(result, dict) else {}

    payload = {
        "mode": "backtest_smoke",
        "config_path": config_path,
        "symbols": symbols,
        "days": int(days),
        "run_dir": result.get("run_dir") if isinstance(result, dict) else None,
        "total_trades": summary.get("total_trades"),
        "bars_processed": runtime_stats.get("bars_processed"),
        "blueprint_generation_calls": runtime_stats.get("blueprint_generation_calls"),
        "timings_sec": {"backtest_total": round(elapsed, 4)},
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    payload["output_path"] = _write_result(payload, "backtest_smoke")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="TomcatBot pipeline benchmark runner")
    parser.add_argument("--mode", choices=("live", "backtest", "all"), default="all")
    parser.add_argument("--skip-mt5", action="store_true", default=True)
    parser.add_argument("--with-mt5", action="store_true", help="Use live MT5 for benchmark (slow)")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--max-symbols", type=int, default=0, help="Limit live symbols (0=all)")
    parser.add_argument("--backtest-days", type=int, default=7)
    parser.add_argument("--backtest-config", type=str, default=DEFAULT_BACKTEST_PROFILE)
    parser.add_argument("--backtest-symbols", type=str, default="USDJPY")
    args = parser.parse_args()

    skip_mt5 = not bool(args.with_mt5)
    max_symbols = int(args.max_symbols) if int(args.max_symbols) > 0 else None
    results: List[Dict[str, Any]] = []

    if args.mode in ("live", "all"):
        results.append(
            benchmark_live(skip_mt5=skip_mt5, verbose=bool(args.verbose), max_symbols=max_symbols)
        )
    if args.mode in ("backtest", "all"):
        results.append(
            benchmark_backtest(
                config_path=str(args.backtest_config),
                symbols=str(args.backtest_symbols),
                days=int(args.backtest_days),
            )
        )

    print(json.dumps(results, indent=2, default=str))


if __name__ == "__main__":
    main()
