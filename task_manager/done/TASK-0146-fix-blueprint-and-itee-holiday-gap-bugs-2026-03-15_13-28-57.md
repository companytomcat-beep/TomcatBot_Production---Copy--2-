# TASK-0146

- ID: TASK-0146
- Title: Fix blueprint and ITEE holiday-gap bugs
- Status: done
- Priority: critical
- Dependencies: [TASK-0144, TASK-0145]
- Created At: 2026-03-15 13:28:57
- Updated At: 2026-03-15 13:47:59

## Summary
- Fix the year-end calendar-gap bugs that were poisoning pre-war backtests with blueprint exceptions and ITEE data errors.

## Context
- The pre-war 20-day audit found two concrete bugs:
- Strategy Blueprint validation was throwing repeated `H4` gap exceptions on normal year-end market closures.
- ITEE alignment still treated the same year-end closures as hard data errors even after blueprint validation was fixed.

## Scope
- In scope:
- Patch the calendar-gap tolerance logic in both blueprint validation and ITEE alignment.
- Add regression tests for Christmas and New Year closures.
- Rerun the USDJPY pre-war 20-day window and compare before/after behavior.
- Out of scope:
- Any intentional loosening of trade filters unrelated to these bugs.

## Done Criteria
- [x] Root-cause bugs fixed in code.
- [x] Regression tests added and passing.
- [x] Pre-war 20-day backtest rerun completed.
- [x] Task manager updated.

## Expected Output / Changed Files
- Files expected to change:
- core/strategy_blueprint/validation.py
- core/itee/alignment.py
- tests/test_blueprint_validation.py
- tests/test_itee_alignment.py
- task_manager/index.md

## Result
- Fixed bug 1 in `core/strategy_blueprint/validation.py`:
- Year-end closures around `Dec 24/25` and `Dec 31/Jan 1` are now treated as market-closed calendar gaps instead of hard failures.
- Fixed bug 2 in `core/itee/alignment.py`:
- The same year-end closures are now tolerated inside both gap normalization and top-down bucket validation.
- Added regression coverage:
- `tests/test_blueprint_validation.py`
- `tests/test_itee_alignment.py`
- Validation:
- `python -m pytest tests/test_itee_alignment.py tests/test_blueprint_validation.py`
- Result: `20 passed`
- Backtest comparison on the same window:
- Before fix run: `usdjpy_prewar_20d_20260315_1241_rerun`
- After fix run: `usdjpy_prewar_20d_gapfix2_20260315_1340`
- Before -> after:
- Exceptions: `688 -> 0`
- Signals generated: `64 -> 78`
- Trades: `13 -> 17`
- Profit factor: `1.2372660601930834 -> 0.6436300319223955`
- Net profit: `74.11649829119318 -> -215.22013995819785`
- Interpretation:
- The bugs were real and are fixed.
- The cleaner run exposes additional valid opportunities that were previously hidden by broken calendar-gap handling.
- Strategy quality in this window is actually weaker than the bugged run suggested.
