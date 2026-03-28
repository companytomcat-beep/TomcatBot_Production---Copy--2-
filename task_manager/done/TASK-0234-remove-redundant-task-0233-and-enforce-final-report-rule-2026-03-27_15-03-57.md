- ID: TASK-0234
- Title: Remove redundant TASK-0233 and enforce final report rule
- Status: done
- Priority: high
- Dependencies: [TASK-0231]
- Created At: 2026-03-27 15:03:57
- Updated At: 2026-03-27 15:05:41

## Summary
- Remove the redundant bookkeeping task `TASK-0233` and add a permanent rule so each completed task stores its full final report inside the same task record.

## Context
- The user explicitly said `TASK-0233` was unnecessary and should not have been registered.
- The user also asked for a durable mechanism in project memory or task template so the full report is always written under the main task after completion.

## Scope
- In scope:
- Delete `TASK-0233` from task history and index.
- Update `AGENTS.md` with a permanent rule for final task reports.
- Update `task_manager/TASK_TEMPLATE.md` to include a dedicated final report section.
- Out of scope:
- Any production logic, config, or strategy changes.

## Constraints
- Only task-manager governance files and project memory may change.
- The new rule must prevent creating a separate task just to store a report.

## Assumptions
- The full report already stored in `TASK-0231` should remain there.
- `TASK-0233` should be removed entirely rather than merely marked deprecated.

## Done Criteria
- [x] `TASK-0233` is removed from task history and index.
- [x] `AGENTS.md` contains the new permanent reporting rule.
- [x] `task_manager/TASK_TEMPLATE.md` contains a final report section.
- [x] This task is closed successfully with validation recorded.

## Validation
- Required checks:
- Verify `TASK-0233` no longer exists in index or filesystem.
- Verify the new rule text exists in `AGENTS.md`.
- Verify the new report section exists in `task_manager/TASK_TEMPLATE.md`.
- Before/after comparison required: yes
- If yes, compare:
- Presence of `TASK-0233` before and after
- Presence of final-report rule before and after
- Tests or commands to run:
- Read-only verification commands on task-manager files.
- Behavior that must remain unchanged:
- Runtime, strategy, config, tests, and previously stored main review content.

## Expected Output / Changed Files
- Files expected to change:
- `AGENTS.md`
- `task_manager/TASK_TEMPLATE.md`
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0234-remove-redundant-task-0233-and-enforce-final-report-rule-2026-03-27_15-03-57.md`
- Files expected to be created:
- This task file.
- Files expected to be deleted:
- `task_manager/done/TASK-0233-store-bot-review-report-in-task-record-2026-03-27_14-56-33.md`
- Files that must remain unchanged:
- All production code and strategy files.

## Risks / Regression Watch
- Possible failure modes:
- Removing the wrong task entry from the index.
- Writing a vague rule that does not actually prevent future redundant bookkeeping tasks.
- Sensitive logic that needs extra review:
- None outside task-manager governance.
- Rollback or containment note:
- Only governance/task files are changed.

## Execution Notes
- Suggested implementation path:
- Update project memory and template first, then remove `TASK-0233`, then close this task.
- Code areas to inspect first:
- `AGENTS.md`
- `task_manager/TASK_TEMPLATE.md`
- `task_manager/index.md`
- Important references:
- `task_manager/done/TASK-0231-review-bot-strategy-and-technical-health-2026-03-27_14-25-20.md`

## Final Report
- Outcome summary:
- `TASK-0233` was removed and a permanent same-task reporting rule was added.
- Main findings:
- `AGENTS.md` now requires the full final report to be written inside the same task file.
- `task_manager/TASK_TEMPLATE.md` now contains a dedicated `## Final Report` section.
- The redundant bookkeeping task file and its index entry were removed.
- Validation result:
- Verified the new rule text in `AGENTS.md`.
- Verified the `## Final Report` section in `task_manager/TASK_TEMPLATE.md`.
- Verified `TASK-0233` no longer exists on disk and is not listed in `task_manager/index.md`.
- Changed files:
- `AGENTS.md`
- `task_manager/TASK_TEMPLATE.md`
- `task_manager/index.md`
- `task_manager/done/TASK-0234-remove-redundant-task-0233-and-enforce-final-report-rule-2026-03-27_15-03-57.md`
- Follow-up or blocker:
- From this point on, completed tasks should store their final report inside the same task file without opening a separate bookkeeping task.
