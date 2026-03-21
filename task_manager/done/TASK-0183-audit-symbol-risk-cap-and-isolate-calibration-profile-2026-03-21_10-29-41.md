- ID: TASK-0183
- Title: Audit symbol-risk cap and isolate single-symbol calibration profile
- Status: done
- Priority: critical
- Dependencies: [TASK-0165, TASK-0180]
- Created At: 2026-03-21 10:29:41
- Updated At: 2026-03-21 10:34:23

## Summary
- Audit whether the active symbol-risk cap is an intentional live contract or calibration contamination, then isolate single-symbol backtests from that layer without changing live runtime behavior.

## Context
- After `TASK-0180`, the only remaining portfolio-risk blocker on the one-month `USDJPY` window is:
- `PORTFOLIO_SYMBOL_RISK_LIMIT = 49`
- The active config sets:
- `risk_percent: 1.0`
- `max_symbol_open_risk_pct: 1.0`
- This means the symbol-risk guard now acts as a hard one-risk-unit cap on the same symbol.
- Docs show the portfolio-risk layer came from the institutional upgrade pack and is separate from the four-module strategy logic.
- The current user workflow is single-symbol calibration, so this layer may be polluting strategy-quality measurement.

## Scope
- In scope:
- document whether the symbol-risk cap is active-contract behavior or calibration contamination
- create a dedicated calibration config that keeps strategy logic unchanged but disables portfolio-risk gating
- rerun the one-month `USDJPY` pre-war window with that calibration config
- Out of scope:
- changing live `config/config.yaml`
- changing four-module signal logic
- retuning risk percentages in the live profile

## Constraints
- No blind edits to the live config.
- Keep the change isolated to a dedicated calibration profile.

## Assumptions
- Single-symbol calibration should measure the strategy first, then portfolio-risk policy separately.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- confirm active source of the symbol-risk cap
- one-month `USDJPY` rerun with isolated calibration profile
- Before/after comparison required: yes
- If yes, compare:
- trades
- profit factor
- `orders_skipped_portfolio_risk`
- `orders_skipped_rr_quality`
- Tests or commands to run:
- `python backtest/run_backtest.py --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label task0183_single_symbol_calibration --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --output-dir backtest/output --run-id task0183_prewar_1m_20260321_102941 --log-level WARNING --skip-post-backtest`
- Behavior that must remain unchanged:
- the live active config file must remain untouched

## Expected Output / Changed Files
- Files expected to change:
- `config/profiles/usdjpy_single_symbol_calibration.yaml`
- `task_manager/index.md`
- this task file
- Files expected to be created:
- one dedicated calibration profile
- Files that must remain unchanged:
- `config/config.yaml`
- `core/itee/*`
- `core/avandra_v9/*`
- `core/sl_finder_ghost/*`

## Risks / Regression Watch
- Possible failure modes:
- the calibration profile may accidentally drift from the active strategy config
- throughput may rise while quality still remains poor
- Sensitive logic that needs extra review:
- config-path loading in backtest
- risk section isolation
- Rollback or containment note:
- keep the live config untouched and isolate changes in a new profile file

## Execution Notes
- Suggested implementation path:
- copy the active config into a dedicated calibration profile
- disable only the portfolio-risk layer there
- rerun the one-month baseline and compare
- Code areas to inspect first:
- `config/config.yaml`
- `backtest/run_backtest.py`
- `core/config_loader.py`
- Important references:
- `TASK-0180`
- `TASK-0165`

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Result
- The active symbol-risk cap was traced to the institutional portfolio-risk layer, not to the four-module signal engine.
- To audit it safely, a dedicated backtest-only calibration profile was created:
- `config/profiles/usdjpy_single_symbol_calibration.yaml`
- This profile keeps the active strategy config intact and changes only:
- `risk.portfolio_risk_enabled: false`
- The live active config file was not modified.

## Validation Result
- One-month USDJPY pre-war rerun with isolated calibration profile:
- `python backtest/run_backtest.py --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label task0183_single_symbol_calibration --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --output-dir backtest/output --run-id task0183_prewar_1m_20260321_102941 --log-level WARNING --skip-post-backtest`
- Output:
- `backtest/output/task0183_prewar_1m_20260321_102941/backtest_report.json`
- Before/after versus `task0180_prewar_1m_20260321_101825`:
- trades: `20 -> 62`
- portfolio-risk blocks: `49 -> 0`
- scheduled signals: `20 -> 62`
- profit factor: `0.0029668172897124993 -> 0.002046075704803714`
- max drawdown: `9.203909819510546 -> 31.268698049281895`
- max open positions observed: `4 -> 10`

## Risks / Follow-up
- The audit proves the remaining symbol-risk cap is not merely dead contamination.
- Disabling the portfolio-risk layer raises throughput, but quality and drawdown become materially worse.
- The next safe focus should move back upstream:
- setup quality
- concurrency-safe trade management
- clustered losing entries

## Changed Files
- `config/profiles/usdjpy_single_symbol_calibration.yaml`
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- this task file
