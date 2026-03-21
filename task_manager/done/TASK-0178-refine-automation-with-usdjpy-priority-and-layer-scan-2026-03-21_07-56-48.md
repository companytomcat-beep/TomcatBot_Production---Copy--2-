# Task Template

- ID: TASK-0178
- Title: Refine automation with USDJPY priority and layer scan
- Status: done
- Priority: high
- Dependencies: [TASK-0177]
- Created At: 2026-03-21 07:56:47
- Updated At: 2026-03-21 07:56:47

## Summary
- Refine the hourly automation prompt to prioritize `USDJPY` first in the symbol queue and add a layer-by-layer full-scan rule so the agent builds complete awareness of each layer before making changes.

## Context
- The user requested one refinement to the approved symbol order and one refinement to the execution method.
- `USDJPY` must be the first symbol because active optimization is already focused there.
- The automation must inspect behavior layer by layer, at the right time and code location, before acting.

## Scope
- In scope:
- update symbol onboarding order
- add a layer-by-layer scan and awareness rule to the automation prompt
- provide the revised user-facing automation text

- Out of scope:
- product code changes
- direct persistence of the automation in storage

## Constraints
- Keep the previous autonomous-continuation behavior intact.
- Keep the refinement small and directly aligned with the user's request.

## Assumptions
- `USDJPY` is the current active optimization focus and should remain the first onboarding and validation priority.
- Layer-by-layer scanning means understanding each layer's inputs, outputs, timing, gates, and interactions before modifying it.

## Done Criteria
- [x] The symbol queue is reordered with `USDJPY` first.
- [x] The automation prompt includes a layer-by-layer full-scan rule.
- [x] No unrelated project files are changed.
- [x] Task-manager records are updated.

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
- `task_manager/done/TASK-0178-refine-automation-with-usdjpy-priority-and-layer-scan-2026-03-21_07-56-48.md`

- Files expected to be created:
- `task_manager/done/TASK-0178-refine-automation-with-usdjpy-priority-and-layer-scan-2026-03-21_07-56-48.md`

- Files that must remain unchanged:
- all non-task-manager project files

## Risks / Regression Watch
- Possible failure modes:
- layer-scan wording may be too vague and lead to repetitive scans
- symbol-priority change may be forgotten in later prompt revisions
- Sensitive logic that needs extra review:
- current USDJPY optimization stream
- cross-layer diagnostic flow
- Rollback or containment note:
- keep the rule explicitly tied to bounded scans for the current slice

## Execution Notes
- Suggested implementation path:
- revise the automation directive
- revise the ready-to-paste prompt
- preserve all previous safety and continuation rules
- Code areas to inspect first:
- `task_manager/index.md`
- Important references:
- `AGENTS.md`
- `TASK-0177`

## Handoff Notes
- Revised prompt must keep all prior behavior and only add:
- `USDJPY` first
- layer-by-layer full-scan awareness rule
