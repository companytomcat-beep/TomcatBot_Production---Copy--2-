# TASK-0144

- ID: TASK-0144
- Title: Run USDJPY pre-war 20-day backtest
- Status: done
- Priority: high
- Dependencies: [TASK-0134, TASK-0142, TASK-0143]
- Created At: 2026-03-15 12:41:31
- Updated At: 2026-03-15 12:54:42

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
- [x] Backtest completed successfully.
- [x] Profit factor extracted from the report.
- [x] Task manager updated.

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

## Result
- Initial run `usdjpy_prewar_20d_20260315_1241` timed out before writing the final report.
- Successful rerun used `usdjpy_prewar_20d_20260315_1241_rerun`.
- Exact UTC window used:
- `2026-02-08T00:00:00Z` to `2026-02-27T23:59:59.999999Z`
- Result summary:
- `profit_factor = 1.2372660601930834`
- `total_trades = 13`
- `net_profit = 74.11649829119318`
- `win_rate_pct = 46.15384615384615`
- `signals_generated = 64`
- `signals_scheduled = 13`
- `duplicate_signal_blocks = 45`
- `orders_skipped_rr_quality = 6`
- Comparison vs latest shock-window run `usdjpy_shock_16d_blockaudit_20260315_1238`:
- Profit factor improved by `0.57014753395057`
- Trade count was `9` fewer
- Net profit improved by `253.952754722698`
- Observed risk note:
- `exceptions_caught_count = 688`
- All exceptions were at `core.strategy_blueprint.runtime_bridge.generate_blueprint_signals`
- Console output showed repeated `H4` gap mismatch errors during this run, so this pre-war result is usable for comparison but not yet clean from a data-validation perspective.
