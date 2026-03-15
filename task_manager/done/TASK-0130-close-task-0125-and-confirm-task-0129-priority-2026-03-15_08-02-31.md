# Task Template

- ID: TASK-0130
- Title: Close TASK-0125 if complete and confirm TASK-0129 priority
- Status: done
- Priority: low
- Dependencies: [TASK-0125, TASK-0129]
- Created At: 2026-03-15 08:02:32
- Updated At: 2026-03-15 08:04:38

## Summary
- Verify whether `TASK-0125` is actually complete based on current repository state, and confirm the priority of `TASK-0129`.

## Context
- The user reported that `TASK-0125` has already been executed and many files were removed.
- The user also clarified that `TASK-0129` should be low priority.
- The task manager must be updated to reflect the real state.

## Scope
- In scope:
- Inspect the current codebase and task records relevant to `TASK-0125`.
- If evidence supports completion, move `TASK-0125` to `done` and update the index.
- Confirm or adjust `TASK-0129` priority if needed.
- Register and close this tracking task.

- Out of scope:
- No new product changes for `TASK-0125`.
- No reopening or expanding unrelated tasks.

## Constraints
- Use evidence from current files before changing task status.
- Keep task-manager edits isolated.

## Assumptions
- If targeted legacy and `ai` paths are removed and no active references remain, `TASK-0125` can be closed.

## Done Criteria
- [x] `TASK-0125` status is verified against repository evidence.
- [x] `TASK-0125` is moved to the correct task-manager state.
- [x] `TASK-0129` priority is confirmed or corrected.
- [x] `task_manager/index.md` reflects the final state.

## Validation
- Required checks:
- Inspect relevant files and references for `TASK-0125`
- Confirm `TASK-0129` priority in its task file
- Before/after comparison required: no
- Tests or commands to run:
- targeted file/reference inspection only
- Result:
- `TASK-0129` was already `low`; no priority change was needed.
- `TASK-0125` could not be closed yet because residual legacy keys still exist in `config/profiles/*.yaml` and `MIN_AI_SCORE` still exists in `config/config.yaml` and `core/config_loader.py`.
- Behavior that must remain unchanged:
- project runtime behavior

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/todo/TASK-0125-remove-legacy-scoring-and-ai-config-path-2026-03-14_01-09-58.md`
- `task_manager/done/TASK-0130-close-task-0125-and-confirm-task-0129-priority-2026-03-15_08-02-31.md`

- Files expected to be created:
- `task_manager/done/TASK-0130-close-task-0125-and-confirm-task-0129-priority-2026-03-15_08-02-31.md`

- Files that must remain unchanged:
- unrelated source files

## Risks / Regression Watch
- Possible failure modes:
- closing `TASK-0125` without enough evidence
- Sensitive logic that needs extra review:
- active blueprint runtime path and config references
- Rollback or containment note:
- only task-manager metadata should be adjusted here

## Execution Notes
- Suggested implementation path:
- inspect config/runtime files and reference searches first, then update task records
- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/config_loader.py`
- `config/config.yaml`
- any remaining `ai` or legacy scoring files
- Important references:
- `task_manager/in_progress/TASK-0125-remove-legacy-scoring-and-ai-config-path-2026-03-14_01-09-58.md`
- `task_manager/done/TASK-0129-task-manager-review-report-2026-03-15_07-57-02.md`

## Handoff Notes
- This task exists only to synchronize task-manager state with the current repository.
