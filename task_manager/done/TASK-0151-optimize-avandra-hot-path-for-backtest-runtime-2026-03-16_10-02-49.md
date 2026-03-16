# TASK-0151

- ID: TASK-0151
- Title: Optimize Avandra hot path for backtest runtime
- Status: done
- Priority: critical
- Dependencies: [TASK-0148]
- Created At: 2026-03-16 10:02:49
- Updated At: 2026-03-16 10:09:37

## Summary
- Reduce the runtime cost of the Avandra stage in the active blueprint path without changing strategy behavior.

## Context
- After the ITEE cache landed in TASK-0148, stage profiling showed `Avandra` became the slowest stage in the blueprint pipeline.
- The current runtime bridge appears to convert blueprint candles into dictionaries before Avandra converts them back into its own candle model again.

## Scope
- In scope:
- Inspect the active Avandra invocation path.
- Remove low-value conversion work on the hot path.
- Add regression coverage for the accepted input contract.
- Re-run focused validation and a smoke backtest with stage profiling.
- Out of scope:
- Strategy tuning, filter loosening, or profitability-target changes.

## Done Criteria
- [x] A measurable Avandra hot-path optimization is implemented.
- [x] Covered behavior remains unchanged.
- [x] Validation steps and before/after timing are recorded.

## Result
- Removed the extra `runtime Candle -> dict` conversion on the Avandra hot path.
- Extended `core.avandra_v9.models.Candle.from_obj` so Avandra accepts attribute-style candle payloads with `timestamp` or `ts_utc`.
- Added regression coverage for both the Avandra input contract and the runtime bridge handoff.
- Validation:
- `python -m pytest tests/test_avandra_gap_validation.py tests/test_avandra_golden_fixture.py tests/test_avandra_indicators.py tests/test_avandra_poi_priority.py tests/test_avandra_scoring.py tests/test_avandra_sessions_asia_core.py tests/test_avandra_sweep_displacement_delta.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: `26 passed`
- Smoke backtest on the same `USDJPY` 2026-02-24..2026-02-27 window:
- Before run: `usdjpy_stage_trace_smoke_cache_20260316_0949`
- After run: `usdjpy_stage_trace_smoke_avandra_20260316_1007`
- Avandra total stage time: `12244.541 ms -> 9818.538 ms` (`19.81%` faster)
- Avandra average stage time: `31.887 ms -> 25.569 ms`
- Blueprint generation total time: `55332.708 ms -> 48412.729 ms` (`12.51%` faster)
- Blueprint generation average time: `144.096 ms -> 126.075 ms`
- Trades: `7 -> 7`
- Profit factor: `1.4249 -> 1.4249`
- Trade journal diff on core fields: `no differences`
- Measured wall time for the new smoke run: `67.892 s`
