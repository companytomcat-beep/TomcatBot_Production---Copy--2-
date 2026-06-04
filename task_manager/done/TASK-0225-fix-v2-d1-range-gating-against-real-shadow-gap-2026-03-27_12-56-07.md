# Task Record

- ID: TASK-0225
- Title: Fix v2 D1-range gating against real shadow gap
- Status: done
- Priority: critical
- Dependencies: [TASK-0224]
- Created At: 2026-03-27 12:56:07
- Updated At: 2026-06-03 18:30:00

## Summary
- Repair the `v2` fusion contract for real-data `D1_RANGE` cases where `ITEE` reports `Choppy_Wait` but `AVANDRA` is already `SET-READY`, then rerun the fixed USDJPY shadow window and compare the divergence.

## Context
- TASK-0224 showed the raw lab is healthy but the real-data shadow gap is dominated by `D1_RANGE`.
- On the fixed one-month `USDJPY` prewar window, `39` changed rows were found and `36` of them were `D1_RANGE` with the signature `ITEE=Choppy_Wait | AVANDRA=SET-READY`.

## Scope
- In scope:
- Adjust `v2` fusion so strict `D1_RANGE` cases can use a controlled Avandra-backed range-probe path.
- Add targeted unit tests.
- Rerun the same real-data `v2_shadow` window and compare changed rows before/after.
- Out of scope:
- Broad redesign of other `v2` gates.
- Full historical recalibration.

## Constraints
- No blind softening of filters.
- The new path must stay narrow and explicit.
- Side conflicts and weak `AVANDRA` states must still be blocked.

## Assumptions
- `AVANDRA` is trustworthy enough to resolve side in narrow `D1_RANGE` cases when it is truly `SET-READY` and zone-aligned.
- The dominant shadow gap should shrink materially if this contract is repaired.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Stop Reason
- The first narrow override reduced the dominant `D1_RANGE` divergence slightly but introduced `5` new `v1_block_v2_trade` rows.
- The new divergences are clustered in `ITEE=Choppy_Wait`, `trend_phase=Exhausted`, `tes=73.57`, `AVANDRA=SET-READY SELL PREMIUM score=79`.
- A tighter follow-up was split into `TASK-0226` instead of widening the same change in-place.

## Partial Result
- Implemented the first `D1_RANGE -> AVANDRA` override in `core/strategy_blueprint_v2/fusion.py`.
- Added targeted unit tests in `tests/test_strategy_blueprint_v2_fusion.py`.
- Regenerated the one-month `USDJPY` shadow run and gap audit.
- Before/after outcome:
- `changed rows: 39 -> 43`
- `D1_RANGE reason count: 36 -> 34`
- `new divergences introduced: 5`

## Validation
- Required checks:
- New unit tests for `D1_RANGE` override pass.
- Same real-data shadow backtest reruns successfully.
- Shadow gap audit is regenerated and compared against TASK-0224 baseline.
- Before/after comparison required: yes
- If yes, compare:
- Changed row count
- `D1_RANGE` top-reason count
- Trade count on the shadow run
- Tests or commands to run:
- `python -m pytest tests/test_strategy_blueprint_v2_fusion.py`
- `python backtest/run_backtest.py --config-path config/profiles/blueprint_v2_shadow_smoke.yaml --symbols USDJPY --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label PREWAR_1M --run-id task0225_v2_shadow_prewar_1m_gapfix --output-dir backtest/output --skip-post-backtest`
- `python tools/blueprint_v2_shadow_gap_audit.py --input backtest/output/task0225_v2_shadow_prewar_1m_gapfix/blueprint_candle_audit.csv --output-dir backtest/output/task0225_v2_shadow_gap_audit`

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint_v2/fusion.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- Files expected to be created:
- `backtest/output/task0225_v2_shadow_prewar_1m_gapfix/*`
- `backtest/output/task0225_v2_shadow_gap_audit/*`

## Risks / Regression Watch
- Possible failure modes:
- Letting too many range/chop cases through
- Accidentally breaking existing side-conflict protections
- Sensitive logic that needs extra review:
- `D1_RANGE` side resolution and zone alignment checks

## Handoff Notes
- This task is registered for direct execution in the current chat.


## Closure (2026-06-03)
- Status changed to **done** during TASK-0277 housekeeping on branch cursor.
- Note: Stopped intentionally; continued in TASK-0226 (done).
