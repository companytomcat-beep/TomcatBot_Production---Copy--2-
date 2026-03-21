# Task Template

- ID: TASK-0182
- Title: Finalize condensed hourly automation prompt
- Status: done
- Priority: high
- Dependencies: [TASK-0181]
- Created At: 2026-03-21 10:26:13
- Updated At: 2026-03-21 10:26:13

## Summary
- Produce the final condensed version of the hourly automation prompt without losing execution quality, safety, continuity, or project awareness.

## Context
- The user requested a shorter final version but explicitly required that compression must not reduce quality.
- The prompt already included:
- continuation of unfinished work
- autonomous task creation
- validation and commit gates
- project-wide scan
- deep per-layer analysis
- USDJPY-first symbol order

## Scope
- In scope:
- deliver the final condensed prompt
- keep all critical logic intact
- provide the final automation directive form

- Out of scope:
- product code changes
- direct persistence of the automation in storage

## Constraints
- Do not remove any safety-critical rule.
- Keep the prompt shorter by compression, not by dropping logic.
- Keep the text operational and self-sufficient.

## Assumptions
- The final prompt should still be ready to paste into automation as-is.
- The user values unattended continuity more than brevity alone.

## Done Criteria
- [x] A condensed final prompt is produced.
- [x] Core logic is preserved.
- [x] No unrelated project files are changed.
- [x] Task-manager records are updated.

## Validation
- Required checks:
- reread `AGENTS.md` - done
- inspect current tail of `task_manager/index.md` - done
- Before/after comparison required: no
- Tests or commands to run:
- none
- Behavior that must remain unchanged:
- all project source code and runtime behavior

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/done/TASK-0182-finalize-condensed-hourly-automation-prompt-2026-03-21_10-26-12.md`

- Files expected to be created:
- `task_manager/done/TASK-0182-finalize-condensed-hourly-automation-prompt-2026-03-21_10-26-12.md`

- Files that must remain unchanged:
- all non-task-manager project files

## Risks / Regression Watch
- Possible failure modes:
- over-compression may blur execution order
- key safety rules may become implicit instead of explicit
- Sensitive logic that needs extra review:
- continuation logic
- scan stages
- validation and commit gates
- Rollback or containment note:
- preserve explicit ordering and stop conditions in the condensed text

## Execution Notes
- Suggested implementation path:
- keep the original structure but compress repeated wording
- retain explicit rule blocks for scanning, execution, validation, and symbol queue
- Code areas to inspect first:
- `task_manager/index.md`
- Important references:
- `AGENTS.md`
- `TASK-0181`

## Handoff Notes
- Final deliverable should include:
- condensed final prompt
- final suggested automation directive
