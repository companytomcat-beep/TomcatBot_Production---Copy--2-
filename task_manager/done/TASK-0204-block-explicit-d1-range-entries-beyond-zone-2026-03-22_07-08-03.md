# TASK-0204

- ID: TASK-0204
- Title: Block explicit D1-range entries beyond Avandra zone
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0203]
- Created At: 2026-03-22 07:08:03
- Updated At: 2026-03-22 07:14:32

## Summary
- Hard-block the explicit `D1_RANGE` path when the effective market-entry has already crossed the active Avandra entry zone in trade direction, then measure the impact on the isolated USDJPY month run.

## Context
- `TASK-0203` removed the uncertain-regime leak, but the surviving `2026-02-09` buy path still dominates losses.
- Fresh focused analysis on `backtest/output/task0203_prewar_1m_20260322_060502` showed:
  - all accepted buy rows are outside the Avandra zone
  - all executed buys that had already moved beyond the zone in trade direction lost
  - the current explicit `D1_RANGE` gate checks side/zone alignment only, not effective-entry position versus the zone
- This points to a narrower semantic leak in the explicit range-contract path under market-style entry anchoring.

## Scope
- In scope:
- add one narrow acceptance guard for explicit `D1_RANGE`
- add targeted regression coverage for the new guard
- rerun the isolated USDJPY month and compare trade mix and quality
- Out of scope:
- broad ITEE tuning
- trade-management changes
- non-`D1_RANGE` execution paths

## Constraints
- Keep the change localized to the explicit `D1_RANGE` contract.
- Do not touch user-dirty docs or workspace files.
- Preserve accepted paths that are not already beyond the zone in trade direction.

## Assumptions
- The focused `2026-02-09` audit is representative enough to justify a narrow contract fix.
- Blocking overshot zone entries is safer than loosening or retuning thresholds.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted runtime-bridge tests for explicit `D1_RANGE` acceptance/rejection
- isolated real-data rerun on the USDJPY month calibration profile
- Before/after comparison required: yes
- If yes, compare:
- `backtest/output/task0203_prewar_1m_20260322_060502`
- new rerun produced by this task
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- focused backtest rerun with `config/profiles/usdjpy_single_symbol_calibration.yaml`
- Behavior that must remain unchanged:
- non-overshot explicit `D1_RANGE` acceptance

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `task_manager/index.md`
- this task file
- Files expected to be created:
- one new backtest output directory for the rerun
- Files that must remain unchanged:
- `docs/trade_execution_audit_summary.md`
- `.obsidian/workspace.json`

## Risks / Regression Watch
- Possible failure modes:
- over-blocking valid range entries that intentionally start before zone touch
- hiding a deeper quality problem behind one surface contract
- Sensitive logic that needs extra review:
- explicit `D1_RANGE` acceptance gate
- signal-bar-close entry semantics versus zone context
- Rollback or containment note:
- revert only the narrow zone-position guard if the rerun shows collateral damage without quality recovery

## Execution Notes
- Suggested implementation path:
- add a helper for “entry already beyond zone in trade direction”
- wire it into the explicit `D1_RANGE` acceptance/reject-reason path
- validate with a focused rerun and compare against `TASK-0203`
- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- Important references:
- `backtest/output/task0203_prewar_1m_20260322_060502/blueprint_rearm_buy_day_2026-02-09.md`
- `backtest/output/task0203_prewar_1m_20260322_060502/loss_cluster_time_mgmt_audit.md`

## Handoff Notes
- If execution cannot complete, record the blocker and exact technical reason before moving the task.

## Result
- The explicit `D1_RANGE` gate in `core/strategy_blueprint/runtime_bridge.py` now rejects signals whose effective entry has already crossed the active setup zone in trade direction.
- The new rejection is surfaced explicitly as `D1_RANGE_ENTRY_BEYOND_ZONE`.
- Targeted regression coverage now proves:
- overshot explicit `D1_RANGE` entries are blocked under `signal_bar_close`
- before-zone explicit `D1_RANGE` entries still pass
- Fresh isolated month rerun completed at:
- `backtest/output/task0204_prewar_1m_20260322_070803`
- Before/after versus `TASK-0203`:
- trades: `13 -> 10`
- blueprint accepted rows: `44 -> 29`
- `D1_RANGE_ENTRY_BEYOND_ZONE` rejects surfaced: `0 -> 15`
- buy trades: `10 -> 7`
- sell trades: `3 -> 3`
- net profit: `-216.67 -> -186.44`
- max drawdown: `7.13% -> 5.70%`
- profit factor: `0.011461 -> 0.009839`
- win rate: `23.08% -> 20.00%`
- Focused `2026-02-09` buy-day audit shows the new guard removed the targeted leak:
- accepted buy rows: `30 -> 20`
- executed buy trades: `9 -> 6`
- executed rows already beyond zone in trade direction: `5 -> 0`
- surviving executed buys are all still `BEFORE_ZONE`
- `TP1` hits remain `0 / 6`
- This means the overshot-zone leak is closed, but the surviving before-zone market-entry path is still low quality.

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- Result: passed (`6 passed`)
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: passed
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-01-20 --end 2026-02-20 --window-id TASK0204_PREWAR_1M --label TASK0204_PREWAR_1M --run-id task0204_prewar_1m_20260322_070803 --skip-post-backtest --log-level INFO`
- Result: passed
- Additional focused diagnostics:
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0204_prewar_1m_20260322_070803 --symbol USDJPY --start 2026-02-09T00:00:00+00:00 --end 2026-02-10T00:00:00+00:00 --direction BUY --output backtest/output/task0204_prewar_1m_20260322_070803/blueprint_rearm_buy_day_2026-02-09.md`
- `python tools/loss_cluster_time_audit.py --run-dir backtest/output/task0204_prewar_1m_20260322_070803 --out-md backtest/output/task0204_prewar_1m_20260322_070803/loss_cluster_time_mgmt_audit.md`
- Result: passed

## Risks / Limitations
- The change is intentionally narrow and only blocks entries that have already overshot the setup zone in trade direction.
- The remaining buy-side leak is now more explicit: accepted `D1_RANGE + Choppy_Wait + Weakening` rows still schedule market entries before zone interaction and still fail to reach `TP1`.
- Profit factor and win rate did not improve on this slice, so the next step must focus on the surviving before-zone semantics rather than treating this guard as sufficient quality recovery.
