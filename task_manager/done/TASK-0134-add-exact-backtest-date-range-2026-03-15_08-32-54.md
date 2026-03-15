# TASK-0134

- ID: TASK-0134
- Title: Add exact date-range inputs and window id to backtest
- Status: done
- Priority: critical
- Dependencies: [TASK-0133]
- Created At: 2026-03-15 08:32:54
- Updated At: 2026-03-15 08:41:20

## Summary
- Add explicit start/end range inputs to the backtest runner and store a stable window identifier in reports.

## Context
- Helper tooling already renders `--start` and `--end` but the backtest CLI does not accept them.
- Fixed war windows need first-class support in the engine to be reproducible.

## Scope
- In scope:
- Add CLI parsing for exact date/time ranges.
- Store exact range source and window id inside run metadata/report output.
- Out of scope:
- Symbol execution runs and profile tuning.

## Constraints
- Preserve current `--days` and `--months` behavior when exact range is not supplied.
- Keep report schema backward compatible where possible.

## Assumptions
- Exact range should override relative range arguments when provided.
- Date-only inputs should be interpreted in UTC.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Dry-run invocation with explicit start/end arguments.
- Verify run metadata contains exact start/end and window id.
- Before/after comparison required: yes
- If yes, compare:
- Relative-range metadata versus exact-range metadata.
- Tests or commands to run:
- Backtest CLI help and a lightweight exact-range run.
- Behavior that must remain unchanged:
- Existing `--days` and `--months` workflows.
- Result:
- `python backtest/run_backtest.py --help` shows `--start`, `--end`, `--window-id`, and `--label`.
- A lightweight exact-range USDJPY run completed successfully and wrote exact-range metadata.
- `window_id` and `window_label` are present in `backtest/output/exact_smoke_usdjpy/backtest_report.json`.

## Expected Output / Changed Files
- Files expected to change:
- backtest/run_backtest.py
- tools/render_baseline_commands.py
- data_layers/market_fetcher.py
- task_manager/index.md
- Files expected to be created:
- task_manager/done/TASK-0134-add-exact-backtest-date-range-2026-03-15_08-32-54.md
- Files that must remain unchanged:
- config/profiles/profiled_15.yaml

## Risks / Regression Watch
- Possible failure modes:
- Off-by-one-day handling at range boundaries.
- Sensitive logic that needs extra review:
- UTC parsing and precedence between range arguments.
- Rollback or containment note:
- Revert to relative-range-only CLI if exact-range path proves unstable.
- Blocker resolved during execution:
- `data_layers/market_fetcher.py` had an existing indentation error that prevented the backtest runner from importing.

## Execution Notes
- Suggested implementation path:
- Parse ISO date/date-time inputs, compute UTC boundaries, and annotate report metadata.
- Code areas to inspect first:
- backtest/run_backtest.py
- Important references:
- tools/render_baseline_commands.py
- Outcome summary:
- Added exact-range parsing with UTC normalization and exact-range precedence over relative windows.
- Added stable window metadata to reports and kept legacy relative-range paths intact.

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.
- If the executor cannot complete the task, the blocker and exact technical reason must be recorded.
