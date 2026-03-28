# Task Record

- ID: TASK-0232
- Title: Audit zero-win v2 trades and find major bugs
- Status: done
- Priority: critical
- Dependencies: [TASK-0230]
- Created At: 2026-03-27 14:51:45
- Updated At: 2026-03-27 15:08:03

## Summary
- Audit the current one-month `USDJPY` `v2_active_fast` run that produced `11` trades with `0` wins, isolate the shared technical bugs behind those losses, and apply the next narrow fix if the signature is clear.

## Context
- TASK-0230 moved `v2_active_fast` from `1` trade to `11` trades by fixing side-invalid `Ghost` stop handling.
- Despite that improvement, the run still has `0` wins, `profit factor = 0.0`, and all exits are `stop_loss`.
- The user explicitly asked to continue step by step until the large bugs behind this behavior are found.

## Scope
- In scope:
- Read the current `11` executed `v2_active_fast` trades and their emitted setup geometry.
- Identify the dominant shared failure signature across the zero-win cluster.
- Confirm whether the failure is upstream setup geometry, target selection, or post-fill management.
- Apply one narrow code fix only if the next bug signature is clear and testable.
- Out of scope:
- Broad redesign of multiple modules at once.
- Multi-symbol work or new calibration windows.

## Constraints
- No blind loosening of filters.
- Keep fixes tied to observed real-data evidence from the current one-month `USDJPY` run.
- Preserve the fast-iteration profile and avoid unrelated config churn.

## Assumptions
- The current one-month fixed window remains the reference window.
- The next major bug should be visible in the shared structure of the executed losers.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Re-read the current fast run trade log and relevant candle-audit rows for executed signals.
- If a code fix is applied, rerun targeted tests and the one-month fast run.
- Before/after comparison required: yes
- If yes, compare:
- win count
- net profit / profit factor
- dominant blueprint reasons and setup geometry
 - Executed:
 - `python -m pytest tests\test_strategy_blueprint_v2_fusion.py tests\test_strategy_blueprint_v2_runtime_shadow.py`
 - `py_compile` for touched fusion files
 - One-month fast rerun: `task0232_v2_active_fast_prewar_1m_wallconflictfix`
 - One-month shadow rerun: `task0232_v2_shadow_prewar_1m_wallconflictfix`
 - Shadow-gap audit rerun: `task0232_v2_shadow_gap_audit_wallconflictfix`

## Outcome
- Confirmed major bug:
- `v2` was executing `BUY` setups while `Wall Hunter` simultaneously reported a strong bearish continuation path.
- Evidence on real data:
- all `10` executed `BUY` trades in the zero-win cluster had
- `side = BUY`
- `wall_projected_path = BEARISH_CONTINUATION_TO_SELL_SIDE_LIQUIDITY`
- `tp_source = WALL_POOL_BSL`
- Narrow fix applied:
- added explicit `WALL_PATH_SIDE_CONFLICT` block in `core/strategy_blueprint_v2/fusion.py`
- Main effect on one-month `USDJPY` fast active run:
- trades: `11 -> 1`
- buy trades: `10 -> 0`
- net profit: `-66.94 -> -1.45`
- max drawdown: `2.72% -> 0.06%`
- profit factor remained `0.0`
- Main effect on shadow gap:
- changed rows remain `39`, but the dominant reason became explicit and explainable:
- `WALL_PATH_SIDE_CONFLICT = 30`
- `RR_BELOW_FLOOR = 5`
- `ITEE_AVANDRA_SIDE_CONFLICT = 3`
- Remaining executed path:
- only one `SELL` trade remains
- this trade uses `SL_FALLBACK_TO_AVANDRA` and `TP_FALLBACK_TO_AVANDRA`
- therefore the remaining loser is no longer part of the removed major bug cluster
- Follow-up implication:
- the original “11 trades, 0 wins” condition was largely produced by one large wall-side conflict bug
- after removing it, the next focused audit should target the fallback-only sell path and the five `SETUP_READY` rows that still fail on `RR`

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- Possible narrow logic files if a concrete bug is confirmed.
- Files expected to be created:
- Optional new backtest output folders and focused audit outputs.
- Files that must remain unchanged:
- Unrelated modules and profiles.

## Output / Changed Files
- `core/strategy_blueprint_v2/fusion.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- `backtest/output/task0232_v2_active_fast_prewar_1m_wallconflictfix/backtest_report.json`
- `backtest/output/task0232_v2_active_fast_prewar_1m_wallconflictfix/backtest_trades.csv`
- `backtest/output/task0232_v2_shadow_prewar_1m_wallconflictfix/backtest_report.json`
- `backtest/output/task0232_v2_shadow_gap_audit_wallconflictfix/blueprint_v2_shadow_gap_audit.json`
- `backtest/output/task0232_v2_shadow_gap_audit_wallconflictfix/blueprint_v2_shadow_gap_audit.md`
- `task_manager/in_progress/TASK-0232-audit-zero-win-v2-trades-and-find-major-bugs-2026-03-27_14-51-45.md`

## Risks / Regression Watch
- Possible failure modes:
- Misclassifying a weak edge problem as a pure code bug.
- Fixing one loser cluster while breaking the surviving sell path.
- Sensitive logic that needs extra review:
- `Wall Hunter` target-path interpretation versus trade side.
- `v2` target selection and post-fill management interactions.

## Handoff Notes
- This task is registered for direct execution in the current chat.
