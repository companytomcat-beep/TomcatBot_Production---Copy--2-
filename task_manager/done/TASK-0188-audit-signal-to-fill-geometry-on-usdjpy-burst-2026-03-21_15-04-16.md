# TASK-0188

- ID: TASK-0188
- Title: Audit signal-to-fill geometry on USDJPY burst lead buy
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0187]
- Created At: 2026-03-21 15:04:16
- Updated At: 2026-03-21 15:09:04

## Summary
- Build a focused diagnostic that traces the `2026-02-09 12:00 UTC` USDJPY lead buy from emitted blueprint levels to executed backtest fill geometry.

## Context
- `TASK-0186` proved the dominant burst loss did not come from hidden time-management failure.
- `TASK-0187` added emitted-signal fields to candle-audit rows so the source geometry can now be audited directly.
- The current blocker is to prove whether the wide initial risk on ticket `15` originates inside the emitted setup itself or only after post-fill re-anchoring.

## Scope
- In scope:
- add a small audit tool that joins blueprint signal diagnostics with executed fill geometry
- run a short USDJPY-focused backtest window with the new emitted-signal telemetry
- record the lead-buy findings back into task tracking
- Out of scope:
- changing strategy thresholds or entry logic
- broad backtest reruns outside the focused burst window

## Constraints
- Keep the slice diagnostic-only unless a very small, low-risk contract fix becomes obvious.
- Do not modify live profiles or global runtime behavior.
- Preserve existing audit outputs and avoid large refactors.

## Assumptions
- A short focused backtest window is enough to reproduce the `2026-02-09` lead-buy geometry.
- Existing audit CSV files provide enough fields to map `signal_time -> entry_time -> post-fill levels`.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted pytest for the new audit tool
- one focused USDJPY backtest run that emits the new audit fields
- Before/after comparison required: yes
- If yes, compare:
- emitted signal entry/sl/tp versus executed fill/sl/tp for the lead buy
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider -q tests/test_signal_fill_bridge_audit_tool.py`
- focused `python backtest/run_backtest.py ...`
- Behavior that must remain unchanged:
- signal generation and execution behavior outside telemetry/diagnostic artifacts

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- Files expected to be created:
- `tools/signal_fill_bridge_audit.py`
- `tests/test_signal_fill_bridge_audit_tool.py`
- `backtest/output/<run_id>/signal_fill_bridge_audit.md`
- this task file
- Files that must remain unchanged:
- live strategy logic and symbol profiles

## Risks / Regression Watch
- Possible failure modes:
- focused backtest window may not reproduce the same ticket geometry if warmup is insufficient
- audit joins may mis-map rows when multiple signals share the same hour
- Sensitive logic that needs extra review:
- `signal_time` versus `entry_time` joining rules
- Rollback or containment note:
- keep the change limited to tooling, tests, and task tracking

## Execution Notes
- Suggested implementation path:
- inspect `blueprint_candle_audit.csv`, `trade_execution_audit.csv`, and `backtest_trades.csv`
- add a markdown audit that explains signal-entry drift, post-fill re-anchor, and source-module context
- run a short reproduction window and store the markdown beside the run output
- Code areas to inspect first:
- `tools/time_mgmt_burst_audit.py`
- `core/strategy_blueprint/telemetry.py`
- `backtest/run_backtest.py`
- Important references:
- `backtest/output/task0183_prewar_1m_20260321_102941`
- `task_manager/done/TASK-0187-capture-emitted-blueprint-signal-levels-in-candle-audit-2026-03-21_14-05-25.md`

## Handoff Notes
- This task continues the open `TASK-0165` audit with a smaller diagnostic slice.
- If the focused run cannot reproduce the burst, record the exact missing context and stop without changing strategy logic.

## Result
- Added `tools/signal_fill_bridge_audit.py` to bridge emitted blueprint levels, executed fill geometry, and raw M15 candle ranges.
- Added `tests/test_signal_fill_bridge_audit_tool.py` so the bridge logic stays repeatable.
- Ran the focused reproduction window:
- `backtest/output/task0188_usdjpy_signal_fill_20260321_150416`
- Generated report:
- `backtest/output/task0188_usdjpy_signal_fill_20260321_150416/signal_fill_bridge_audit.md`
- Core finding for ticket `15`:
- signal time `2026-02-09 12:00 UTC`
- emitted BUY entry `156.8885`, SL `156.174545`, TP1 `157.652`
- signal bar range `156.567 .. 156.663`
- next execution bar range `156.565 .. 156.643`
- the emitted entry sat outside both bars and was never traded inside either bar range
- backtest still executed at next-bar open `156.618`
- post-fill re-anchor moved levels to `155.904 / 157.381`
- risk and reward distances were preserved, so the wide initial risk came from the emitted setup geometry plus the scheduled market-fill contract, not from later time-management logic

## Validation Result
- `python -m pytest -p no:cacheprovider -q tests/test_signal_fill_bridge_audit_tool.py`
- Result: `1 passed`
- `python -m py_compile tools/signal_fill_bridge_audit.py tests/test_signal_fill_bridge_audit_tool.py`
- Result: passed
- `python backtest/run_backtest.py --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --symbols USDJPY --start 2026-02-06 --end 2026-02-09T16:15:00Z --window-id TASK0188_BURST --label TASK0188_BURST --run-id task0188_usdjpy_signal_fill_20260321_150416 --stage-trace --runtime-profile --skip-post-backtest --log-level INFO`
- Result:
- run completed in the focused window
- `29` trades
- `6` RR-quality blocks
- `29` post-fill re-anchors
- `python tools/signal_fill_bridge_audit.py --run-dir backtest/output/task0188_usdjpy_signal_fill_20260321_150416 --symbol USDJPY --timeframe M15 --signal-time 2026-02-09T12:00:00+00:00 --output backtest/output/task0188_usdjpy_signal_fill_20260321_150416/signal_fill_bridge_audit.md`
- Result: report generated successfully

## Follow-up
- The next safe slice should audit the contract mismatch between:
- blueprint-emitted zone-style entry prices
- backtest scheduled market execution at next-bar open
- Do not tune thresholds yet.
- First decide, from code and strategy intent, whether accepted blueprint entries are supposed to be:
- immediate market orders
- or zone-touch orders that must wait for price interaction before execution
