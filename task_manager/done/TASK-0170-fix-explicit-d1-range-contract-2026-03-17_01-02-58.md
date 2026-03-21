- ID: TASK-0170
- Title: Fix explicit D1-range contract in active blueprint runtime
- Status: done
- Priority: critical
- Dependencies: [TASK-0165, TASK-0169]
- Created At: 2026-03-17 01:02:58
- Updated At: 2026-03-17 01:12:23

## Summary
- Replace the hidden `D1_RANGE` dead-end with an explicit, deterministic range-regime contract in the active runtime path.

## Context
- The audited one-month USDJPY window showed `D1_RANGE` as the dominant blocker.
- `TASK-0169` proved that many blocked rows were AVANDRA-ready premium/discount traps inside a daily range regime.
- The user asked for a technical fix, not blind filter softening.

## Scope
- In scope:
- implement an explicit `D1_RANGE` acceptance rule in the active blueprint runtime
- keep the rule narrow and deterministic
- add regression coverage
- rerun the audited one-month USDJPY window and compare throughput and quality
- Out of scope:
- threshold tuning without proof
- broad refactors across unrelated modules

## Constraints
- No hidden config bypass.
- No revival of legacy strategy paths.
- The fix must stay inside the active four-module contract.

## Assumptions
- A daily range regime can still produce valid premium/discount AVANDRA traps if the setup is already execution-ready and directionally aligned with the H4 zone.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted tests around `D1_RANGE` acceptance and rejection
- one-month USDJPY pre-war rerun
- Before/after comparison required: yes
- If yes, compare:
- accepted signals
- trade count
- profit factor
- dominant reject reasons
- Tests or commands to run:
- `python -m pytest tests/test_strategy_blueprint_runtime_bridge.py`
- `python backtest/run_backtest.py --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label task0170_explicit_d1_range --symbols USDJPY --output-dir backtest/output --run-id task0170_prewar_1m_20260317_010258 --log-level WARNING --skip-post-backtest`
- Behavior that must remain unchanged:
- non-range directional conflict hard-blocks must still hold

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `task_manager/index.md`
- Files expected to be created:
- this task file
- Files that must remain unchanged:
- module math inside `core/itee/*`
- module math inside `core/avandra_v9/*`

## Risks / Regression Watch
- Possible failure modes:
- admitting low-quality range setups too broadly
- reopening the old hidden soft-bypass behavior under a new name
- Sensitive logic that needs extra review:
- `generate_blueprint_signals`
- Rollback or containment note:
- keep the acceptance rule limited to `D1_RANGE` plus AVANDRA zone-direction alignment and executable status

## Execution Notes
- Suggested implementation path:
- add a narrow helper for explicit range-regime acceptance
- wire it into the ITEE entry gate
- prove it with unit tests and one-month rerun
- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- Important references:
- `TASK-0165`
- `TASK-0169`

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Result
- Implemented a narrow explicit `D1_RANGE` runtime contract in `core/strategy_blueprint/runtime_bridge.py`.
- The contract only accepts a daily-range setup when all of these are true:
- `D1` label is `RANGE`
- ITEE entry reason is exactly `D1_RANGE`
- orchestrator state is already `EXECUTE_READY`
- AVANDRA status is `SET-READY`
- AVANDRA flag reason is `OK`
- AVANDRA side matches H4 zone directionally:
- `BUY` only in `DISCOUNT`
- `SELL` only in `PREMIUM`
- Removed the old config-driven ITEE entry soft-bypass from the active runtime path.
- Added regression coverage in `tests/test_strategy_blueprint_runtime_bridge.py`.

## Validation Result
- `python -m pytest tests/test_strategy_blueprint_runtime_bridge.py`
- Result: `22 passed`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: passed
- One-month rerun:
- `python backtest/run_backtest.py --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label task0170_explicit_d1_range --symbols USDJPY --output-dir backtest/output --run-id task0170_prewar_1m_20260317_010258 --log-level WARNING --skip-post-backtest`
- Result path:
- `backtest/output/task0170_prewar_1m_20260317_010258`

## Before / After
- Compared against:
- `backtest/output/task0169_prewar_1m_scopefix_20260317_0101`
- Trades:
- `2 -> 9`
- Accepted signals:
- `3 -> 46`
- `D1_RANGE` rejections:
- `928 -> 885`
- Profit factor:
- `0.0 -> 0.002099331528654738`
- Net profit:
- `-31.617623967592195 -> -113.490283301609`

## Important Finding
- The fix released the previously blocked `SELL/PREMIUM` range setups:
- before blocked `D1_RANGE + SET-READY`: `43 SELL/PREMIUM + 34 BUY/DISCOUNT`
- after blocked `D1_RANGE + SET-READY`: `34 BUY/DISCOUNT` only
- The remaining blocked `BUY/DISCOUNT` range setups are not blocked by the new range contract.
- They are already in orchestrator state `NO_TRADE` with reason `VETO_DATA_ERROR`.
- Their Ghost snapshot is empty in candle audit, so the next real bottleneck is likely in the stop-loss module execution or its data-error mapping for those buy cases.

## Changed Files
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
