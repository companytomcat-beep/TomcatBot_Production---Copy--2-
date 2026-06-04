# TASK-0137

- ID: TASK-0137
- Title: Fix effective timeframe contract when blueprint is enabled
- Status: done
- Priority: critical
- Dependencies: [TASK-0118, TASK-0134]
- Created At: 2026-03-15 08:59:34
- Updated At: 2026-06-03 18:30:00

## Summary
- Make blueprint mode ignore legacy strategy MTF switches and expose one effective fixed timeframe contract.

## Context
- The blueprint runtime is inherently multi-timeframe and consumes D1/H4/H1/M15 data.
- Current config resolution still reads `strategy.mtf_enabled` and related strategy timeframe fields as if they were authoritative.
- This creates misleading runtime/backtest behavior and wrong management timeframe resolution.

## Scope
- In scope:
- Fix effective timeframe resolution for blueprint mode.
- Fix config-contract reporting/warnings for blueprint timeframe overrides.
- Add regression tests for blueprint timeframe behavior.
- Out of scope:
- Running the paused USDJPY baseline/shock backtests.

## Constraints
- Keep legacy non-blueprint behavior unchanged.
- Keep the fix centralized in config/runtime contract logic rather than scattered one-off overrides.

## Assumptions
- Blueprint effective timeframe contract is fixed: D1/H4/H1/M15 with execution/entry on M15.
- When blueprint is enabled, legacy strategy timeframe toggles should be treated as advisory at most.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Targeted tests for config contracts, defaults, and management timeframe behavior.
- Before/after comparison required: yes
- If yes, compare:
- Blueprint-enabled config with legacy `mtf_enabled: false` before and after the fix.
- Tests or commands to run:
- `pytest tests/test_config_contracts.py tests/test_management_timeframe.py tests/test_mtf_config_defaults.py`
- Behavior that must remain unchanged:
- Legacy non-blueprint timeframe resolution.

## Expected Output / Changed Files
- Files expected to change:
- core/config_loader.py
- tests/test_config_contracts.py
- tests/test_management_timeframe.py
- tests/test_mtf_config_defaults.py
- task_manager/index.md
- Files expected to be created:
- task_manager/done/TASK-0137-fix-blueprint-timeframe-contract-2026-03-15_08-59-34.md
- Files that must remain unchanged:
- core/strategy_blueprint/runtime_bridge.py

## Risks / Regression Watch
- Possible failure modes:
- Accidentally changing legacy non-blueprint timeframe behavior.
- Sensitive logic that needs extra review:
- Effective management timeframe and config summary lines.
- Rollback or containment note:
- Revert resolver-only changes if they alter legacy mode.
- Current blocker:
- Superseded by user request to remove the option from the config contract entirely.

## Execution Notes
- Suggested implementation path:
- Centralize effective timeframe rules in `config_loader.resolve_timeframes` and propagate via existing callers.
- Code areas to inspect first:
- core/config_loader.py
- main.py
- backtest/run_backtest.py
- Important references:
- tests/test_management_timeframe.py
- tests/test_config_contracts.py

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.
- If the executor cannot complete the task, the blocker and exact technical reason must be recorded.


## Closure (2026-06-03)
- Status changed to **done** during TASK-0277 housekeeping on branch cursor.
- Note: Superseded by TASK-0138 (done).
