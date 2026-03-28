# Task Record

- ID: TASK-0226
- Title: Tighten v2 D1-range override with phase guard
- Status: done
- Priority: critical
- Dependencies: [TASK-0224, TASK-0225]
- Created At: 2026-03-27 13:18:40
- Updated At: 2026-03-27 13:31:40

## Summary
- Narrow the `v2` `D1_RANGE` override so it still frees real `Weakening` range-probe rows but stops the newly introduced `Exhausted` false positives.

## Context
- TASK-0224 proved the dominant real-data `v2` shadow gap is `D1_RANGE`.
- TASK-0225 added the first narrow override and reduced `D1_RANGE` count from `36` to `34`, but also created `5` fresh `v1_block_v2_trade` rows.
- The new false positives share one tight signature:
- `ITEE=Choppy_Wait`
- `entry_reason=D1_RANGE`
- `trend_phase=Exhausted`
- `tes=73.57`
- `AVANDRA=SET-READY SELL PREMIUM score=79`

## Scope
- In scope:
- Refine the `D1_RANGE` override in `core/strategy_blueprint_v2/fusion.py`.
- Add unit tests for `Weakening` versus `Exhausted` gate behavior.
- Rerun the same one-month `USDJPY` `v2_shadow` window.
- Regenerate the shadow gap audit and compare against TASK-0224 and TASK-0225.
- Out of scope:
- Broad redesign of other `v2` gates.
- Multi-window or multi-symbol calibration.

## Constraints
- No blind filter softening.
- The override must stay explicit and only target the observed real-data signature.
- Existing side-conflict and data-error protections must remain unchanged.

## Assumptions
- `ITEE trend_phase` and `tes` are reliable enough to separate valid `Weakening` range probes from invalid `Exhausted` ones in this window.
- The desired rows are still the `Weakening` cluster and the undesired new rows are the `Exhausted` cluster.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- `python -m pytest tests/test_strategy_blueprint_v2_fusion.py`
- `python backtest/run_backtest.py --config-path config/profiles/blueprint_v2_shadow_smoke.yaml --symbols USDJPY --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label PREWAR_1M --run-id task0226_v2_shadow_prewar_1m_phaseguard --output-dir backtest/output --skip-post-backtest`
- `python tools/blueprint_v2_shadow_gap_audit.py --input backtest/output/task0226_v2_shadow_prewar_1m_phaseguard/blueprint_candle_audit.csv --output-dir backtest/output/task0226_v2_shadow_gap_audit`
- Before/after comparison required: yes
- If yes, compare:
- Total changed rows
- `v1_block_v2_trade` rows
- `D1_RANGE` top-reason count
- Behavior that must remain unchanged:
- No new `ITEE_AVANDRA_SIDE_CONFLICT` regressions

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint_v2/fusion.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- `task_manager/index.md`
- Files expected to be created:
- `backtest/output/task0226_v2_shadow_prewar_1m_phaseguard/*`
- `backtest/output/task0226_v2_shadow_gap_audit/*`
- Files that must remain unchanged:
- Active runtime config
- Raw module engines

## Risks / Regression Watch
- Possible failure modes:
- Reverting fully back to TASK-0224 behavior
- Blocking the still-useful `Weakening` overrides
- Sensitive logic that needs extra review:
- `trend_phase` and `tes` use inside `D1_RANGE` exception path
- Rollback or containment note:
- If divergence worsens again, keep the phase guard change isolated and leave follow-up in `todo`.

## Execution Notes
- Suggested implementation path:
- Inspect changed-row signatures from TASK-0225
- Add `Weakening` and `tes` checks to the override
- Add explicit tests for `Exhausted` rejection
- Rerun the exact same one-month shadow window
- Code areas to inspect first:
- `core/strategy_blueprint_v2/fusion.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- `backtest/output/task0225_v2_shadow_gap_audit/blueprint_v2_shadow_gap_audit.json`
- Important references:
- `TASK-0224`
- `TASK-0225`

## Handoff Notes
- This task is registered for direct execution in the current chat.

## Result
- The `D1_RANGE` override now requires `ITEE trend_phase = Weakening` and `tes < 70`.
- The `Exhausted` false-positive cluster from TASK-0225 was fully removed.
- Shadow-gap comparison:
- TASK-0224 baseline: `39` changed rows, all `v1_trade_v2_block`
- TASK-0225 first attempt: `43` changed rows with `5` new `v1_block_v2_trade`
- TASK-0226 phase guard: `38` changed rows, `0` new `v1_block_v2_trade`, `1` `same_trade`
- Top remaining `v2` reason is still `D1_RANGE = 34`.
- Remaining dominant signature:
- `ITEE phase=Weakening`
- `combined_bias=Choppy_Wait`
- `D1=RANGE`
- mostly `H4=UP`, `H1=DOWN|RANGE`
- `AVANDRA=SET-READY`, `BUY`, `DISCOUNT`, score `69`

## Validation Result
- `python -m pytest tests/test_strategy_blueprint_v2_fusion.py` -> `8 passed`
- `py_compile` on touched files -> passed
- Shadow backtest rerun:
- `backtest/output/task0226_v2_shadow_prewar_1m_phaseguard`
- Wall-clock runtime: about `521.2s`
- Console summary: `12` trades, win rate `0.0`, net profit about `-188.65`
- Regenerated audit:
- `backtest/output/task0226_v2_shadow_gap_audit`

## Follow-up
- The next real blocker is no longer the `Exhausted` path.
- The remaining gap is the `Weakening + D1_RANGE + Choppy_Wait + AVANDRA SET-READY` cluster and needs a separate calibration task.
