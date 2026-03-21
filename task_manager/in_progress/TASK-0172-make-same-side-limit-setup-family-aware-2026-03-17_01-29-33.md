- ID: TASK-0172
- Title: Make same-side open-position limit setup-family aware
- Status: in_progress
- Priority: critical
- Dependencies: [TASK-0165, TASK-0171]
- Created At: 2026-03-17 01:29:33
- Updated At: 2026-03-17 01:29:33

## Summary
- Replace the coarse same-side open-position lock with a setup-family-aware limit in backtest execution.

## Context
- After fixing `D1_RANGE` and Ghost weekend gaps, the next dominant throughput blocker became:
- `OPEN_POSITION_SAME_SIDE_LIMIT = 58`
- The current lock only looks at `symbol + side`, even though pending orders already carry:
- `signal_key`
- `setup_type`
- `setup_level_bucket`
- This hides distinct same-side opportunity families behind one open trade.

## Scope
- In scope:
- store setup-family metadata on open positions
- change same-side blocking from global side count to same-family count
- keep existing scale-in checks scoped to the same family
- add regression coverage
- rerun the one-month USDJPY pre-war window
- Out of scope:
- quality tuning
- confidence threshold tuning
- live MT5 execution redesign

## Constraints
- No blind increase of same-side position caps.
- No weakening of existing scale-in quality gates.

## Assumptions
- Different same-side setup families should not block each other.
- Repeated entries from the same family should still respect the existing per-family cap and scale-in gates.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted unit tests for family matching and counting
- one-month USDJPY rerun
- Before/after comparison required: yes
- If yes, compare:
- accepted signals
- executed trades
- `OPEN_POSITION_SAME_SIDE_LIMIT` / family-block reasons
- profit factor
- Tests or commands to run:
- `python -m pytest tests/test_backtest_same_side_family_gate.py tests/test_strategy_blueprint_runtime_bridge.py`
- `python backtest/run_backtest.py --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label task0172_family_aware_same_side --symbols USDJPY --output-dir backtest/output --run-id task0172_prewar_1m_20260317_012933 --log-level WARNING --skip-post-backtest`
- Behavior that must remain unchanged:
- same-family duplicates must still be capped

## Expected Output / Changed Files
- Files expected to change:
- `backtest/run_backtest.py`
- `task_manager/index.md`
- Files expected to be created:
- `tests/test_backtest_same_side_family_gate.py`
- this task file
- Files that must remain unchanged:
- `core/itee/*`
- `core/avandra_v9/*`
- `core/sl_finder_ghost/*`

## Risks / Regression Watch
- Possible failure modes:
- allowing unrelated pending orders to overstack risk
- losing same-family duplicate protection
- Sensitive logic that needs extra review:
- signal scheduling loop
- pending-order execution loop
- Rollback or containment note:
- keep the family key based on existing `signal_key/setup_type/setup_level_bucket`

## Execution Notes
- Suggested implementation path:
- add helpers to derive and compare setup family
- attach family metadata to open positions
- use same-family counts instead of symbol-side counts
- Code areas to inspect first:
- `backtest/run_backtest.py`
- Important references:
- `TASK-0165`
- `TASK-0171`

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.
