# Task Template

- ID: TASK-0175
- Title: Capture macro goals for hourly automation
- Status: done
- Priority: high
- Dependencies: [TASK-0172, TASK-0174]
- Created At: 2026-03-21 07:20:42
- Updated At: 2026-03-21 07:20:42

## Summary
- Capture the user's macro goals so the final hourly automation prompt can generate and execute future tasks toward strategy reliability, symbol specialization, synthetic-data validation, and institutional-grade behavior.

## Context
- The user provided the macro goals that should drive autonomous task creation after current open tasks are completed.
- The project target is no longer only bug fixing or throughput recovery.
- The target state is a reliable, highly validated, symbol-specialized trading bot with deep backtest and simulation confidence.

## Scope
- In scope:
- record the user's macro goals
- normalize them into automation-relevant themes
- preserve them as active context for the final prompt-design step

- Out of scope:
- writing the final automation prompt in this step
- changing product code
- running tests or backtests

## Constraints
- Keep the interpretation technically faithful to the user's wording.
- Do not weaken the user's ambition, but allow the future prompt to translate it into measurable staged work.
- Keep task-manager updates limited to this request.

## Assumptions
- `profit factor 10` per symbol is an aspiration-level target that may need staged intermediate gates to avoid unsafe overfitting.
- New symbols should be onboarded one by one with isolated profiles and validation.
- Synthetic-data generation and injection should become a first-class validation stream, not a side experiment.

## Done Criteria
- [x] The macro goals are captured.
- [x] The goals are organized into actionable automation themes.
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
- `task_manager/done/TASK-0175-capture-macro-goals-for-hourly-automation-2026-03-21_07-20-41.md`

- Files expected to be created:
- `task_manager/done/TASK-0175-capture-macro-goals-for-hourly-automation-2026-03-21_07-20-41.md`

- Files that must remain unchanged:
- all non-task-manager project files

## Risks / Regression Watch
- Possible failure modes:
- turning macro goals into rigid pass/fail gates too early and causing optimization dead-ends
- overfitting to backtest or synthetic scenarios while chasing an aggressive profit target
- Sensitive logic that needs extra review:
- symbol-profile isolation
- synthetic-data generation and injection contracts
- cross-module coordination and validation criteria
- Rollback or containment note:
- future automation should treat these goals as directional objectives with staged measurable checkpoints

## Execution Notes
- Suggested implementation path:
- translate macro goals into prioritized workstreams
- bind task creation to those workstreams after open tasks are finished
- use non-regression plus measurable improvement gates for commit decisions
- Code areas to inspect first:
- `task_manager/index.md`
- `task_manager/in_progress/*`
- `task_manager/todo/*`
- `backtest/*`
- `core/*`
- Important references:
- `AGENTS.md`
- `TASK-0172`
- `TASK-0174`

## Handoff Notes
- Macro goals captured from the user:
- highly reliable and trustworthy strategy behavior
- strong backtest and simulated-data performance
- per-symbol dedicated profiles with one-by-one onboarding
- specialization across ten volatile profitable symbols
- full-system bug scanning and cross-module coordination
- synthetic-data construction and injection for expectation-based validation
- eventual institutional-grade robustness across market regimes
- The final prompt should convert these into explicit workstreams and staged validation gates.
