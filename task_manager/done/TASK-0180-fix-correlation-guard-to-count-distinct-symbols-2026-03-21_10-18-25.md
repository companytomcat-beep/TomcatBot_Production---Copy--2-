- ID: TASK-0180
- Title: Fix correlation guard to count distinct symbols
- Status: done
- Priority: critical
- Dependencies: [TASK-0165, TASK-0179]
- Created At: 2026-03-21 10:18:25
- Updated At: 2026-03-21 10:24:41

## Summary
- Correct the portfolio correlation guard so it limits correlated symbols, not repeated positions on the same symbol.

## Context
- After `TASK-0179`, same-side family blocking dropped to zero, but the one-month `USDJPY` window still showed `58` portfolio-risk blocks.
- The dominant reasons are:
- `PORTFOLIO_CORRELATION_GROUP_LIMIT = 31`
- `PORTFOLIO_SYMBOL_RISK_LIMIT = 27`
- The current correlation guard counts every open or pending position in the correlation group, including repeated positions on the same symbol.
- For a single-symbol calibration flow, that makes the correlation guard act like a duplicate symbol lock, which is redundant with symbol-risk and same-family controls.

## Scope
- In scope:
- change correlation-group counting to distinct symbols
- keep symbol-risk enforcement unchanged
- add regression coverage
- rerun the one-month `USDJPY` pre-war backtest
- Out of scope:
- raising risk caps
- disabling portfolio-risk controls
- changing four-module strategy logic

## Constraints
- No blind softening of risk controls.
- Correlation guard must still block a second correlated symbol when group capacity is full.

## Assumptions
- Correlation groups are meant to limit concurrent exposure across related symbols, not repeated entries on the same symbol.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted correlation-guard tests
- one-month `USDJPY` rerun
- Before/after comparison required: yes
- If yes, compare:
- `PORTFOLIO_CORRELATION_GROUP_LIMIT`
- `PORTFOLIO_SYMBOL_RISK_LIMIT`
- trade count
- profit factor
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider tests/test_portfolio_risk.py tests/test_backtest_same_side_family_gate.py tests/test_strategy_blueprint_runtime_bridge.py -q`
- `python -m py_compile core/portfolio_risk.py tests/test_portfolio_risk.py`
- `python backtest/run_backtest.py --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label task0180_correlation_guard_fix --symbols USDJPY --output-dir backtest/output --run-id task0180_prewar_1m_20260321_101825 --log-level WARNING --skip-post-backtest`
- Behavior that must remain unchanged:
- a different correlated symbol must still be blocked when group capacity is exceeded

## Expected Output / Changed Files
- Files expected to change:
- `core/portfolio_risk.py`
- `tests/test_portfolio_risk.py`
- `task_manager/index.md`
- this task file
- Files expected to be created:
- none
- Files that must remain unchanged:
- `core/itee/*`
- `core/avandra_v9/*`
- `core/sl_finder_ghost/*`
- `config/config.yaml`

## Risks / Regression Watch
- Possible failure modes:
- letting correlated symbols slip through when the group is already occupied
- shifting all blocks to symbol-risk without real throughput gain
- Sensitive logic that needs extra review:
- correlation-group normalization
- pending-order inclusion in projected exposure
- Rollback or containment note:
- keep symbol-risk and total-risk guards untouched

## Execution Notes
- Suggested implementation path:
- change group occupancy to distinct symbol count
- add a test for same-symbol repeated entries and a test for cross-symbol blocking
- rerun the one-month baseline window
- Code areas to inspect first:
- `core/portfolio_risk.py`
- `tests/test_portfolio_risk.py`
- Important references:
- `TASK-0179`
- `TASK-0165`

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Result
- The correlation guard now counts distinct symbols inside each correlation group instead of counting every repeated position on the same symbol.
- This preserves cross-symbol correlation protection while removing a redundant lock on repeated `USDJPY` entries.
- Symbol-risk and total-risk guards were deliberately left unchanged.

## Validation Result
- Targeted tests:
- `python -m pytest -p no:cacheprovider tests/test_portfolio_risk.py tests/test_backtest_same_side_family_gate.py tests/test_strategy_blueprint_runtime_bridge.py -q`
- Result: `33 passed`
- Syntax check:
- `python -m py_compile core/portfolio_risk.py tests/test_portfolio_risk.py`
- Result: passed
- One-month USDJPY pre-war rerun:
- `python backtest/run_backtest.py --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label task0180_correlation_guard_fix --symbols USDJPY --output-dir backtest/output --run-id task0180_prewar_1m_20260321_101825 --log-level WARNING --skip-post-backtest`
- Output:
- `backtest/output/task0180_prewar_1m_20260321_101825/backtest_report.json`
- Before/after versus `task0179_prewar_1m_20260321_100043`:
- trades: `15 -> 20`
- `PORTFOLIO_CORRELATION_GROUP_LIMIT`: `31 -> 0`
- `portfolio_risk_blocks`: `58 -> 49`
- remaining portfolio-risk reason: `PORTFOLIO_SYMBOL_RISK_LIMIT = 49`
- scheduled signals: `15 -> 20`
- profit factor: `0.004107153803734467 -> 0.0029668172897124993`

## Risks / Follow-up
- The duplicated correlation lock is fixed, but throughput is now capped only by `max_symbol_open_risk_pct: 1.0`.
- The next safe slice should audit whether that symbol-risk cap is still an intentional active contract or legacy contamination for the current single-symbol calibration flow.

## Changed Files
- `core/portfolio_risk.py`
- `tests/test_portfolio_risk.py`
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- this task file
