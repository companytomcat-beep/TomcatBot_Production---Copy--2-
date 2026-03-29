# Task Record

- ID: TASK-0248
- Title: Explain why first strong USDJPY cluster did not win
- Status: done
- Priority: critical
- Dependencies: [TASK-0245, TASK-0246, TASK-0247]
- Created At: 2026-03-28 06:55:00
- Updated At: 2026-03-28 06:57:00

## Summary
- Explain the exact reason the first strong USDJPY cluster did not reach take-profit, and assess whether a hybrid TP policy using Avandra for early targets is justified.

## Context
- The user explicitly asked why a strong four-module setup still failed.
- TASK-0247 already confirmed TP source, entry-fill drift, and time-management behavior for the `2026-02-06` sell cluster.

## Scope
- In scope:
- summarize root cause using the existing audit evidence
- quantify whether Avandra TP1 would have been hit
- recommend whether hybrid TP logic is technically justified
- Out of scope:
- implementing hybrid TP in this task

## Constraints
- No unrelated code changes.

## Assumptions
- The relevant reference trade is the `2026-02-06T08:00:00+00:00` USDJPY sell cluster.

## Done Criteria
- [ ] Root cause of the non-winning trade is stated numerically.
- [ ] TP-source comparison between Wall Hunter and Avandra is documented.
- [ ] A clear recommendation is given for the next calibration step.

## Validation
- Required checks:
- artifact inspection only
- Before/after comparison required: no
- Tests or commands to run:
- none unless a new code bug is found
- Behavior that must remain unchanged:
- no code changes

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- Files expected to be created:
- none
- Files that must remain unchanged:
- code files

## Risks / Regression Watch
- Possible failure modes:
- confusing strong direction agreement with realistic TP geometry
- Sensitive logic that needs extra review:
- target-source precedence in `Fusion`
- Rollback or containment note:
- analytical task only

## Execution Notes
- Suggested implementation path:
- use TASK-0247 evidence
- compare Wall target distance, Avandra TP distance, and realized MFE
- Important references:
- `backtest/output/task0245_v2_active_smoke_prewar_1m_wallstalefix/blueprint_candle_audit.csv`
- `backtest/output/task0246b_v2_active_fast_prewar_1m_entryindexfix/backtest_trades.csv`

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.

## Final Report
- Outcome summary:
- The `2026-02-06` strong USDJPY sell did not fail because it was entered late at a bad price or because time management killed a winning trade. It failed because the chosen TP geometry was too ambitious for the actual follow-through of that cluster.

- Main findings:
- The accepted setup used `Wall Hunter` for TP:
- `tp_sources = [WALL_PROJECTED_PATH, WALL_POOL_SSL, WALL_POOL_SSL]`
- `tp1 = 155.006`
- `rr ≈ 3.05R`
- `Avandra` had a much nearer TP ladder:
- `156.6465`, `156.1455`, `156.517`
- Signal/setup entry versus actual fill:
- signal entry = `156.7295`
- fill = `156.832`
- drift = `+0.1025`
- On this SELL, the fill was actually better in price terms.
- After fill re-anchor:
- Wall TP1 became `155.1085`
- The trade's best favorable move was only `0.1660`, about `0.293R`
- Therefore Wall TP1 was never close to being hit.
- If TP1 had instead been based on `Avandra` and re-anchored with the same distance:
- Avandra TP1 distance from setup entry = `0.0830`
- Re-anchored TP1 from actual fill would be about `156.7490`
- The market later printed `156.6660`
- So an Avandra-based TP1 would likely have won, while the Wall-based TP1 could not.
- Time management only tightened the stop later and reduced the loss; it did not take a winning trade away.

- Validation result:
- artifact inspection only

- Changed files:
- `task_manager/index.md`

- Follow-up or blocker:
- The next sensible calibration step is a conditional hybrid target policy:
- on `range_probe` / `Exhausted` contexts, consider `Avandra` as TP1
- keep `Wall Hunter` as TP2/TP3 or runner target
