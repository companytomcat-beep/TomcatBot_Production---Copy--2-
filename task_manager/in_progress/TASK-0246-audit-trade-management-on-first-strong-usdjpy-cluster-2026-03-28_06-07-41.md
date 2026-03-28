# Task Record

- ID: TASK-0246
- Title: Audit trade management on first strong USDJPY cluster
- Status: in_progress
- Priority: critical
- Dependencies: [TASK-0245]
- Created At: 2026-03-28 06:07:41
- Updated At: 2026-03-28 06:07:41

## Summary
- Root-cause why the first strong four-module USDJPY cluster on `2026-02-06` closed at break-even instead of reaching target, and repair any execution or management bug that is suppressing edge.

## Context
- TASK-0245 repaired `Wall Hunter` stale-direction logic and unlocked the first strong sell cluster.
- The rerun produced one real trade on `2026-02-06`, but it closed flat because stop management moved too early.
- The next highest-value repair is now in management logic, not setup generation.

## Scope
- In scope:
- inspect post-fill level re-anchoring, break-even, trailing, and time management for the `2026-02-06` sell
- identify whether early neutralization is a bug or an intended but harmful contract
- implement the minimal repair if a bug is confirmed
- rerun the fixed USDJPY month
- Out of scope:
- broad module retuning
- symbol-wide parameter optimization without a root cause

## Constraints
- Changes must stay focused on execution and management logic.
- The strong four-module contract from TASK-0244 must remain intact.

## Assumptions
- The `2026-02-06` sell cluster is currently the cleanest real opportunity for validating execution management.

## Done Criteria
- [ ] The first strong USDJPY cluster is traced from fill to exit.
- [ ] Any confirmed management bug is repaired or explicitly ruled out with evidence.
- [ ] One-month USDJPY rerun is recorded after the fix or audit conclusion.
- [ ] Follow-up path is documented.

## Validation
- Required checks:
- targeted tests around management logic
- one-month USDJPY rerun
- Before/after comparison required: yes
- If yes, compare:
- `task0245_v2_active_fast_prewar_1m_wallstalefix`
- post-fix rerun
- Tests or commands to run:
- `python -m pytest tests/test_trade_guardian.py -q`
- Behavior that must remain unchanged:
- strong four-module setup filtering

## Expected Output / Changed Files
- Files expected to change:
- execution layer management files
- tests
- `task_manager/index.md`
- Files expected to be created:
- rerun outputs
- Files that must remain unchanged:
- module math unless directly required by the management bug

## Risks / Regression Watch
- Possible failure modes:
- delayed break-even may reintroduce larger losses
- re-anchor logic may depend on assumptions used elsewhere
- Sensitive logic that needs extra review:
- post-fill stop adjustment
- break-even trigger
- trailing trigger
- Rollback or containment note:
- keep the change minimal and traceable to the single observed failure mode

## Execution Notes
- Suggested implementation path:
- inspect audit files for the `2026-02-06` sell
- read management code paths for post-fill modification and break-even
- add regression test matching the observed sequence
- rerun month
- Code areas to inspect first:
- `execution_layer/trade_guardian.py`
- `backtest/run_backtest.py`
- `tests/test_trade_guardian.py`
- Important references:
- `backtest/output/task0245_v2_active_fast_prewar_1m_wallstalefix/backtest_trades.csv`
- `backtest/output/task0245_v2_active_smoke_prewar_1m_wallstalefix/management_events.csv`

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.
- If the executor cannot complete the task, the blocker and exact technical reason must be recorded.

## Final Report
- Outcome summary:
- Main findings:
- Validation result:
- Changed files:
- Follow-up or blocker:
