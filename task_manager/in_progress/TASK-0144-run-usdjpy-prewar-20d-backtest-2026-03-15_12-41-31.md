# TASK-0144

- ID: TASK-0144
- Title: Run USDJPY pre-war 20-day backtest
- Status: in_progress
- Priority: high
- Dependencies: [TASK-0134, TASK-0142, TASK-0143]
- Created At: 2026-03-15 12:41:31
- Updated At: 2026-03-15 12:41:31

## Summary
- Run a 20-day pre-war USDJPY backtest with the active config and review the profit factor against the latest shock-window result.

## Context
- The user asked for a shorter pre-war baseline to compare profit factor.
- Current shock-window reference run is `usdjpy_shock_16d_blockaudit_20260315_1238`.

## Scope
- In scope:
- Register the task.
- Run the exact-date backtest for the 20 UTC days before the war start.
- Report profit factor, trade count, and net profit.
- Out of scope:
- Any config or strategy behavior changes.

## Constraints
- No strategy or config tuning in this task.
- Use the active runtime config as-is.

## Assumptions
- Symbol remains `USDJPY`.
- Pre-war 20-day window means `2026-02-08` through `2026-02-27` in UTC.

## Done Criteria
- [ ] Backtest completed successfully.
- [ ] Profit factor extracted from the report.
- [ ] Task manager updated.

## Validation
- Required checks:
- Backtest command exits successfully.
- Before/after comparison required: yes
- If yes, compare:
- Pre-war 20-day result vs latest shock-window result.
- Tests or commands to run:
- `python backtest/run_backtest.py ...`
- Behavior that must remain unchanged:
- Active config must stay unchanged.

## Expected Output / Changed Files
- Files expected to change:
- task_manager/index.md
- Files expected to be created:
- backtest/output/usdjpy_prewar_20d_*
- Files that must remain unchanged:
- config/config.yaml

## Risks / Regression Watch
- Possible failure modes:
- Historical data gaps or run timeout.
- Sensitive logic that needs extra review:
- Date window alignment in UTC.
- Rollback or containment note:
- No rollback should be needed because this task is read-only on strategy behavior.

## Execution Notes
- Suggested implementation path:
- Run the backtest on the exact 20-day pre-war window and read the generated report.
- Code areas to inspect first:
- `backtest/run_backtest.py`
- Important references:
- `backtest/output/usdjpy_shock_16d_blockaudit_20260315_1238/backtest_report.json`

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.
- If the executor cannot complete the task, the blocker and exact technical reason must be recorded.
