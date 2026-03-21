# Task Template

- ID: TASK-0173
- Title: Design hourly automation prompt
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0172]
- Created At: 2026-03-21 06:39:44
- Updated At: 2026-03-21 06:39:44

## Summary
- Design a safe standard prompt pattern for hourly automation so the project can keep advancing in small validated steps without relying on live internet access.

## Context
- The user wants to use Codex automation to keep working on the project every hour.
- The current project state already has active critical work around throughput, backtest validation, and task-manager discipline.
- A blind autonomous prompt would be risky because it could drift into unrelated changes, skip validation, or damage active critical paths.

## Scope
- In scope:
- review current task-manager state and open critical tasks
- derive the required sections and safety rails for an hourly automation prompt
- advise how the automation should choose work, validate results, and report outcomes

- Out of scope:
- creating the automation itself
- editing product code
- delivering the final automation prompt text in this step

## Constraints
- Keep the advice concise and technical.
- Respect `AGENTS.md` task-manager rules.
- Avoid strategies that depend on live internet access.

## Assumptions
- The hourly automation should prefer small, reversible, testable work units.
- The automation will run in the same workspace and can read local project context.
- The best work source is the local `task_manager` and current codebase state, not external services.

## Done Criteria
- [x] The required shape of the hourly automation prompt is defined.
- [x] Safety limits and stop conditions are identified.
- [x] Current project context was reviewed before advising.
- [x] Task-manager records for this request were updated.

## Validation
- Required checks:
- read `AGENTS.md` - done
- read `task_manager/index.md` - done
- read open task files under `task_manager/in_progress` - done
- read roadmap file under `task_manager/` - done
- Before/after comparison required: no
- Tests or commands to run:
- none
- Behavior that must remain unchanged:
- all project source code and runtime behavior

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/done/TASK-0173-design-hourly-automation-prompt-2026-03-21_06-39-44.md`

- Files expected to be created:
- `task_manager/done/TASK-0173-design-hourly-automation-prompt-2026-03-21_06-39-44.md`

- Files that must remain unchanged:
- all non-task-manager project files

## Risks / Regression Watch
- Possible failure modes:
- hourly automation may repeat low-value scans instead of executing the highest-value next slice
- automation may attempt changes without enough validation if the prompt is too vague
- Sensitive logic that needs extra review:
- active blueprint runtime
- backtest execution path
- current throughput bottleneck work
- Rollback or containment note:
- keep the automation limited to one small slice per run with explicit validation and reporting

## Execution Notes
- Suggested implementation path:
- read `task_manager/index.md` and open tasks first
- choose one smallest high-value slice
- make minimal changes
- validate locally
- update task-manager records
- report blockers if not complete
- Code areas to inspect first:
- `task_manager/index.md`
- `task_manager/in_progress/*`
- `task_manager/todo/*`
- `task_manager/roadmap-real-money-readiness-100.md`
- Important references:
- `AGENTS.md`
- `TASK-0165`
- `TASK-0172`

## Handoff Notes
- This task captures the consultation step only.
- A later user step can request the final ready-to-paste automation prompt text.
