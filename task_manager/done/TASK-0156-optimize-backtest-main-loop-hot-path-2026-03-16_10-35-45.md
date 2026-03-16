# TASK-0156

- ID: TASK-0156
- Title: Optimize backtest main loop hot path
- Status: done
- Priority: critical
- Dependencies: [TASK-0151, TASK-0153]
- Created At: 2026-03-16 10:35:45
- Updated At: 2026-03-16 10:41:52

## Summary
- Reduce avoidable work inside the main simulation loop in `backtest/run_backtest.py` without changing trading behavior.

## Context
- The previous audit found that the backtest still rebuilds and recomputes too much work per bar even after module-level optimizations.
- The next likely bottleneck is repeated ATR/regime computation, repeated dataframe copying, and redundant per-bar preprocessing in the main loop.

## Scope
- In scope:
- Precompute or cache repeated metrics used per symbol/per bar.
- Remove redundant frame copying or preprocessing in the hot path.
- Fix any obvious loop-level config/runtime mismatch discovered during implementation.
- Out of scope:
- Strategy tuning or throughput-gate loosening.

## Done Criteria
- [x] Main-loop hot path does less repeated work.
- [x] Trading output remains stable on the smoke window.
- [x] Tests and before/after timing are recorded.

## Changes Made
- Added precomputed entry-frame runtime metrics in `backtest/run_backtest.py` for ATR and regime access.
- Removed repeated per-bar dataframe copying in the main loop and switched to lazy history slicing only when position management needs it.
- Removed redundant per-bar `ensure_volume(...)` calls from the hot path by preparing aligned entry data once during bundle build.
- Replaced repeated ATR and regime recomputation in setup invalidation, dedup, and regime gating with cached bundle metrics.
- Fixed a loop-level mismatch where dedup ATR used the global ATR window instead of the symbol-specific ATR window.

## Validation
- `python -m pytest tests/test_backtest_main_loop_metrics.py tests/test_strategy_blueprint_runtime_bridge.py tests/test_backtest_execution_realism.py tests/test_config.py tests/test_config_contracts.py`
- Result: `36 passed`
- Smoke backtest run:
- `python backtest/run_backtest.py --start 2026-02-24 --end 2026-02-27 --window-id PREWAR_SMOKE --label PREWAR_SMOKE --symbols USDJPY --timeframe M15 --run-id usdjpy_stage_trace_smoke_loopfix_20260316_1041 --stage-trace --runtime-profile`
- Wall time improved from `37.909s` to `33.794s` (`10.85%` faster).
- Total blueprint signal-generation time improved from `25356.137ms` to `23624.212ms` (`6.83%` faster).
- Trade journal remained unchanged: `7` trades before and after, with no key-field differences.

## Outputs
- Changed files:
- `backtest/run_backtest.py`
- `tests/test_backtest_main_loop_metrics.py`
- Output report:
- `backtest/output/usdjpy_stage_trace_smoke_loopfix_20260316_1041/backtest_report.json`
