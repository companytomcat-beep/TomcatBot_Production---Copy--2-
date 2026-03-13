# TASK-0111

- ID: TASK-0111
- Title: Fix time-management age calculation and false hard-limit closes
- Status: done
- Priority: critical
- Dependencies: []
- Created At: 2026-03-12 10:44:29
- Updated At: 2026-03-12 10:48:26

## Summary
- Backtest management currently assigns unrealistically high age_bars to newly opened trades.
- This causes premature closures with EDGE_INVALID_HARD_LIMIT and corrupts execution quality metrics.
- Goal: fix metadata propagation and age resolution logic so time management behaves causally.

## Done Criteria
- [x] Propagate entry_bar_index and entry_time into guardian_positions in backtest flow.
- [x] Add unit test proving age_bars is near zero immediately after open and increments per bar.
- [x] Smoke backtest shows no immediate hard-limit closures for fresh positions.
- [x] management_events.csv age_bars values are consistent with trade lifetime.

## Output / Changed Files
- backtest/run_backtest.py
- execution_layer/time_management.py
- tests/test_time_management.py
- tests/test_backtest_guardian_metadata.py
- docs/phase_time_mgmt_age_fix.md

## Execution Notes
- No strategy criteria change; fix only trade management correctness.
