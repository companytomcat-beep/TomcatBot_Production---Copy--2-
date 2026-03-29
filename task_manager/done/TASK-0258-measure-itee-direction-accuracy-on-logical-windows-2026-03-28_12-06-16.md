# Task Record

- ID: TASK-0258
- Title: Measure ITEE direction accuracy on logical windows
- Status: done
- Priority: critical
- Dependencies: [TASK-0253, TASK-0256, TASK-0257]
- Created At: 2026-03-28 12:06:16
- Updated At: 2026-03-28 12:10:05

## Summary
- Measure how often ITEE pointed in the correct raw direction across the twenty logical USDJPY windows before proceeding with the ownership redesign.

## Context
- Before redesigning direction ownership, we need to know whether ITEE itself is reading direction correctly on the audited logical windows or whether the main defect is downstream.

## Scope
- In scope:
- measure ITEE direction accuracy on the twenty logical windows
- separate correct, wrong, and unresolved direction cases
- use the result to decide how the redesign should start
- Out of scope:
- code changes unless a confirmed bug is found

## Constraints
- Analytical task first.

## Assumptions
- Logical windows are the twenty windows already derived in TASK-0253.

## Done Criteria
- [ ] ITEE direction hit rate is measured.
- [ ] Wrong-direction and unresolved cases are counted separately.
- [ ] The result is linked back to the redesign decision.

## Validation
- Required checks:
- artifact inspection only
- Before/after comparison required: no
- Tests or commands to run:
- inline analytical scripts only
- Behavior that must remain unchanged:
- no code or config changes

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- Files expected to be created:
- none
- Files that must remain unchanged:
- code files

## Risks / Regression Watch
- Possible failure modes:
- judging ITEE on a window where it intentionally stays unresolved
- Sensitive logic that needs extra review:
- comparison rule between raw leg direction and ITEE allowed side
- Rollback or containment note:
- analytical task first

## Execution Notes
- Important references:
- `task_manager/done/TASK-0253-trace-logical-usdjpy-windows-to-module-misses-2026-03-28_10-09-41.md`
- `backtest/output/task0245_v2_active_smoke_prewar_1m_wallstalefix/blueprint_candle_audit.csv`

## Final Report
- Outcome summary:
- On the twenty logical USDJPY windows, `ITEE` did not behave like a reliable direction owner.
- It pointed in the correct raw direction at least once in only `7/20` windows (`35%`).
- It produced the correct direction in a usable non-blocked way in only `5/20` windows (`25%`).
- It was dominantly wrong in `7/20` windows (`35%`) and fully unresolved in `8/20` windows (`40%`).

- Main findings:
- Three accuracy views were measured:
- `ever correct`: `7/20`
- `dominant correct`: `5/20`
- `unresolved only`: `8/20`
- `dominant wrong`: `7/20`

- Usable direction detail:
- windows with at least one correct and non-blocked ITEE side: `5`
- windows with only blocked correct direction and no usable correct side: `2`
- windows with at least one wrong and non-blocked side: `5`

- Worst evidence against current direction ownership:
- Raw `UP` windows that ITEE dominantly read as `SELL`:
- `2026-01-29 17:45 -> 2026-01-30 07:30`
- `2026-01-30 14:00 -> 2026-01-30 17:30`
- `2026-02-02 08:45 -> 2026-02-02 21:30`
- `2026-02-06 03:30 -> 2026-02-09 00:00`
- Raw `DOWN` windows that ITEE dominantly read as `BUY`:
- `2026-02-09 02:00 -> 2026-02-09 03:30`
- `2026-02-09 10:30 -> 2026-02-09 16:30`

- Windows where ITEE saw the correct direction but still blocked it:
- `2026-02-03 19:15 -> 2026-02-04 13:15`
- `2026-02-04 17:00 -> 2026-02-05 12:00`

- Decision impact:
- The redesign must not treat current ITEE output as a trustworthy final direction owner yet.
- The next step should redesign ownership in two parts:
- `ITEE` should emit directional permission states instead of acting like a hard binary winner
- `Avandra` should stop independently choosing the final side from zone alone

- Validation result:
- The twenty logical windows were reused from `TASK-0253`.
- The comparison used `backtest/output/task0245_v2_active_smoke_prewar_1m_wallstalefix/blueprint_candle_audit.csv`.
- No code or config changes were made.

- Changed files:
- `task_manager/index.md`
- `task_manager/done/TASK-0258-measure-itee-direction-accuracy-on-logical-windows-2026-03-28_12-06-16.md`

- Follow-up or blocker:
- Open a new task to redesign direction ownership between `ITEE` and `Avandra` using this accuracy result as the acceptance baseline.
