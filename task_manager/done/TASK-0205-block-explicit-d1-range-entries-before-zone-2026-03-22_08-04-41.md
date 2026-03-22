# TASK-0205

- ID: TASK-0205
- Title: Block explicit D1-range entries before Avandra zone
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0204]
- Created At: 2026-03-22 08:04:41
- Updated At: 2026-03-22 08:10:15

## Summary
- Tighten the explicit `D1_RANGE` contract so market-style blueprint entries are not accepted before price has reached the active Avandra entry zone.

## Context
- `TASK-0204` closed the overshot-zone leak for explicit `D1_RANGE`, but the isolated USDJPY month still keeps a low-quality buy branch on `2026-02-09`.
- Focused audit on `backtest/output/task0204_prewar_1m_20260322_070803/blueprint_rearm_buy_day_2026-02-09.md` shows all six surviving executed buys are still `BEFORE_ZONE`, not `IN_ZONE` or `BEYOND_ZONE`.
- Those surviving rows still share the same narrow acceptance signature:
- `BUY + D1_RANGE + Choppy_Wait + Weakening + ASIA + DISCOUNT`
- They still show `0 / 6` `TP1` reach and remain the dominant remaining loss day.
- This points to a second semantic leak in the explicit `D1_RANGE` bypass under `signal_bar_close`: the runtime is still scheduling market entries before zone interaction.

## Scope
- In scope:
- add one narrow explicit-`D1_RANGE` guard for before-zone market entries
- add targeted regression coverage for the new guard
- rerun the isolated USDJPY month and compare against `TASK-0204`
- Out of scope:
- changing Avandra thresholds or killzone logic
- trade-management tuning
- non-`D1_RANGE` execution paths

## Constraints
- Keep the change localized to the explicit `D1_RANGE` acceptance contract in the runtime bridge.
- Do not touch user-dirty files unrelated to this slice.
- Preserve already-valid `D1_RANGE` rows that are inside the entry zone.

## Assumptions
- For explicit `D1_RANGE` under market-style scheduling, accepting an emitted entry before zone interaction is less defensible than rejecting it.
- The focused `2026-02-09` buy-day audit is representative enough to justify a narrow contract hardening.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted runtime-bridge tests for explicit `D1_RANGE` acceptance/rejection
- isolated real-data rerun on the USDJPY month calibration profile
- focused buy-day audit after the rerun
- Before/after comparison required: yes
- If yes, compare:
- `backtest/output/task0204_prewar_1m_20260322_070803`
- new rerun produced by this task
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- focused backtest rerun with `config/profiles/usdjpy_single_symbol_calibration.yaml`
- focused blueprint rearm audit for `2026-02-09`
- Behavior that must remain unchanged:
- explicit `D1_RANGE` rows whose effective entry is already inside the active zone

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
- over-blocking valid `D1_RANGE` entries that intentionally front-run the zone
- collapsing the already-small buy branch without enough quality recovery
- Sensitive logic that needs extra review:
- signal-bar-close entry semantics versus Avandra zone position
- explicit `D1_RANGE` accept/reject reasons and telemetry labels
- Rollback or containment note:
- revert only the new before-zone guard if the rerun shows collateral damage without defensible semantic improvement

## Execution Notes
- Suggested implementation path:
- classify emitted entry as `BEFORE_ZONE` / `IN_ZONE` / `BEYOND_ZONE`
- reject explicit `D1_RANGE` when the effective market-style entry is still before the zone
- validate with targeted tests and one isolated rerun
- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- Important references:
- `backtest/output/task0204_prewar_1m_20260322_070803/blueprint_rearm_buy_day_2026-02-09.md`
- `backtest/output/task0204_prewar_1m_20260322_070803/backtest_report.json`

## Handoff Notes
- If execution cannot complete, the blocker and exact technical reason must be recorded before moving the task.

## Result
- The explicit `D1_RANGE` gate in `core/strategy_blueprint/runtime_bridge.py` now classifies the effective emitted entry relative to the active Avandra zone as `BEFORE_ZONE`, `IN_ZONE`, or `BEYOND_ZONE`.
- The explicit bypass now rejects `BEFORE_ZONE` entries with a dedicated reason:
- `D1_RANGE_ENTRY_BEFORE_ZONE`
- The earlier `BEYOND_ZONE` guard stays active and now shares the same normalized zone-position helper.
- Regression coverage now proves:
- before-zone explicit `D1_RANGE` entries are rejected under `signal_bar_close`
- inside-zone explicit `D1_RANGE` entries still pass
- the earlier beyond-zone rejection still holds
- Fresh isolated month rerun completed at:
- `backtest/output/task0205_prewar_1m_20260322_080603`
- Before/after versus `TASK-0204`:
- trades: `10 -> 2`
- blueprint accepted rows: `29 -> 2`
- buy trades: `7 -> 1`
- sell trades: `3 -> 1`
- explicit `D1_RANGE_ENTRY_BEFORE_ZONE` rejects surfaced: `0 -> 27`
- net profit: `-186.44 -> -30.53`
- max drawdown: `5.70% -> 0.99%`
- profit factor: `0.009839 -> 0.0`
- win rate: `20.00% -> 0.00%`
- Direct `blueprint_candle_audit.csv` validation on `2026-02-09` shows the targeted branch is fully closed:
- accepted rows on the day: `0`
- accepted buy rows: `0`
- `D1_RANGE_ENTRY_BEFORE_ZONE` rejects on the day: `20`
- dominant day reasons: `D1_RANGE = 54`, `D1_RANGE_ENTRY_BEFORE_ZONE = 20`, `D1_RANGE_ENTRY_BEYOND_ZONE = 10`
- The only surviving buy trade in the month is no longer from the explicit bypass:
- signal time `2026-02-12T03:15:00+00:00`
- ITEE `entry_ready = true`
- ITEE reason `D1_RANGE_H4_H1_BEARISH`
- Avandra status `CONDITIONAL`
- This means the explicit before-zone leak is now closed, and the next blocker has shifted to a different branch.

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- Result: passed (`7 passed`)
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: passed
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-01-20 --end 2026-02-20 --window-id TASK0205_PREWAR_1M --label TASK0205_PREWAR_1M --run-id task0205_prewar_1m_20260322_080603 --skip-post-backtest --log-level INFO`
- Result: passed
- Direct audit query on `backtest/output/task0205_prewar_1m_20260322_080603/blueprint_candle_audit.csv`
- Result: passed; confirmed `2026-02-09` has `0` accepted buys and `20` `D1_RANGE_ENTRY_BEFORE_ZONE` rejects
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0205_prewar_1m_20260322_080603 --symbol USDJPY --start 2026-02-09T00:00:00+00:00 --end 2026-02-10T00:00:00+00:00 --direction BUY --output backtest/output/task0205_prewar_1m_20260322_080603/blueprint_rearm_buy_day_2026-02-09.md`
- Result: produced a placeholder report claiming candle audit was missing even though the CSV exists; not treated as a blocker for this slice

## Risks / Limitations
- The change is intentionally narrow and only hardens the explicit `D1_RANGE` bypass; it does not address before-zone entries that arrive through other entry-ready paths.
- Trade count collapsed sharply and the month now has only two losing trades, so this slice improves capital damage but does not recover profitability.
- The next slice should inspect the surviving `2026-02-12` buy, which comes from `ITEE entry_ready = true` plus Avandra `CONDITIONAL`, not from the explicit bypass that was just tightened.
