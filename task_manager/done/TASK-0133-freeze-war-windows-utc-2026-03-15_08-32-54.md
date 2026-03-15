# TASK-0133

- ID: TASK-0133
- Title: Freeze war backtest windows in UTC profile
- Status: done
- Priority: high
- Dependencies: [TASK-0132]
- Created At: 2026-03-15 08:32:54
- Updated At: 2026-03-15 08:35:58

## Summary
- Create a fixed, UTC-based reference profile for pre-war and shock backtest windows so all symbol evaluations use the same dates.

## Context
- The current baseline pack uses rolling day windows.
- The user wants all symbols evaluated on identical fixed windows around the war shock.
- Reproducible dates are required before symbol-by-symbol calibration starts.

## Scope
- In scope:
- Add a dedicated war-window profile with exact UTC dates.
- Update helper tooling/docs so these windows can be rendered as reproducible commands.
- Out of scope:
- Changing runtime trading logic.
- Running symbol backtests.

## Constraints
- Keep changes small and isolated to config/helper/doc files.
- Do not alter active runtime config behavior.

## Assumptions
- War start anchor remains 2026-02-28 UTC unless later overridden explicitly.
- Baseline window is 2025-12-28 to 2026-02-27 and shock window is 2026-02-28 to 2026-03-15.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Render commands from the new fixed-window profile and verify exact dates.
- Before/after comparison required: yes
- If yes, compare:
- Old rolling-window output versus new fixed-window output.
- Tests or commands to run:
- `python tools/render_baseline_commands.py --profile config/profiles/war_window_pack.yaml`
- `python tools/render_baseline_commands.py --profile config/profiles/baseline_pack.yaml`
- Behavior that must remain unchanged:
- Existing baseline pack commands remain valid.
- Result:
- New fixed windows render `2025-12-28..2026-02-27` and `2026-02-28..2026-03-15`.
- Legacy rolling windows still render without regression.

## Expected Output / Changed Files
- Files expected to change:
- tools/render_baseline_commands.py
- docs/baseline_pack.md
- task_manager/index.md
- Files expected to be created:
- config/profiles/war_window_pack.yaml
- docs/war_window_pack.md
- task_manager/done/TASK-0133-freeze-war-windows-utc-2026-03-15_08-32-54.md
- Files that must remain unchanged:
- backtest/run_backtest.py

## Risks / Regression Watch
- Possible failure modes:
- Fixed windows rendered with ambiguous inclusive/exclusive end semantics.
- Sensitive logic that needs extra review:
- Date normalization inside helper tooling.
- Rollback or containment note:
- Remove the new profile and helper logic if it breaks legacy rendering.

## Execution Notes
- Suggested implementation path:
- Extend the helper to support explicit start/end windows while preserving legacy lookback windows.
- Code areas to inspect first:
- config/profiles/baseline_pack.yaml
- tools/render_baseline_commands.py
- docs/baseline_pack.md
- Important references:
- documentation/strategy_review/12-backtest-evaluation-framework.md
- Outcome summary:
- Added `war_window_pack.yaml` with fixed UTC windows and anchor metadata.
- Extended the command renderer to support both rolling windows and exact date windows.

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.
- If the executor cannot complete the task, the blocker and exact technical reason must be recorded.
