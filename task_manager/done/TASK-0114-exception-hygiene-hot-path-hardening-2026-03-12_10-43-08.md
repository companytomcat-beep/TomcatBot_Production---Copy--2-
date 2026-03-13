# TASK-0114

- ID: TASK-0114
- Title: Exception hygiene hardening on hot paths
- Status: done
- Priority: high
- Dependencies: []
- Created At: 2026-03-12 10:44:29
- Updated At: 2026-03-12 11:14:31

## Summary
- Critical paths still contain many broad except Exception blocks and silent pass statements.
- This weakens observability and can hide root causes in production incidents.
- Goal: narrow catches where possible, and make unavoidable catches fully observable.

## Done Criteria
- [x] Reduce broad catches in main.py and runtime_bridge hot path with specific exceptions.
- [x] For unavoidable broad catches: log traceback + context (symbol/timeframe/operation).
- [x] Ensure exceptions_caught_count and exceptions_by_location remain accurate.
- [x] Add lightweight test proving no silent swallow in monitored paths.

## Output / Changed Files
- main.py
- core/strategy_blueprint/runtime_bridge.py
- core/startup_manager.py
- tests/test_exception_hygiene_runtime.py
- docs/exception_hygiene_hot_paths.md

## Execution Notes
- Do not alter strategy decisions; reliability hardening only.

