# Phase Time-MGMT Age Fix

## Scope
- Fix false time-management hard-limit closures in backtest caused by missing trade entry metadata in guardian payload.
- Keep strategy criteria unchanged.

## Root Cause
- Backtest open positions had `entry_time` and `entry_bar_index`.
- When mapped to `manage_open_positions`, those fields were not forwarded.
- Time state fallback treated positions as very old (`age_bars ~ len(history)-1`) and could trigger `EDGE_INVALID_HARD_LIMIT` incorrectly.

## Changes
- Added helper mapper in backtest engine:
  - `backtest/run_backtest.py` `_build_guardian_position_from_open_position(...)`
- Guardian payload now includes:
  - `entry_time`
  - `signal_time`
  - `entry_bar_index`
- Replaced inline payload build with helper call in backtest management loop.

## Tests Added
- `tests/test_backtest_guardian_metadata.py`
  - verifies guardian payload keeps `entry_time` and `entry_bar_index`.
- `tests/test_time_management.py`
  - added age progression test to verify `age_bars` starts at 0 and increments by bar when `entry_bar_index` exists.

## Validation
- Unit tests:
  - `python -m pytest -q tests/test_backtest_guardian_metadata.py tests/test_time_management.py tests/test_backtest_execution_realism.py -q`
  - Result: pass
- Smoke backtest:
  - `python backtest/run_backtest.py --days 1 --symbols EURUSD,GBPUSD,USDJPY --run-id tm_age_fix_smoke_20260312 --log-level WARNING`
  - `management_events.csv` shows no `TIME_MGMT_CLOSE_*` false early closures for fresh trades.

