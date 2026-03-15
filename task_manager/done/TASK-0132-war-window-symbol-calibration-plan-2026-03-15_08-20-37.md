# TASK-0132

- ID: TASK-0132
- Title: Plan war-window backtests and choose first symbol for per-symbol calibration
- Status: done
- Priority: high
- Dependencies: [TASK-0100, TASK-0102]
- Created At: 2026-03-15 08:20:37
- Updated At: 2026-03-15 08:21:13

## Summary
- Review the symbol-evaluation framework, choose a high-volatility/high-liquidity forex symbol to start with, and define a repeatable plan for pre-war and shock-window backtests.

## Context
- The user wants to backtest each symbol separately and build per-symbol profiles for stable behavior.
- The user asked to anchor evaluation on two months before the war and the 16-day shock window up to today.
- The current project already contains baseline-pack and per-symbol profile workflows, but the exact date-window workflow needs clarification.

## Scope
- In scope:
- Review documentation/strategy_review/12-backtest-evaluation-framework.md.
- Review existing symbol/profile artifacts and prior symbol-level reports.
- Recommend the first forex symbol to start with.
- Produce an execution plan for scaling the process across all symbols.
- Out of scope:
- Implementing the full automation or changing runtime/backtest logic in this task.

## Constraints
- Do not change trading logic or production configs in this planning task.
- Respect existing task_manager rules and record the task in the index after completion.
- Recommendations must account for fixed date windows and reproducibility.

## Assumptions
- The user wants a planning/review deliverable first, not immediate strategy-code changes.
- Existing MT5/backtest infrastructure remains the execution path for later implementation.
- Current symbol universe remains the baseline set unless later narrowed by data-quality gates.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Read AGENTS.md, task template, task index, evaluation framework, prior profile workflow docs, and symbol-level reports.
- Before/after comparison required: no
- If yes, compare:
- Tests or commands to run:
- Review local docs/reports and verify external event date from reputable news sources.
- Behavior that must remain unchanged:
- Trading logic and strategy configs must remain untouched.

## Expected Output / Changed Files
- Files expected to change:
- task_manager/index.md
- Files expected to be created:
- task_manager/done/TASK-0132-war-window-symbol-calibration-plan-2026-03-15_08-20-37.md
- Files that must remain unchanged:
- backtest/run_backtest.py
- config/profiles/*

## Risks / Regression Watch
- Possible failure modes:
- Choosing a symbol only by liquidity/volatility and ignoring trade sample sufficiency.
- Using an ambiguous war start date that breaks comparability across symbols.
- Sensitive logic that needs extra review:
- Exact-date backtest window support versus current relative-range CLI.
- Rollback or containment note:
- Planning output only; no runtime rollback expected.

## Execution Notes
- Suggested implementation path:
- Fix the evaluation window definition first, then run single-symbol baseline and shock tests, then derive profile suggestions.
- Code areas to inspect first:
- documentation/strategy_review/12-backtest-evaluation-framework.md
- backtest/run_backtest.py
- docs/symbol_profile_workflow.md
- Important references:
- task_manager/done/TASK-0100-fixed-baseline-pack-2026-03-12_09-00-09.md
- task_manager/done/TASK-0102-per-symbol-profile-workflow-2026-03-12_09-00-09.md
- Outcome summary:
- Recommended first symbol: USDJPY.
- Fixed-window planning should use a locked pre-war window and a locked shock window for all symbols.
- The evaluation framework is strong diagnostically but needs stricter numeric gates and sample-size rules before automation.

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.
- If the executor cannot complete the task, the blocker and exact technical reason must be recorded.
