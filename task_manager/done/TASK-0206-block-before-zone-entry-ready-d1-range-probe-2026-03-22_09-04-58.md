# TASK-0206

- ID: TASK-0206
- Title: Block before-zone entry-ready D1-range probe path
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0205]
- Created At: 2026-03-22 09:04:58
- Updated At: 2026-03-22 09:09:54

## Summary
- Tighten the surviving `ITEE entry_ready = true` `D1_RANGE_H4_H1_*` branch so market-style blueprint entries cannot be accepted before price reaches the active Avandra entry zone.

## Context
- `TASK-0205` closed the explicit `D1_RANGE` before-zone leak, but one surviving USDJPY buy trade still passed on `2026-02-12T03:15:00+00:00`.
- Direct candle-audit evidence shows that surviving row is:
- `ITEE entry_ready = true`
- `ITEE entry_reason = D1_RANGE_H4_H1_BEARISH`
- `ITEE combined_bias = Range_Bearish_Probe`
- `Avandra status = CONDITIONAL`
- emitted/orchestrator entry `153.091`
- active zone `153.165 .. 153.204`
- effective zone position `BEFORE_ZONE`
- The runtime bridge currently hard-blocks before/beyond-zone entries only for the explicit non-entry-ready `D1_RANGE` bypass. The entry-ready probe branch bypasses that contract entirely.

## Scope
- In scope:
- add one narrow guard for `entry_ready` `D1_RANGE_H4_H1_*` rows whose market-style entry is outside the active zone in trade direction
- add targeted regression coverage for the rejected and accepted cases
- rerun the isolated USDJPY month and compare against `TASK-0205`
- Out of scope:
- changing Avandra scoring thresholds or killzone rules
- changing non-`D1_RANGE_H4_H1_*` entry-ready paths
- trade-management changes

## Constraints
- Keep the change localized to `core/strategy_blueprint/runtime_bridge.py` and its tests.
- Do not touch unrelated dirty files such as `docs/trade_execution_audit_summary.md` and `.obsidian/workspace.json`.
- Preserve valid inside-zone `D1_RANGE_H4_H1_*` rows.

## Assumptions
- A market-style `signal_bar_close` schedule for a `D1_RANGE_H4_H1_*` probe is not defensible when the emitted entry is still `BEFORE_ZONE` or already `BEYOND_ZONE`.
- The surviving `2026-02-12` buy is representative of the remaining contract leak after `TASK-0205`.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted runtime-bridge tests for `D1_RANGE_H4_H1_*` acceptance/rejection
- isolated real-data rerun on the USDJPY month calibration profile
- direct candle-audit verification on the surviving `2026-02-12` window
- Before/after comparison required: yes
- If yes, compare:
- `backtest/output/task0205_prewar_1m_20260322_080603`
- new rerun produced by this task
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-01-20 --end 2026-02-20 --window-id TASK0206_PREWAR_1M --label TASK0206_PREWAR_1M --run-id <new-run-id> --skip-post-backtest --log-level INFO`
- Behavior that must remain unchanged:
- explicit `D1_RANGE` before/beyond-zone guards added in `TASK-0204` and `TASK-0205`
- valid inside-zone `D1_RANGE_H4_H1_*` rows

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
- over-blocking valid probe entries that intentionally front-run the zone
- collapsing the already-small month to zero trades without proving the branch was semantically invalid
- Sensitive logic that needs extra review:
- interaction between `entry_ready`, `D1_RANGE_H4_H1_*`, and Avandra `CONDITIONAL`
- zone-position classification under `SIGNAL_BAR_CLOSE`
- Rollback or containment note:
- revert only the new probe-path guard if the rerun shows collateral damage without a defensible contract improvement

## Execution Notes
- Suggested implementation path:
- identify `D1_RANGE_H4_H1_*` as a separate narrow contract family
- reuse the existing normalized zone-position helper
- reject before/beyond-zone market entries for that family with explicit reasons
- validate with targeted tests and one isolated rerun
- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- Important references:
- `backtest/output/task0205_prewar_1m_20260322_080603/blueprint_candle_audit.csv`
- `backtest/output/task0205_prewar_1m_20260322_080603/backtest_report.json`

## Handoff Notes
- If execution cannot complete, the blocker and exact technical reason must be recorded before moving the task.

## Result
- `core/strategy_blueprint/runtime_bridge.py` now treats `entry_ready = true` `D1_RANGE_H4_H1_*` rows as a separate narrow probe contract once the setup has already reached `EXECUTE_READY`.
- That probe path now reuses the existing zone-position classifier and rejects market-style entries with dedicated reasons:
- `D1_RANGE_PROBE_ENTRY_BEFORE_ZONE`
- `D1_RANGE_PROBE_ENTRY_BEYOND_ZONE`
- The guard is intentionally late in the bridge, so non-executable rows still keep their original `STATE_NOT_EXECUTE_READY` reason instead of being relabeled too early.
- `tests/test_strategy_blueprint_runtime_bridge.py` now proves:
- before-zone probe rows are rejected
- beyond-zone probe rows are rejected
- inside-zone probe rows still emit a signal
- Fresh isolated month rerun completed at:
- `backtest/output/task0206_prewar_1m_20260322_090458`
- Before/after versus `TASK-0205`:
- trades: `2 -> 1`
- blueprint accepted rows: `2 -> 1`
- buy trades: `1 -> 0`
- sell trades: `1 -> 1`
- new reject reason surfaced: `D1_RANGE_PROBE_ENTRY_BEFORE_ZONE = 1`
- net profit: `-30.53 -> -14.81`
- max drawdown: `0.99% -> 0.53%`
- The surviving `2026-02-12T03:15:00+00:00` buy is now rejected exactly as intended:
- before: `SIGNAL_ACCEPTED`
- after: `D1_RANGE_PROBE_ENTRY_BEFORE_ZONE`
- The only remaining trade in the month is now the older `2026-02-06T07:45:00+00:00` sell from the explicit non-entry-ready `D1_RANGE` path.

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- Result: passed (`10 passed`)
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: passed
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-01-20 --end 2026-02-20 --window-id TASK0206_PREWAR_1M --label TASK0206_PREWAR_1M --run-id task0206_prewar_1m_20260322_090458 --skip-post-backtest --log-level INFO`
- Result: passed
- Direct audit query on `backtest/output/task0206_prewar_1m_20260322_090458/blueprint_candle_audit.csv`
- Result: passed; confirmed `2026-02-12T03:15:00+00:00` now rejects with `D1_RANGE_PROBE_ENTRY_BEFORE_ZONE` and the month has no accepted buy rows left

## Risks / Limitations
- The change only hardens the `entry_ready` probe family whose `entry_reason` starts with `D1_RANGE_H4_H1_`; it does not alter broader trend-aligned or other entry-ready branches.
- The month still has one losing sell trade, so this slice improves semantic cleanliness and capital damage but does not recover profitability.
- The next slice should inspect the remaining `2026-02-06` explicit sell path, especially whether the exhausted `D1_RANGE + Choppy_Wait + ASIA + PREMIUM` branch is still defensible.
