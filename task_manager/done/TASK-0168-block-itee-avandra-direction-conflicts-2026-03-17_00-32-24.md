- ID: TASK-0168
- Title: Block ITEE and Avandra direction conflicts in active blueprint execution
- Status: done
- Priority: critical
- Dependencies: [TASK-0165, TASK-0166, TASK-0167]
- Created At: 2026-03-17 00:32:24
- Updated At: 2026-03-17 00:39:09

## Summary
- Prevent the active blueprint path from accepting setups when ITEE directional bias and AVANDRA execution side point in opposite directions.

## Context
- After TASK-0167, the clean one-month USDJPY rerun still showed accepted BUY signals on `Range_Bearish_Probe` and accepted SELL signals on `Range_Bullish_Probe`.
- That means the active execution path could still accept setups that violated the directional contract implied by ITEE.
- The user explicitly asked to keep hunting technical faults instead of softening filters.

## Scope
- In scope:
- add a hard direction guard in the active runtime path
- add regression coverage for the direction-conflict case
- rerun the clean one-month USDJPY pre-war window
- tighten AVANDRA internal conflict classification so trend-opposed setups are not marked `SET-READY`
- Out of scope:
- threshold tuning
- changing ITEE bias semantics
- changing AVANDRA side-generation model

## Constraints
- No blind filter softening.
- Keep the fix limited to proven direction-conflict leakage.
- Preserve the four-module active contract.

## Assumptions
- `Range_Bullish_Probe` implies expected `BUY`.
- `Range_Bearish_Probe` implies expected `SELL`.
- A setup with opposite execution side should not pass as executable.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted runtime-bridge regression test for ITEE/AVANDRA side mismatch
- targeted AVANDRA regression test for side-opposed aligned trend
- one-month USDJPY pre-war rerun on active clean config
- Before/after comparison required: yes
- If yes, compare:
- accepted conflicting signals
- total trades
- profit factor
- net profit

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `core/avandra_v9/engine.py`
- `tests/test_avandra_golden_fixture.py`
- `task_manager/index.md`
- Files expected to be created:
- this task file

## Risks / Regression Watch
- Possible failure modes:
- trade count may collapse if prior throughput was mostly conflict-driven
- a deeper semantic mismatch may remain between ITEE directional probes and AVANDRA side model
- Sensitive logic that needs extra review:
- range-probe behavior in ITEE
- H4-zone side selection in AVANDRA

## Execution Notes
- Start with runtime hard-block because the leak is already proven in active execution.
- Then align AVANDRA status classification so future diagnostics do not label these setups as `SET-READY`.

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Result
- The active runtime path now blocks any setup where ITEE directional bias and the final setup side disagree.
- AVANDRA now also marks aligned-trend-but-opposite-side setups as `CONDITIONAL` instead of `SET-READY`.
- This did not uncover a small edge-case leak; it exposed a structural mismatch.

## Validation Result
- Targeted tests:
- `python -m pytest tests/test_avandra_golden_fixture.py tests/test_avandra_sweep_displacement_delta.py tests/test_blueprint_conflict_rules.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: `31 passed`
- Additional focused rerun after AVANDRA internal fix:
- `python -m pytest tests/test_avandra_golden_fixture.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: `25 passed`
- Syntax validation:
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- `python -m py_compile core/avandra_v9/engine.py tests/test_avandra_golden_fixture.py`
- One-month rerun:
- `backtest/output/task0168_prewar_1m_sideguard_20260317_0040/backtest_report.json`

## Measured Delta
- Reference run before side guard:
- `backtest/output/task0167_prewar_1m_condfix_20260317_0032/backtest_report.json`
- After side guard:
- `backtest/output/task0168_prewar_1m_sideguard_20260317_0040/backtest_report.json`
- total trades: `2 -> 0`
- accepted signals: `3 -> 0`
- profit factor: `0.0 -> n/a`
- net profit: `-47.94 -> 0.0`
- max drawdown pct: `1.43 -> 0.0`
- direction-conflict audit rows surfaced: `301`

## Key Findings
- All previously accepted signals in the post-TASK-0167 run were direction-conflicted:
- `1` accepted `BUY` on `Range_Bearish_Probe`
- `2` accepted `SELL` on `Range_Bullish_Probe`
- Conflict inventory in the corrected one-month run:
- `178` rows: bullish ITEE bias with `SELL` AVANDRA side
- `123` rows: bearish ITEE bias with `BUY` AVANDRA side

## Interpretation
- The new guard did not kill valid throughput; it removed invalid throughput.
- The one-month window now has zero aligned executable setups on the active clean contract.
- The next real blocker is deeper than this guard:
- ITEE directional probes and AVANDRA side-generation are frequently opposite in the same market regimes.

## Changed Files
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `core/avandra_v9/engine.py`
- `tests/test_avandra_golden_fixture.py`
- `task_manager/index.md`
- `task_manager/done/TASK-0168-block-itee-avandra-direction-conflicts-2026-03-17_00-32-24.md`
