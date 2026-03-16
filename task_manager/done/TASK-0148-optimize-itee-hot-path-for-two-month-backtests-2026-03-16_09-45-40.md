# TASK-0148

- ID: TASK-0148
- Title: Optimize ITEE hot path for two-month backtests
- Status: done
- Priority: critical
- Dependencies: [TASK-0147]
- Created At: 2026-03-16 09:45:40
- Updated At: 2026-03-16 09:53:30

## Summary
- Start debugging the slowest strategy stage in backtest and reduce the runtime cost of repeated ITEE evaluation without changing trade behavior.

## Context
- The new stage profiler showed that `ITEE` is the dominant runtime bottleneck in the active blueprint path.
- Two-month sample runs are still too slow for tight debug loops, so the next work item is a low-risk optimization in the ITEE call path.

## Scope
- In scope:
- Inspect the ITEE invocation path in the blueprint runtime.
- Implement a low-risk optimization that preserves output behavior.
- Add regression tests for behavior and cache/hot-path correctness.
- Validate with tests and at least one sample backtest.
- Out of scope:
- Strategy tuning, filter loosening, or profitability-target changes.

## Done Criteria
- [x] A real hot-path optimization for ITEE is implemented.
- [x] Output behavior remains unchanged for covered regression cases.
- [x] Validation steps and measured outcome are recorded.

## Result
- Implemented a runtime cache for `ITEE` inside the blueprint runtime path, keyed by symbol, active engine function identity, config knobs, and the higher-timeframe candle signature.
- Added cache-hit diagnostics into blueprint runtime stats.
- Added regression coverage proving repeated calls with unchanged `D1/H4/H1` reuse the cached `ITEE` result without changing the signal output.
- Validation:
- `python -m pytest tests/test_strategy_blueprint_runtime_bridge.py tests/test_exception_hygiene_runtime.py tests/test_blueprint_orchestrator_stubbed.py`
- Result: `21 passed`
- Smoke backtest before/after on the same `USDJPY` 2026-02-24..2026-02-27 window:
- Before cache run: `usdjpy_stage_trace_smoke_20260315_1826`
- After cache run: `usdjpy_stage_trace_smoke_cache_20260316_0949`
- ITEE total stage time: `21208.593 ms -> 8734.729 ms`
- ITEE average stage time: `55.231 ms -> 22.747 ms`
- Cache hits / misses: `288 / 96`
- Trade count: `7 -> 7`
- Profit factor: `1.4174 -> 1.4249`
- Interpretation:
- The targeted ITEE bottleneck dropped materially.
- The next dominant runtime stage is now `Avandra`, not `ITEE`.
