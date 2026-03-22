# TASK-0207

- ID: TASK-0207
- Title: Block exhausted explicit D1-range execution path
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0206]
- Created At: 2026-03-22 10:05:30
- Updated At: 2026-03-22 10:14:15

## Summary
- Tighten the explicit non-entry-ready `D1_RANGE` contract so `Exhausted` rows cannot promote into market-style execution when the calibrated month shows only a losing exhausted sell cluster.

## Context
- `TASK-0206` closed the last surviving buy-side leak and left exactly one trade in the isolated USDJPY month.
- That remaining trade is the explicit `D1_RANGE` sell on `2026-02-06T07:45:00+00:00`.
- Read-only comparison across `TASK-0203` to `TASK-0206` shows all executed explicit `D1_RANGE + Exhausted` rows belong to the same `2026-02-06` sell cluster and all close by `stop_loss`.
- The active question is no longer zone geometry. The surviving row is already inside zone, so the next safe slice is a semantic guard on the exhausted explicit path itself.

## Scope
- In scope:
- add one narrow reject path for explicit non-entry-ready `D1_RANGE` rows whose ITEE phase is `Exhausted`
- add targeted regression coverage for reject and non-reject cases
- rerun the isolated USDJPY month and compare against `TASK-0206`
- Out of scope:
- changing entry-ready `D1_RANGE_H4_H1_*` probe behavior
- changing Avandra scoring, killzone rules, or trade management
- broad ITEE threshold tuning

## Constraints
- Keep the change localized to `core/strategy_blueprint/runtime_bridge.py` and its tests.
- Do not touch unrelated dirty files such as `docs/trade_execution_audit_summary.md` and `.obsidian/workspace.json`.
- Preserve existing before-zone, beyond-zone, and uncertain-regime guards.

## Assumptions
- The isolated real-data month is sufficient to justify a narrow contract hardening on the exhausted explicit path.
- Blocking explicit `D1_RANGE + Exhausted` rows is safer than retuning ITEE thresholds globally because the evidence is currently limited to one explicit family.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted runtime-bridge tests for explicit exhausted `D1_RANGE` rejection and non-exhausted preservation
- isolated real-data rerun on the USDJPY month calibration profile
- direct trade-count comparison versus `TASK-0206`
- Before/after comparison required: yes
- If yes, compare:
- `backtest/output/task0206_prewar_1m_20260322_090458`
- new rerun produced by this task
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-01-20 --end 2026-02-20 --window-id TASK0207_PREWAR_1M --label TASK0207_PREWAR_1M --run-id <new-run-id> --skip-post-backtest --log-level INFO`
- Behavior that must remain unchanged:
- explicit `D1_RANGE` uncertain, before-zone, and beyond-zone guards from `TASK-0203` to `TASK-0205`
- entry-ready probe guard from `TASK-0206`
- non-exhausted explicit `D1_RANGE` behavior

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- this task file
- Files expected to be created:
- one new backtest output directory for the rerun
- Files that must remain unchanged:
- `docs/trade_execution_audit_summary.md`
- `.obsidian/workspace.json`

## Risks / Regression Watch
- Possible failure modes:
- over-blocking rare exhausted range reversals that would still be valid outside this calibration month
- collapsing the month to zero trades without enough proof that the last exhausted path is semantically invalid
- Sensitive logic that needs extra review:
- interaction between explicit `D1_RANGE`, ITEE phase labels, and the late zone-position guards
- Rollback or containment note:
- revert only the exhausted-path guard if the rerun shows collateral damage without a defensible contract improvement

## Execution Notes
- Suggested implementation path:
- classify the exhausted explicit path inside `_explicit_d1_range_reject_reason`
- keep the guard limited to explicit non-entry-ready `D1_RANGE`
- validate with targeted tests and one isolated rerun
- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- Important references:
- `backtest/output/task0206_prewar_1m_20260322_090458/blueprint_candle_audit.csv`
- `backtest/output/task0206_prewar_1m_20260322_090458/backtest_trades.csv`
- `backtest/output/task0206_prewar_1m_20260322_090458/raw_data/USDJPY_M15.csv`

## Handoff Notes
- If execution cannot complete, the blocker and exact technical reason must be recorded before moving the task.

## Result
- `core/strategy_blueprint/runtime_bridge.py` now rejects the explicit non-entry-ready `D1_RANGE` path only when all of these are true together:
- setup state is `EXECUTE_READY`
- Avandra is `SET-READY`
- H4 zone still matches side
- entry is already inside the active zone
- ITEE phase is `Exhausted`
- The new explicit rejection reason is:
- `D1_RANGE_EXHAUSTED_PHASE`
- The guard is intentionally narrower than the first draft from this run:
- observation rows keep their original reasons
- before-zone and beyond-zone rows still surface their dedicated zone reasons
- entry-ready probe rows remain under the separate `TASK-0206` guard
- `tests/test_strategy_blueprint_runtime_bridge.py` now proves:
- exhausted explicit inside-zone rows are rejected
- non-exhausted aligned rows still pass
- the explicit-contract acceptance helper returns `False` for exhausted rows even when zone alignment is otherwise valid
- Fresh isolated month rerun completed at:
- `backtest/output/task0207_prewar_1m_20260322_101252`
- Before/after versus `TASK-0206`:
- trades: `1 -> 0`
- blueprint accepted rows: `1 -> 0`
- net profit: `-14.81 -> 0.0`
- max drawdown: `0.53% -> 0.0%`
- new reject surfaced exactly once:
- `D1_RANGE_EXHAUSTED_PHASE = 1`
- Direct audit validation on `2026-02-06T07:45:00+00:00` now shows:
- before: `SIGNAL_ACCEPTED`
- after: `D1_RANGE_EXHAUSTED_PHASE`
- The calibrated month now has no surviving executed `D1_RANGE` path.

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- Result: passed (`11 passed`)
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: passed
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-01-20 --end 2026-02-20 --window-id TASK0207_PREWAR_1M --label TASK0207_PREWAR_1M --run-id task0207_prewar_1m_20260322_101252 --skip-post-backtest --log-level INFO`
- Result: passed
- Direct audit queries on `backtest/output/task0207_prewar_1m_20260322_101252/blueprint_candle_audit.csv`
- Result: passed; confirmed `2026-02-06T07:45:00+00:00` now rejects with `D1_RANGE_EXHAUSTED_PHASE`, total accepted rows are `0`, and this new reason appears exactly once

## Risks / Limitations
- The month now collapses to zero trades, which improves semantic cleanliness and removes the last measured loss but does not yet restore a defensible executable path.
- The new guard is limited to the explicit non-entry-ready `D1_RANGE` family after zone alignment, so it does not alter broader ITEE thresholds or probe families.
- The next slice should inspect which non-exhausted or non-`D1_RANGE` candidate family is the first defensible path to recover, rather than reopening exhausted range execution.
