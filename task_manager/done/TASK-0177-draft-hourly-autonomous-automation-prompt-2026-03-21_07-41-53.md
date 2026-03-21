# Task Template

- ID: TASK-0177
- Title: Draft hourly autonomous automation prompt
- Status: done
- Priority: high
- Dependencies: [TASK-0172, TASK-0176]
- Created At: 2026-03-21 07:41:51
- Updated At: 2026-03-21 07:41:51

## Summary
- Draft the full hourly automation prompt so the agent can continue work safely without user supervision, resume unfinished work from previous runs, create new tasks from approved macro goals, validate results, and commit only after successful checks.

## Context
- The user approved the first ten target symbols and asked for a high-level automation design.
- The automation must not break or abandon the operation that a previous hourly run was already executing.
- The user may be absent for long periods, so the automation must avoid both stagnation and unsafe drift.

## Scope
- In scope:
- write the full automation prompt text
- include continuation logic for unfinished work
- include autonomous task creation from macro goals
- include validation and commit rules
- provide a suggested hourly automation configuration

- Out of scope:
- modifying product code
- enabling the automation directly in storage

## Constraints
- Keep the automation self-sufficient and safe under long unattended runs.
- Do not require user confirmation for normal task completion.
- Prioritize preserving state continuity across hourly runs.

## Assumptions
- The automation will run in the same workspace each time.
- The worktree and `task_manager` together are enough to recover previous run state.
- The user-approved initial symbol queue is:
- `EURUSD`
- `USDJPY`
- `GBPUSD`
- `AUDUSD`
- `USDCAD`
- `USDCHF`
- `EURJPY`
- `AUDJPY`
- `GBPJPY`
- `XAUUSD`

## Done Criteria
- [x] The automation prompt covers continuation, execution, validation, and commit flow.
- [x] The hourly schedule and workspace context are specified.
- [x] No unrelated project files are changed.
- [x] Task-manager records are updated.

## Validation
- Required checks:
- reread `AGENTS.md` - done
- confirm current task index tail - done
- confirm approved symbol queue from current chat - done
- Before/after comparison required: no
- Tests or commands to run:
- none
- Behavior that must remain unchanged:
- all project source code and runtime behavior

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/done/TASK-0177-draft-hourly-autonomous-automation-prompt-2026-03-21_07-41-53.md`

- Files expected to be created:
- `task_manager/done/TASK-0177-draft-hourly-autonomous-automation-prompt-2026-03-21_07-41-53.md`

- Files that must remain unchanged:
- all non-task-manager project files

## Risks / Regression Watch
- Possible failure modes:
- automation may loop on low-value scans if continuation rules are weak
- automation may leave half-applied changes if validation and stabilization rules are vague
- automation may overfit strategy while chasing aggressive profitability targets
- Sensitive logic that needs extra review:
- open task recovery logic
- symbol-by-symbol onboarding rules
- synthetic-data validation separation from real-data profitability gates
- Rollback or containment note:
- each run should prefer stabilizing and validating existing work before opening a new slice

## Execution Notes
- Suggested implementation path:
- start from unfinished work recovery
- then execute the highest-value bounded slice
- validate
- update task records
- commit only if checks pass
- Code areas to inspect first:
- `task_manager/index.md`
- `task_manager/in_progress/*`
- `task_manager/todo/*`
- `git status`
- Important references:
- `AGENTS.md`
- `TASK-0172`
- `TASK-0176`

## Handoff Notes
- The final user-facing deliverable is the full ready-to-paste automation prompt plus a suggested hourly automation directive.
