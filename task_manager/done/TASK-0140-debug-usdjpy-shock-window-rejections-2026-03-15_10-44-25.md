# TASK-0140

- ID: TASK-0140
- Title: Debug USDJPY shock-window signal rejections and hidden bugs
- Status: done
- Priority: critical
- Dependencies: [TASK-0135, TASK-0138, TASK-0139]
- Created At: 2026-03-15 10:44:28
- Updated At: 2026-03-15 10:58:27

## Summary
- Compare the two USDJPY reports, identify why signals are being rejected, and search for bugs using the shock window as the default debug window.

## Context
- The user explicitly asked to focus on bug hunting rather than relaxing filters.
- The first pair of USDJPY fixed-window backtests finished with zero trades in both windows.
- The shock window is now the preferred debug window because it exposes more candidate activity.

## Scope
- In scope:
- Compare pre-war and shock reports and rejection paths.
- Inspect runtime events, report counters, and code paths for likely bugs.
- Fix bug(s) if a concrete defect is found.
- Validate on the shock window after the fix.
- Out of scope:
- Manual softening of gates just to increase trade count.

## Constraints
- Keep the effective timeframe contract unchanged.
- Do not lower filters unless a true defect proves they are being applied incorrectly.
- Prefer the shock window for reruns and validation.

## Assumptions
- `backtest/output/usdjpy_shock_16d_20260315_1026` is the current reference shock run.
- A high count of spread and invalid-level rejections may indicate either a real market condition or a unit/side bug.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Confirm the main rejection path and whether it is a bug or intended behavior.
- Before/after comparison required: yes
- If yes, compare:
- Shock-window rejection counters and resulting trade flow before and after the fix.
- Tests or commands to run:
- Shock-window backtest command for USDJPY.
- Targeted tests around the affected rejection logic.
- Behavior that must remain unchanged:
- No arbitrary threshold loosening without a bug-based reason.

## Expected Output / Changed Files
- Files expected to change:
- task_manager/index.md
- Files expected to be created:
- task_manager/done/TASK-0140-debug-usdjpy-shock-window-rejections-2026-03-15_10-44-25.md
- Files that must remain unchanged:
- Unrelated profiles and strategy thresholds.

## Risks / Regression Watch
- Possible failure modes:
- Misdiagnosing a strict but correct gate as a bug.
- Sensitive logic that needs extra review:
- Spread normalization, order-level validation, and blueprint runtime exception handling.
- Rollback or containment note:
- If no bug is proven, document that clearly and stop short of weakening filters.

## Execution Notes
- Suggested implementation path:
- Compare artifacts, trace rejection sources, inspect code, fix any concrete defect, rerun shock window.
- Code areas to inspect first:
- backtest/run_backtest.py
- core/order_validation.py
- core/strategy_blueprint/runtime_bridge.py
- Important references:
- backtest/output/usdjpy_pre_war_2m_20260315_1011/backtest_report.json
- backtest/output/usdjpy_shock_16d_20260315_1026/backtest_report.json

## Handoff Notes
- This task exists because the user wants bug hunting under shock conditions, not simple filter relaxation.

## Result
- Confirmed bug: historical backtest validation and fill modeling were reading live `mt5.symbol_info(...).spread` when no historical spread model was configured.
- Root symptom: original shock run had `14` invalid-level rejects, all `SPREAD_TOO_HIGH`, with `0` executed orders.
- Fix applied in `backtest/run_backtest.py`: live snapshot spread is now tagged as `live_snapshot` and ignored for historical validation and fills unless a backtest spread override is explicitly configured.
- Added focused regression tests in `tests/test_backtest_execution_realism.py`.

## Validation Results
- Targeted tests passed:
  - `python -m pytest tests/test_backtest_execution_realism.py tests/test_spread_gate.py tests/test_spread_normalization.py`
- Shock-window rerun passed:
  - `python backtest/run_backtest.py --symbols USDJPY --start 2026-02-28 --end 2026-03-15 --window-id SHOCK_16D --label war_shock_16d --initial-balance 10000 --config-path config/config.yaml --run-id usdjpy_shock_16d_20260315_1108 --output-dir backtest/output`
- Before/after on shock window:
  - Before: `0` trades, `14` invalid-level rejects, `14`x `SPREAD_TOO_HIGH`
  - After: `11` trades, `0` invalid-level rejects, `5` RR-floor rejects

## Output / Changed Files
- `backtest/run_backtest.py`
- `tests/test_backtest_execution_realism.py`
- `backtest/output/usdjpy_shock_16d_20260315_1108/backtest_report.json`
- `backtest/output/usdjpy_shock_16d_20260315_1108/backtest_trades.csv`
- `task_manager/index.md`
