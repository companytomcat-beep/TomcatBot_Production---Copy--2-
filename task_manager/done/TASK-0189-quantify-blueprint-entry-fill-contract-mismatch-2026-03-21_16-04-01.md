# TASK-0189

- ID: TASK-0189
- Title: Quantify blueprint entry-fill contract mismatch
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0188]
- Created At: 2026-03-21 16:04:01
- Updated At: 2026-03-21 16:09:37

## Summary
- Extend the signal-fill audit tooling so the mismatch between blueprint-emitted entry geometry and next-bar market execution can be measured across a full run, not only on one ticket.

## Context
- `TASK-0188` proved the lead USDJPY burst buy used a zone-style emitted entry that sat outside both the signal bar and the next execution bar.
- The open blocker is now to determine whether that mismatch is isolated or systemic before changing execution semantics.
- This slice must stay diagnostic-only because the intended execution contract is still ambiguous.

## Scope
- In scope:
- add a multi-trade summary mode to the existing signal-fill bridge audit tool
- add regression coverage for the summary counts
- run the summary on the isolated USDJPY one-month calibration output and record the findings
- Out of scope:
- changing blueprint entry construction
- changing backtest fill semantics
- rerunning broad backtests

## Constraints
- Keep live and backtest execution logic unchanged.
- Reuse existing audit artifacts where possible.
- Limit changes to tooling, tests, and task tracking.

## Assumptions
- The isolated run at `backtest/output/task0183_prewar_1m_20260321_102941` is still the right reference for measuring the active mismatch.
- `blueprint_candle_audit.csv`, `trade_execution_audit.csv`, `backtest_trades.csv`, and `raw_data/*` provide enough context to classify mismatch frequency.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted pytest for summary-mode tooling
- summary run on the isolated USDJPY one-month output
- Before/after comparison required: yes
- If yes, compare:
- single-ticket insight from `TASK-0188` versus run-level frequency in the isolated month
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider -q tests/test_signal_fill_bridge_audit_tool.py`
- `python tools/signal_fill_bridge_audit.py --run-dir backtest/output/task0183_prewar_1m_20260321_102941 --symbol USDJPY --timeframe M15 --summary --output backtest/output/task0183_prewar_1m_20260321_102941/signal_fill_contract_summary.md`
- Behavior that must remain unchanged:
- signal generation, scheduling, and execution paths

## Expected Output / Changed Files
- Files expected to change:
- `tools/signal_fill_bridge_audit.py`
- `tests/test_signal_fill_bridge_audit_tool.py`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- `task_manager/index.md`
- Files expected to be created:
- `backtest/output/task0183_prewar_1m_20260321_102941/signal_fill_contract_summary.md`
- this task file
- Files that must remain unchanged:
- strategy logic, profiles, and live execution code

## Risks / Regression Watch
- Possible failure modes:
- some executed trades may not map back to a unique audit row
- raw bar files may be incomplete for certain timestamps
- Sensitive logic that needs extra review:
- `signal_time` and `entry_time` joins
- Rollback or containment note:
- because this slice is tooling-only, rollback means removing the summary mode and generated markdown

## Execution Notes
- Suggested implementation path:
- refactor the single-ticket tool just enough to share trade-case analysis with a summary mode
- compute mismatch counts, concentration dates, and largest drift cases
- Code areas to inspect first:
- `tools/signal_fill_bridge_audit.py`
- `tests/test_signal_fill_bridge_audit_tool.py`
- Important references:
- `task_manager/done/TASK-0188-audit-signal-to-fill-geometry-on-usdjpy-burst-2026-03-21_15-04-16.md`
- `backtest/output/task0183_prewar_1m_20260321_102941`

## Handoff Notes
- This task continues the open `TASK-0165` audit with a broader but still safe diagnostic slice.
- If the summary cannot map the majority of trades, record the exact join failure pattern and stop without touching execution logic.

## Result
- Added summary mode to `tools/signal_fill_bridge_audit.py` so the same signal-fill bridge logic now works for one ticket and for a whole run.
- Added regression coverage in `tests/test_signal_fill_bridge_audit_tool.py` for run-level mismatch counts.
- Generated:
- `backtest/output/task0183_prewar_1m_20260321_102941/signal_fill_contract_summary.md`
- The isolated one-month USDJPY run shows the mismatch is systemic, not isolated:
- fill differed from emitted entry: `62 / 62`
- post-fill re-anchor applied: `62 / 62`
- emitted entry outside signal bar: `48 / 62`
- emitted entry outside execution bar: `47 / 62`
- emitted entry outside both bars: `39 / 62`
- reward distance preserved after fill: only `20 / 62`
- Highest concentration dates:
- `2026-02-09`: `11` outside-both cases
- `2026-02-18`: `11` outside-both cases
- This materially strengthens the open blocker:
- blueprint entries are currently behaving like zone-level coordinates
- backtest execution is currently behaving like scheduled market execution

## Validation Result
- `python -m pytest -p no:cacheprovider -q tests/test_signal_fill_bridge_audit_tool.py`
- Result: `2 passed`
- `python -m py_compile tools/signal_fill_bridge_audit.py tests/test_signal_fill_bridge_audit_tool.py`
- Result: passed
- `python tools/signal_fill_bridge_audit.py --run-dir backtest/output/task0183_prewar_1m_20260321_102941 --symbol USDJPY --timeframe M15 --summary --output backtest/output/task0183_prewar_1m_20260321_102941/signal_fill_contract_summary.md`
- Result: summary generated successfully

## Follow-up
- Do not tune thresholds yet.
- The next safe slice is to decide and codify one explicit execution contract:
- blueprint emits market-ready entry levels compatible with next-bar market fills
- or blueprint emits zone-touch levels and scheduling must wait for price interaction
