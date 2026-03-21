# Task Template

- ID: TASK-0174
- Title: Capture goal-driven automation cycle
- Status: done
- Priority: high
- Dependencies: [TASK-0172, TASK-0173]
- Created At: 2026-03-21 06:52:15
- Updated At: 2026-03-21 06:52:15

## Summary
- Capture the user's desired hourly automation cycle so the final automation prompt can combine open-task execution, future task generation from macro goals, validation, and commit discipline.

## Context
- The user clarified that automation must not stop after the current open tasks.
- After finishing existing open tasks, the agent should inspect user-defined macro goals, derive new tasks aligned with those goals, execute them, validate the results, and commit only when validation passes.
- The project has entered a stage where strategy correction, heavy testing, repeated backtests, bug discovery, and cross-module coordination are central goals.

## Scope
- In scope:
- capture the desired execution loop
- preserve the new priorities as active chat context
- prepare for a later final automation prompt once macro goals are provided

- Out of scope:
- writing the final automation prompt in this step
- creating or updating product code
- creating the automation itself

## Constraints
- Keep the summary short and technical.
- Preserve the current project workflow around task-manager discipline and validation.
- Do not invent macro goals before the user provides them.

## Assumptions
- Macro goals will be provided by the user in a later message.
- The automation should create new tasks only after current open tasks are completed or blocked with a recorded reason.
- Commit should be allowed only after relevant checks or backtests pass.

## Done Criteria
- [x] The desired automation loop is captured.
- [x] The new requirements are preserved as active context for the next prompt-design step.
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
- `task_manager/done/TASK-0174-capture-goal-driven-automation-cycle-2026-03-21_06-52-19.md`

- Files expected to be created:
- `task_manager/done/TASK-0174-capture-goal-driven-automation-cycle-2026-03-21_06-52-19.md`

- Files that must remain unchanged:
- all non-task-manager project files

## Risks / Regression Watch
- Possible failure modes:
- future prompt may over-prioritize task creation and under-prioritize validation
- automation may create vague tasks if macro goals are not concrete enough
- Sensitive logic that needs extra review:
- strategy logic
- backtest execution loop
- validation and commit gates
- Rollback or containment note:
- keep task creation tied to explicit macro goals and measurable validation

## Execution Notes
- Suggested implementation path:
- wait for the user's macro-goal list
- convert those goals into hard automation rules and task-creation criteria
- then write the final ready-to-paste automation prompt
- Code areas to inspect first:
- `task_manager/index.md`
- `task_manager/in_progress/*`
- `task_manager/todo/*`
- Important references:
- `AGENTS.md`
- `TASK-0172`
- `TASK-0173`

## Handoff Notes
- The next user input should provide the macro-goal list.
- The final automation prompt should encode the full loop:
- execute open tasks
- derive new tasks from macro goals
- validate
- commit only on successful validation
