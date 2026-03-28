# TASK-0215

- ID: TASK-0215
- Title: Audit WAIT_H4_RANGE ASIA executed trade outcomes
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0214]
- Created At: 2026-03-22 18:05:20
- Updated At: 2026-03-22 18:13:55

## Summary
- Build a read-only audit that links accepted `WAIT_H4_RANGE + ASIA` rows to executed trades and time-management events so the dominant failure driver can be identified with evidence.

## Context
- `TASK-0214` proved the reopened `WAIT_H4_RANGE + ASIA` family is recurrent on real USDJPY data, but its executed outcomes are mixed.
- The next required slice is not a runtime change; it is a narrow audit of the accepted `2025-11-27` and `2025-11-28` ASIA clusters.
- The key question is whether the family mainly fails because of entry semantics or because downstream management mishandles otherwise valid entries.

## Scope
- In scope:
- create or extend a read-only audit tool under `tools/`
- connect accepted blueprint rows to executed trades through concrete run artifacts
- summarize management behavior for the executed family members
- produce one fresh report on `task0214_full_history_20260322_170300`
- Out of scope:
- changing runtime contracts
- tuning thresholds
- rerunning long backtests

## Constraints
- Keep the slice read-only with respect to strategy behavior.
- Do not touch unrelated dirty workspace files.
- Any conclusion must be derived from run artifacts and current management contracts, not from speculative tuning.

## Assumptions
- `backtest_trades.csv`, `management_events.csv`, `trade_execution_audit.csv`, and `blueprint_candle_audit.csv` contain enough linkage to explain the four executed `WAIT_H4_RANGE + ASIA` trades in `TASK-0214`.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- focused pytest coverage for the new or updated audit tool
- one real-data audit run against `backtest/output/task0214_full_history_20260322_170300`
- Before/after comparison required: no
- Tests or commands to run:
- `python -m py_compile tools/wait_h4_range_outcome_audit.py tests/test_wait_h4_range_outcome_audit_tool.py`
- `python -m pytest -q tests/test_wait_h4_range_outcome_audit_tool.py`
- `python tools/wait_h4_range_outcome_audit.py --run-dir backtest/output/task0214_full_history_20260322_170300 --symbol USDJPY --timeframe M15 --start 2025-11-27T00:00:00Z --end 2025-11-28T23:59:59Z`
- Behavior that must remain unchanged:
- strategy execution and backtest outputs must remain unchanged

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- this task file
- Files expected to be created:
- `tools/` read-only audit helper
- `tests/` focused audit-tool coverage
- a markdown report inside the target run directory
- Files that must remain unchanged:
- runtime strategy modules
- user-dirty docs and notes

## Risks / Regression Watch
- Possible failure modes:
- artifact linkage may be incomplete for some trades
- management events may omit direct ticket linkage on some rows
- Sensitive logic that needs extra review:
- time-management interpretation versus actual event emission contract
- Rollback or containment note:
- keep the change isolated to tooling and task records only

## Execution Notes
- Suggested implementation path:
- inspect accepted-row to trade linkage on `signal_time`
- reuse existing time-management interpretation helpers where possible
- emit a short conclusion that separates entry-quality evidence from management-behavior evidence
- Code areas to inspect first:
- `tools/wait_h4_range_candidate_audit.py`
- `tools/time_mgmt_burst_audit.py`
- `execution_layer/time_management.py`
- `execution_layer/trade_guardian.py`
- Important references:
- `backtest/output/task0214_full_history_20260322_170300/*`

## Result
- Added `tools/wait_h4_range_outcome_audit.py` to connect accepted blueprint rows to realized trades by exact `signal_time`, count post-acceptance dedup and same-bar blocks, and replay the raw-bar `SL/TP` touch order from actual recorded trade levels.
- Added focused coverage in `tests/test_wait_h4_range_outcome_audit_tool.py`, including the `REARM|...` dedup-key form used by real `management_events.csv`.
- Generated the real-data report:
- `backtest/output/task0214_full_history_20260322_170300/wait_h4_range_outcome_audit.md`
- Key result:
- `35` accepted rows collapse into `4` rearm clusters and `4` executed trades
- all `4` executed trades are `SL_BEFORE_TP` on the raw path
- the two small winners are time-management salvages after grace, not inherently clean entries
- the two losers stop out before protection begins

## Risks / Follow-up
- The conclusion is strong for the executed `2025-11-27..2025-11-28` sample, but it does not yet isolate the exact upstream semantic feature that separates these weak clusters from the clean `2026-01-21` take-profit cluster.
- The next safe slice should stay read-only and compare those clusters directly before any runtime widening.
