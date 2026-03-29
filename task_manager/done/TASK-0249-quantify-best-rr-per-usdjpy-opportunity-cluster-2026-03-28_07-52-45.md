# Task Record

- ID: TASK-0249
- Title: Quantify best RR per USDJPY opportunity cluster
- Status: done
- Priority: critical
- Dependencies: [TASK-0245, TASK-0247, TASK-0248]
- Created At: 2026-03-28 07:52:45
- Updated At: 2026-03-28 08:00:21

## Summary
- Quantify the maximum achievable RR for the first strong USDJPY cluster and the other relevant monthly clusters using the actual setup geometry.

## Context
- The user wants to know whether the first strong cluster was inherently weak or whether the target policy was the real issue.
- The same question should be extended to the other monthly opportunity clusters to guide calibration.

## Scope
- In scope:
- compute best achievable RR on the first strong cluster
- quantify whether Avandra TP1 would have been hit
- estimate best achievable RR on the other main clusters in the same month
- Out of scope:
- code changes unless a fresh bug is confirmed

## Constraints
- Analytical task only unless a confirmed defect appears.

## Assumptions
- Monthly USDJPY window is `2026-01-28` to `2026-02-27`.

## Done Criteria
- [x] First strong cluster has a numeric max-R answer.
- [x] Other main clusters have comparable max-R estimates.
- [x] A clear conclusion is given about cluster quality versus TP policy.

## Validation
- Required checks:
- artifact inspection and numeric calculation
- Before/after comparison required: no
- Tests or commands to run:
- none unless a new bug is found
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
- mixing signal-entry geometry with fill-entry geometry
- Sensitive logic that needs extra review:
- cluster grouping and max-favorable-excursion interpretation
- Rollback or containment note:
- analytical task only

## Execution Notes
- Suggested implementation path:
- inspect accepted monthly clusters from candle audit
- compute risk distance and best favorable move until invalidation/exit horizon
- compare Wall TP and Avandra TP ladders
- Important references:
- `backtest/output/task0245_v2_active_smoke_prewar_1m_wallstalefix/blueprint_candle_audit.csv`
- `backtest/output/task0246b_v2_active_fast_prewar_1m_entryindexfix/raw_data/USDJPY_M15.csv`

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.

## Final Report
- Outcome summary:
- The monthly USDJPY opportunity clusters were quantified directly from setup geometry against raw M15 candles.
- The first strong cluster on `2026-02-06 08:00 UTC` was intrinsically weak under raw setup geometry and offered only about `0.112R` before the original stop.
- The best monthly cluster was `2026-01-29 17:30 UTC`, which offered about `4.288R` before the original stop and would have hit both the first Wall target and the first Avandra target immediately.

- Main findings:
- Unique monthly setup geometries collapsed into three main opportunity clusters and seven distinct setup variants.
- Cluster `2026-01-29 17:30 UTC`:
- `SELL`, entry `153.3355`, stop `153.49`, risk `0.1545`
- best favorable move before stop: `0.6625`
- max achievable reward-to-risk: `4.2880R`
- Wall `TP1 = 153.03795` hit on the same bar
- Avandra `TP1 = 153.03795` hit on the same bar
- original stop was only hit much later at `2026-01-30 02:30 UTC`
- Cluster `2026-02-06 08:00 UTC`:
- `SELL`, entry `156.7295`, stop `157.295`, risk `0.5655`
- best favorable move before stop: `0.0635`
- max achievable reward-to-risk from raw setup geometry: `0.1123R`
- Wall `TP1 = 155.006` was never hit
- Avandra `TP1 = 156.6465` was also never hit
- original stop was hit at `2026-02-09 00:00 UTC`
- Variant `2026-02-06 09:30 UTC` was even weaker:
- `SELL`, entry `156.7060`, stop `157.295`, risk `0.5890`
- max achievable reward-to-risk: `0.0000R`
- Cluster `2026-02-25` variants were dead on arrival:
- `08:30 UTC`: max achievable reward-to-risk `0.0000R`
- `08:45 UTC`: max achievable reward-to-risk `0.0000R`
- `09:30 UTC`: max achievable reward-to-risk `0.0000R`
- `09:45 UTC`: max achievable reward-to-risk `0.0000R`
- For the first strong cluster, the earlier impression that Avandra `TP1` might have been hit came from actual market-fill geometry, not raw setup geometry. Under raw setup geometry, even Avandra `TP1` was not reached.

- Validation result:
- Raw setup geometry was read from:
- `backtest/output/task0245_v2_active_smoke_prewar_1m_wallstalefix/blueprint_candle_audit.csv`
- Future price path was replayed from:
- `backtest/output/task0246b_v2_active_fast_prewar_1m_entryindexfix/raw_data/USDJPY_M15.csv`
- No code changes were made.

- Changed files:
- `task_manager/index.md`
- `task_manager/done/TASK-0249-quantify-best-rr-per-usdjpy-opportunity-cluster-2026-03-28_07-52-45.md`

- Follow-up or blocker:
- The next root-cause step should focus on why the coordinator accepted the weak `2026-02-06` cluster as strong while the only clearly rich cluster in the month was `2026-01-29`.
