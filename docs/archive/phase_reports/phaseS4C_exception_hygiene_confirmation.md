# Phase S4-C: Exception Hygiene Confirmation

## Scope Completed

Issue #11 is now closed:

- Broad exception handlers in requested modules were audited.
- Silent swallowing was removed from hot paths.
- Unavoidable broad catches now:
  - log full traceback + context
  - increment centralized counters
  - preserve safe behavior (skip recoverable path, graceful shutdown for critical paths)

## Core Implementation

Central exception helper added:

- `core/exception_hygiene.py:40` `record_exception(...)`
- `core/exception_hygiene.py:86` `merge_exception_counters_into(...)`
- `core/exception_hygiene.py:28` `snapshot_exception_counters(...)`

Updated modules (requested scope):

- `main.py:36` imports hygiene helpers
- `main.py:395` symbol-scan exceptions now recorded with symbol/timeframe context
- `main.py:993` trade-management outer exception recorded
- `main.py:358` cleanup logs aggregated exception counters

- `core/startup_manager.py:9` imports hygiene helper
- `core/startup_manager.py:23` setup logging failures recorded
- `core/startup_manager.py:212` persistence failures during shutdown recorded
- `core/startup_manager.py:322` signal-registration failures recorded

- `core/data_engine.py:12` imports hygiene helper
- `core/data_engine.py:255` fetch-symbol connect failures recorded with context
- `core/data_engine.py:733` check_open_position_side failures recorded
- `core/data_engine.py:1216` news-blocking failures recorded

- `core/orchestrator.py:6` imports hygiene helper
- `core/orchestrator.py:43` scan-loop run_cycle failures recorded
- `core/orchestrator.py:66` trim-log failures recorded
- `core/orchestrator.py:204` force-shutdown failures recorded

Backtest reporting integration:

- `backtest/run_backtest.py:54` imports exception counter helpers
- `backtest/run_backtest.py:1015` reset counters at run start
- `backtest/run_backtest.py:1690` merge counters into runtime stats
- `backtest/run_backtest.py:955` report includes:
  - `exceptions_caught_count`
  - `exceptions_by_location`

## Tests Added

- `tests/test_exception_hygiene.py:19` logging + counter increment verification
- `tests/test_exception_hygiene.py:41` runtime_stats merge verification
- `tests/test_exception_hygiene.py:57` backtest report fields verification

## Validation

### Test suite

```bash
python -m pytest -q
```

Result:

- `95 passed`

### Smoke backtest

```bash
python backtest/run_backtest.py --months 1 --symbols EURUSD,GBPUSD,XAUUSD --output-dir backtest/output/phaseS4C_smoke --log-level ERROR
```

Run:

- `backtest/output/phaseS4C_smoke/20260216_050229`

Exception counters present in report:

- `exceptions_caught_count = 0`
- `exceptions_by_location = {}`

This confirms exception counters are wired and emitted even when zero.

