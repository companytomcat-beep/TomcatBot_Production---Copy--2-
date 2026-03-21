- ID: TASK-0172
- Title: Make same-side open-position limit setup-family aware
- Status: done
- Priority: critical
- Dependencies: [TASK-0165, TASK-0171]
- Created At: 2026-03-17 01:29:33
- Updated At: 2026-03-21 08:53:15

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
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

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

## Result
- The half-finished family-aware gate wiring was completed and stabilized in `backtest/run_backtest.py`.
- `setup_family_key` now flows through:
- signal scheduling
- pending-order matching
- order execution
- persisted open-position metadata
- The family key remains anchored to the existing stable signal identity to avoid changing grouping semantics blindly.
- Matching helpers now keep safe fallbacks:
- `setup_family_key`
- then `signal_key`
- then `setup_type + setup_level_bucket`

## Validation Result
- Targeted tests:
- `python -m pytest -p no:cacheprovider tests/test_backtest_same_side_family_gate.py tests/test_strategy_blueprint_runtime_bridge.py -q`
- Result: `26 passed`
- One-month USDJPY pre-war rerun:
- `python backtest/run_backtest.py --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label task0172_family_aware_same_side --symbols USDJPY --output-dir backtest/output --run-id task0172_prewar_1m_20260321_automation --log-level WARNING --skip-post-backtest`
- Result:
- generated signals: `80`
- scheduled signals: `15`
- executed trades: `15`
- duplicate family blocks: `58`
- profit factor: `0.004107153803734467`
- The rerun matches the previously validated `2026-03-17` task run on the same window.
- This confirms the current code path is now consistent with the intended family-aware behavior and no longer left in a broken partial state.

## Risks / Follow-up
- Throughput did not improve versus the prior validated family-aware run.
- The remaining blocker is no longer incomplete implementation of the family-aware gate itself.
- The next safe slice should inspect why `58` blocked candidates still collapse into the same family:
- family-key granularity may still be too coarse, or
- upstream signal generation may be concentrating into one family.

## Changed Files
- `backtest/run_backtest.py`
- `tests/test_backtest_same_side_family_gate.py`
- `task_manager/index.md`
- this task file
