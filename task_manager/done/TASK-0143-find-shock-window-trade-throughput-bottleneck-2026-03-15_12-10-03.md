# TASK-0143

- ID: TASK-0143
- Title: Find shock-window trade throughput bottleneck
- Status: done
- Priority: critical
- Dependencies: [TASK-0140, TASK-0142]
- Created At: 2026-03-15 12:10:03
- Updated At: 2026-03-15 12:31:31

## Summary
- Identify why USDJPY shock-window throughput is still low and find the actual bottleneck that keeps trades far below the expected level.

## Context
- Latest shock-window run produced `11` trades over `16` days.
- User expects trade count closer to `80` and asked for the bottleneck.

## Scope
- In scope:
- Read runtime funnel stats and dedup/runtime gate code.
- Identify the strongest throughput bottleneck and determine whether it is intended behavior or a defect.
- Out of scope:
- Arbitrary threshold loosening without diagnosis.

## Done Criteria
- [x] Main bottleneck identified.
- [x] Supporting evidence collected from report and code.
- [x] Task manager updated.

## Expected Output / Changed Files
- Files expected to change:
- backtest/run_backtest.py
- task_manager/index.md

## Result
- Throughput bottleneck identified from the shock-window rerun `usdjpy_shock_16d_dedupfix_20260315_1213` and the audited rerun `usdjpy_shock_16d_blockaudit_20260315_1238`.
- Current runtime funnel is:
- `162` generated signals
- `97` signal blocks with reason `OPEN_POSITION_SAME_SIDE_LIMIT`
- `43` RR blocks with reason `SCHEDULE_RR_BELOW_MIN_FLOOR`
- `22` scheduled and executed trades
- Main bottleneck is no longer hidden dedup logic. It is the active runtime contract that allows only `1` open same-side position on the same symbol.
- Evidence from the audited management log confirms the dominant blocker:
- `SIGNAL_BLOCK, OPEN_POSITION_SAME_SIDE_LIMIT: 97`
- `RR_QUALITY_BLOCK, SCHEDULE_RR_BELOW_MIN_FLOOR: 43`
- The same-side cap is applied directly in `backtest/run_backtest.py` and the active config still leaves `strategy.max_same_symbol_side_positions` at its default `1`.
- This means the current execution model is structurally incompatible with an expectation of roughly `80` trades in `16` shock-window days unless same-side scaling rules are changed.
- A small observability fix was added without changing behavior:
- `backtest/run_backtest.py` now records `SIGNAL_BLOCK`, `ORDER_BLOCK`, and `RR_QUALITY_BLOCK` events into `management_events.csv`.
- Validation:
- `python -m pytest tests/test_signal_dedup.py tests/test_time_management.py`
- Result: `8 passed`
- Shock-window audited rerun completed successfully with unchanged trading outcome:
- `22` trades
- `profit_factor = 0.6671185262425131`
