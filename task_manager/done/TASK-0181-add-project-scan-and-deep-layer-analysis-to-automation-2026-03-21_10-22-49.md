# Task Template

- ID: TASK-0181
- Title: Add project scan and deep layer analysis to automation
- Status: done
- Priority: high
- Dependencies: [TASK-0178]
- Created At: 2026-03-21 10:22:46
- Updated At: 2026-03-21 10:22:46

## Summary
- Refine the hourly automation prompt by adding a project-wide scan stage and a deeper per-layer analysis stage at the best execution points.

## Context
- The user wants the automation to work with strong situational awareness.
- The prompt already included continuation and layer-by-layer scanning.
- The new refinement is to add:
- a lightweight full-project scan
- a deeper analysis pass for the exact layer currently being worked on

## Scope
- In scope:
- place project-wide scan logic at the beginning of each run
- place deep layer analysis immediately before making changes in the active layer
- provide the revised user-facing automation text

- Out of scope:
- product code changes
- direct persistence of the automation in storage

## Constraints
- Keep the prompt operational and not overly verbose.
- Preserve all previous continuation and safety rules.
- Add awareness without causing useless full rescans on every tiny sub-step.

## Assumptions
- Project-wide scan should be lightweight and aimed at global situational awareness.
- Deep layer analysis should be focused on the active slice and should happen right before modification decisions.

## Done Criteria
- [x] Project-wide scan was added at the correct stage.
- [x] Deep layer analysis was added at the correct stage.
- [x] No unrelated project files were changed.
- [x] Task-manager records were updated.

## Validation
- Required checks:
- reread `AGENTS.md` - done
- confirm current task index tail - done
- Before/after comparison required: no
- Tests or commands to run:
- none
- Behavior that must remain unchanged:
- all project source code and runtime behavior

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/done/TASK-0181-add-project-scan-and-deep-layer-analysis-to-automation-2026-03-21_10-22-49.md`

- Files expected to be created:
- `task_manager/done/TASK-0181-add-project-scan-and-deep-layer-analysis-to-automation-2026-03-21_10-22-49.md`

- Files that must remain unchanged:
- all non-task-manager project files

## Risks / Regression Watch
- Possible failure modes:
- project scan may become repetitive if not scoped as a lightweight pass
- deep analysis may become vague if it does not explicitly cover inputs, outputs, timing, gates, and adjacent layers
- Sensitive logic that needs extra review:
- run-start recovery logic
- per-layer diagnosis flow
- Rollback or containment note:
- keep project scan lightweight and deep analysis tightly bound to the active layer only

## Execution Notes
- Suggested implementation path:
- insert project-wide scan near the start of each run after reading task files
- insert deep layer analysis after choosing the active slice and before changing code
- Code areas to inspect first:
- `task_manager/index.md`
- Important references:
- `AGENTS.md`
- `TASK-0178`

## Handoff Notes
- Revised prompt must explicitly include:
- project-wide scan for awareness
- deep per-layer analysis before making changes
