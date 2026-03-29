# Task Record

- ID: TASK-0247
- Title: Audit strong cluster stall TP source and entry-fill drift
- Status: done
- Priority: critical
- Dependencies: [TASK-0245, TASK-0246]
- Created At: 2026-03-28 06:44:50
- Updated At: 2026-03-28 06:50:30

## Summary
- Explain why the first strong USDJPY cluster was labeled stalled, identify whether TP came from Wall Hunter or Avandra, and quantify any drift between setup price and actual fill price.

## Context
- TASK-0246 fixed the false early trailing/break-even bug caused by profile loading.
- The remaining executed USDJPY trade is now a clean reference for understanding setup quality versus execution quality.
- The user explicitly asked whether the trade was really strong if time management still classified it as stalled, and whether entry-fill drift is also suppressing edge.

## Scope
- In scope:
- inspect the surviving `2026-02-06` USDJPY sell cluster
- identify TP source and any fallback path
- quantify setup-entry versus fill-entry drift
- explain why time management called the trade stalled
- Out of scope:
- broad retuning of all modules
- unrelated backtest engine changes

## Constraints
- Changes should stay limited unless a confirmed bug is found.
- Strong four-module confirmation contract from TASK-0244 must remain intact.

## Assumptions
- The strongest remaining reference cluster is still `2026-02-06`.

## Done Criteria
- [ ] TP source and fallback chain for the surviving trade are identified.
- [ ] Entry-fill drift is quantified on the same trade.
- [ ] Time-management stall classification is explained with evidence.
- [ ] Follow-up path for the next calibration step is documented.

## Validation
- Required checks:
- inspect audit/report artifacts from the latest reruns
- Before/after comparison required: no
- Tests or commands to run:
- targeted artifact inspection only unless a code bug is confirmed
- Behavior that must remain unchanged:
- no unrelated logic changes

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- Files expected to be created:
- none unless a code bug is confirmed
- Files that must remain unchanged:
- strategy and execution code unless a confirmed defect is found

## Risks / Regression Watch
- Possible failure modes:
- misclassifying a weak setup as a management failure
- Sensitive logic that needs extra review:
- TP source precedence
- fill re-anchor
- time-management progress logic
- Rollback or containment note:
- if no defect is confirmed, keep the task analytical only

## Execution Notes
- Suggested implementation path:
- inspect the latest trade record, management events, and candle audit around `2026-02-06`
- compare signal entry versus fill price and re-anchored levels
- inspect TP source fields from blueprint audit
- Code areas to inspect first:
- `backtest/output/task0246b_v2_active_fast_prewar_1m_entryindexfix/*`
- `backtest/output/task0245_v2_active_smoke_prewar_1m_wallstalefix/*`
- `core/strategy_blueprint_v2/fusion.py`
- Important references:
- `backtest/output/task0246b_v2_active_fast_prewar_1m_entryindexfix/backtest_trades.csv`
- `backtest/output/task0246b_v2_active_fast_prewar_1m_entryindexfix/management_events.csv`

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.
- If the executor cannot complete the task, the blocker and exact technical reason must be recorded.

## Final Report
- Outcome summary:
- The `2026-02-06` USDJPY sell was genuinely a strong four-module setup at the coordinator level, but time management later classified the live trade as stalled because its current progress turned negative after a limited initial move.

- Main findings:
- TP did not come from `Avandra`. The accepted setup used `Wall Hunter` targets:
- `tp_sources = [WALL_PROJECTED_PATH, WALL_POOL_SSL, WALL_POOL_SSL]`
- `projected_path = BEARISH_CONTINUATION_TO_SELL_SIDE_LIQUIDITY`
- `tp1 = 155.006`
- `Avandra` TP ladder for the same row was much closer (`156.6465`, `156.1455`, `156.517`) and was not chosen.
- The setup entry and actual fill were different:
- signal/setup entry = `156.7295`
- actual fill = `156.832`
- drift = `+0.1025`
- For this SELL trade, that was a better price, not a worse one. The system then re-anchored SL/TP to preserve the same geometry:
- setup SL/TP = `157.295 / 155.006`
- re-anchored fill SL/TP = `157.3975 / 155.1085`
- The setup RR stayed about `3.05R`; TP was not inflated by fallback or by `Avandra`.
- Time management called the trade stalled because it evaluates current progress, not setup strength. By `2026-02-06T12:30:00+00:00`, the trade had:
- best favorable move about `0.166` price units, or only about `0.293R`
- current close progress about `-0.141R`
- age about `17-18` bars depending on signal-vs-fill indexing
- With `time_mgmt_grace_bars = 12` and `time_mgmt_min_progress_r = 0.2`, that is correctly classified as stalled by the current contract.
- The strong-setup label and the later stalled-trade label are therefore not contradictory: one describes entry quality, the other describes post-entry follow-through.
- A smaller structural inconsistency was also confirmed in the accepted row:
- `Ghost` raw candidates contained an invalid `M15` stop (`156.593`) for SELL and a valid `H4` stop (`157.295`)
- The final setup correctly chose `sl_source = GHOST_H4`

- Validation result:
- artifact inspection only
- files inspected:
- `backtest/output/task0245_v2_active_smoke_prewar_1m_wallstalefix/blueprint_candle_audit.csv`
- `backtest/output/task0246b_v2_active_fast_prewar_1m_entryindexfix/backtest_trades.csv`
- `backtest/output/task0246b_v2_active_fast_prewar_1m_entryindexfix/management_events.csv`

- Changed files:
- `task_manager/index.md`

- Follow-up or blocker:
- No new code bug was confirmed in this step.
- Next useful step is upstream:
- explain why a structurally strong sell only produced `0.293R` follow-through
- continue auditing `ITEE` range-probe / D1-range context and whether the accepted cluster was still too weak despite passing the strong contract
