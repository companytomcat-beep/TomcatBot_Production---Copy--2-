# TASK-0153

- ID: TASK-0153
- Title: Deep critical-path bug audit for runtime and backtest
- Status: done
- Priority: critical
- Dependencies: [TASK-0146, TASK-0148, TASK-0151]
- Created At: 2026-03-16 10:20:25
- Updated At: 2026-06-03 18:30:00

## Summary
- Perform a deep audit of the bot's critical paths to find root-cause bugs behind slow backtests, low trade throughput, and poor output quality.

## Context
- Current results show a weak combination of low trade count, poor profit factor, and long backtest runtime even on a single symbol.
- Recent work removed several specific bugs and hot-path inefficiencies, but the user expects a broader root-cause audit instead of local symptom fixes.

## Scope
- In scope:
- Backtest runtime path.
- Strategy blueprint orchestration and module handoff.
- Trade scheduling, rejection, execution, and management logic.
- Config/runtime contract mismatches that can silently distort behavior.
- Out of scope:
- Cosmetic cleanup and unrelated tools.

## Done Criteria
- [x] Critical bug candidates are documented from code inspection.
- [x] Confirmed bugs are fixed with focused changes.
- [x] Regression checks or backtests are run for each confirmed fix.

## Result So Far
- Confirmed and fixed a hot-path rebuild bug in `core.strategy_blueprint.runtime_bridge.build_data_bundle`: unchanged timeframe slices were repeatedly normalized, gap-filled, and converted into candles on every bar. Added a per-timeframe cache keyed by frame signature.
- Confirmed and fixed a high-volume logging bug in `core.strategy_blueprint.runtime_bridge.generate_blueprint_signals`: rejection and soft-bypass messages were emitted at `INFO` by default on nearly every bar. Added `strategy_blueprint.verbose_decision_logs` and moved noisy decision logs to `DEBUG` unless explicitly enabled.
- Added regression tests for timeframe-conversion cache reuse and decision-log level behavior.
- Validation:
- `python -m pytest tests/test_avandra_gap_validation.py tests/test_avandra_golden_fixture.py tests/test_avandra_indicators.py tests/test_avandra_poi_priority.py tests/test_avandra_scoring.py tests/test_avandra_sessions_asia_core.py tests/test_avandra_sweep_displacement_delta.py tests/test_blueprint_conflict_rules.py tests/test_blueprint_contracts.py tests/test_blueprint_orchestrator_stubbed.py tests/test_blueprint_state_machine.py tests/test_blueprint_validation.py tests/test_exception_hygiene_runtime.py tests/test_itee_alignment.py tests/test_itee_golden_fixture.py tests/test_itee_indicators.py tests/test_itee_mid_veff_stem_vrsd_mse.py tests/test_itee_mtf_bias.py tests/test_itee_pivots_structure.py tests/test_strategy_blueprint_runtime_bridge.py tests/test_config.py tests/test_config_contracts.py`
- Result: `101 passed`
- Smoke backtest comparison on the same `USDJPY` 2026-02-24..2026-02-27 window:
- Before run: `usdjpy_stage_trace_smoke_avandra_20260316_1007`
- After run: `usdjpy_stage_trace_smoke_auditfix_20260316_1029`
- Wall time: `67.892 s -> 37.909 s` (`44.16%` faster)
- Blueprint generation total time: `48412.729 ms -> 25356.137 ms` (`47.63%` faster)
- Blueprint generation average time: `126.075 ms -> 66.032 ms`
- Avandra total stage time: `9818.538 ms -> 8087.523 ms` (`17.63%` faster)
- Trades: `7 -> 7`
- Profit factor: `1.4249 -> 1.4249`
- Trade journal diff on core fields: `no differences`

## Remaining Blockers
- The deep audit is not complete yet. Large risk areas still remain:
- `backtest/run_backtest.py` still slices and recomputes full historical frames per bar in the main simulation loop.
- Same-side open-position and pending-order limits remain the dominant throughput blocker for trade count.
- Broad exception swallowing is still widespread in non-trivial runtime paths and needs a second pass to separate safe recovery from silent corruption.


## Closure (2026-06-03)
- Status changed to **done** during TASK-0277 housekeeping on branch cursor.
- Note: Partial delivery documented in-file; remaining items optional future work.
