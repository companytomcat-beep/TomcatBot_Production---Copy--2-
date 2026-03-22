- ID: TASK-0191
- Title: Isolate backtest audit summary output and rerun USDJPY calibration
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0190]
- Created At: 2026-03-21 18:03:06
- Updated At: 2026-03-21 18:09:08

## Summary
- Move the trade-execution audit summary to each backtest run directory, then rerun the isolated USDJPY calibration month to measure the effect of `signal_bar_close`.

## Context
- `TASK-0190` codified the entry-anchor contract but could not rerun the month because `docs/trade_execution_audit_summary.md` was already dirty.
- The open blocker in `TASK-0165` is now execution-contract validation, not another threshold guess.
- This slice must stay narrow: isolate the shared audit-summary artifact, preserve backtest behavior, and then collect the missing before/after evidence.

## Scope
- In scope:
- redirect trade-execution audit summary output from the shared docs path to the active run directory
- add a targeted regression check for the new output-path contract
- rerun the isolated USDJPY one-month calibration profile and generate a fresh signal-fill contract summary
- compare mismatch counts and core backtest metrics against `TASK-0183`
- Out of scope:
- changing trade-generation thresholds
- changing fill or management logic beyond the already-enabled `signal_bar_close` contract
- broad multi-symbol backtests

## Constraints
- Do not overwrite unrelated dirty files in the worktree.
- Keep legacy runtime and live behavior unchanged.
- Limit code changes to backtest output plumbing and tests unless validation proves a different blocker.

## Assumptions
- `config/profiles/usdjpy_single_symbol_calibration.yaml` remains the correct isolated profile for this measurement.
- The one-month pre-war window from `TASK-0183` remains the comparison baseline.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted pytest for the backtest audit-summary path contract
- syntax check for touched Python files
- one-month USDJPY rerun with `signal_bar_close`
- signal-fill summary generation on the new run
- Before/after comparison required: yes
- If yes, compare:
- `TASK-0183` isolated run versus the rerun with `signal_bar_close` on mismatch counts, trade count, profit factor, and drawdown
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider -q tests/test_backtest_trade_execution_summary.py`
- `python -m py_compile backtest/run_backtest.py tests/test_backtest_trade_execution_summary.py`
- `python backtest/run_backtest.py --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label task0191_signal_bar_close_validation --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --output-dir backtest/output --run-id <new-run-id> --log-level WARNING --skip-post-backtest`
- `python tools/signal_fill_bridge_audit.py --run-dir backtest/output/<new-run-id> --symbol USDJPY --timeframe M15 --summary --output backtest/output/<new-run-id>/signal_fill_contract_summary.md`
- Behavior that must remain unchanged:
- backtest trade execution logic apart from the already opt-in entry anchor change

## Expected Output / Changed Files
- Files expected to change:
- `backtest/run_backtest.py`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- `task_manager/index.md`
- Files expected to be created:
- `tests/test_backtest_trade_execution_summary.py`
- `backtest/output/<new-run-id>/trade_execution_audit_summary.md`
- `backtest/output/<new-run-id>/signal_fill_contract_summary.md`
- this task file
- Files that must remain unchanged:
- `docs/trade_execution_audit_summary.md`
- live runtime modules

## Risks / Regression Watch
- Possible failure modes:
- downstream tooling may implicitly expect the old shared summary path
- the rerun may surface worse quality even if mismatch frequency improves
- Sensitive logic that needs extra review:
- backtest result payload field `trade_execution_audit_summary_path`
- Rollback or containment note:
- if any consumer truly requires the shared docs path, keep the run-local path and add an explicit compatibility copy later instead of restoring destructive writes

## Execution Notes
- Suggested implementation path:
- factor the summary output path into a small helper tied to `run_dir`
- validate the helper directly
- rerun the isolated month and compare against `task0183_prewar_1m_20260321_102941`
- Code areas to inspect first:
- `backtest/run_backtest.py`
- `tests/`
- Important references:
- `task_manager/done/TASK-0183-audit-symbol-risk-cap-and-isolate-calibration-profile-2026-03-21_10-29-41.md`
- `task_manager/done/TASK-0190-blueprint-entry-anchor-mode-2026-03-21_17-05-50.md`

## Handoff Notes
- This task continues `TASK-0165` with one safe measurement slice.
- If the rerun cannot complete, record the exact blocker and leave the task in `todo` with the partial validation state.

## Result
- Backtest output now writes `trade_execution_audit_summary.md` inside each run directory instead of the shared `docs/` path.
- Added a direct regression test for that output-path contract.
- The rerun exposed one real bug in the new `signal_bar_close` path:
- `core/strategy_blueprint/runtime_bridge.py` used `math.isfinite` without importing `math`
- Fixed that runtime bug and revalidated the anchor path before rerunning the month.
- New isolated rerun:
- `backtest/output/task0191_prewar_1m_20260321_181114`
- Fresh mismatch report:
- `backtest/output/task0191_prewar_1m_20260321_181114/signal_fill_contract_summary.md`
- Comparison versus `TASK-0183` baseline:
- trades: `62 -> 69`
- profit factor: `0.002046075704803714 -> 0.011634349030477805`
- net profit: `-1044.49 -> -1064.34`
- max drawdown: `31.27% -> 32.02%`
- win rate: `8.06% -> 13.04%`
- RR quality blocks: `11 -> 0`
- fill differed from emitted entry: `62 / 62 -> 61 / 69`
- emitted entry outside signal bar: `48 / 62 -> 0 / 69`
- emitted entry outside execution bar: `47 / 62 -> 6 / 69`
- emitted entry outside both bars: `39 / 62 -> 0 / 69`
- reward distance preserved after fill: `20 / 62 -> 69 / 69`
- This confirms the explicit market-ready anchor contract materially fixed the geometry mismatch, but did not recover strategy quality.

## Validation Result
- `python -m pytest -p no:cacheprovider -q tests/test_backtest_trade_execution_summary.py`
- Result: `1 passed`
- `python -m pytest -p no:cacheprovider -q tests/test_strategy_blueprint_runtime_bridge.py -k "entry_anchor or executable_signal or candle_audit"`
- Result: `3 passed`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py backtest/run_backtest.py tests/test_backtest_trade_execution_summary.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: passed
- `python backtest/run_backtest.py --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label task0191_signal_bar_close_validation --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --output-dir backtest/output --run-id task0191_prewar_1m_20260321_181114 --log-level WARNING --skip-post-backtest`
- Result: completed successfully, `69` trades
- `python tools/signal_fill_bridge_audit.py --run-dir backtest/output/task0191_prewar_1m_20260321_181114 --symbol USDJPY --timeframe M15 --summary --output backtest/output/task0191_prewar_1m_20260321_181114/signal_fill_contract_summary.md`
- Result: summary generated successfully

## Risks / Limitations
- Execution geometry is much cleaner, but the isolated profile still loses heavily and drawdown is slightly worse than `TASK-0183`.
- Some fills still differ from emitted entry (`61 / 69`) because next-bar market execution remains active; the difference is now small instead of zone-scale.
- The shared dirty file `docs/trade_execution_audit_summary.md` was intentionally left untouched.

## Follow-up
- Next safe slice: rerun the loss-cluster and time-management audits on `task0191_prewar_1m_20260321_181114` to identify why the corrected market-ready contract still produces unacceptable profitability and drawdown.
