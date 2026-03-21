- ID: TASK-0187
- Title: Capture emitted blueprint signal levels in candle audit
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0186]
- Created At: 2026-03-21 14:05:31
- Updated At: 2026-03-21 14:08:12

## Summary
- Record the final emitted signal levels in blueprint candle audit rows so burst forensics can distinguish raw orchestrator snapshots from the actual signal sent to backtest execution.

## Context
- `TASK-0186` narrowed the next root-cause slice to stop placement / initial-risk width on the `2026-02-09` USDJPY buy burst.
- Audit of `backtest/output/task0183_prewar_1m_20260321_102941` showed the current candle-audit columns expose orchestrator snapshots, but not the final emitted `entry/sl/tp`.
- This caused a misleading read of `orchestrator_tp1` during burst analysis and needs a small diagnostic contract fix before deeper upstream auditing.

## Scope
- In scope:
- add final emitted signal levels to blueprint diagnostics on accepted signals
- expose those levels in the candle-audit row without removing existing orchestrator fields
- add focused regression coverage for the accepted-signal audit contract
- Out of scope:
- changing strategy logic, stop placement rules, or risk thresholds
- re-running long backtests in this slice

## Constraints
- Keep runtime trading behavior unchanged.
- Do not modify live profiles or strategy thresholds.
- Preserve existing candle-audit fields so old reports remain readable.

## Assumptions
- The accepted-signal path already has access to the exact emitted `entry/sl/tp` and can expose them safely as diagnostics only.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- `python -m pytest -p no:cacheprovider -q tests/test_strategy_blueprint_runtime_bridge.py`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py core/strategy_blueprint/telemetry.py tests/test_strategy_blueprint_runtime_bridge.py`
- Before/after comparison required: no
- Tests or commands to run:
- see required checks
- Behavior that must remain unchanged:
- signal generation and backtest execution logic must remain unchanged

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint/telemetry.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `task_manager/index.md`
- Files expected to be created:
- this task file
- Files that must remain unchanged:
- strategy thresholds, profiles, and backtest outputs

## Risks / Regression Watch
- Possible failure modes:
- accepted-signal diagnostics may omit fields on non-accepted paths
- downstream readers may assume the new fields always exist
- Sensitive logic that needs extra review:
- accepted-signal diagnostic payload assembly
- Rollback or containment note:
- keep the change telemetry-only and avoid touching execution contracts

## Execution Notes
- Suggested implementation path:
- inspect accepted-signal `emit_diag` path
- attach final emitted `entry/sl/tp/tp_targets/rr` into the final decision snapshot
- expose new columns in `build_candle_audit_row`
- lock the contract with a regression test
- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint/telemetry.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- Important references:
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- `backtest/output/task0183_prewar_1m_20260321_102941/blueprint_candle_audit.csv`

## Handoff Notes
- If execution cannot finish, record the exact missing field or consumer compatibility blocker.

## Result
- Added `emitted_signal_snapshot` to blueprint diagnostics for accepted signals with final emitted `entry/sl/tp1`, computed emitted `rr`, `risk_scale_factor`, `signal_id`, and `tp_targets`.
- Exposed those fields in candle-audit rows and JSON so analysis can distinguish:
- raw orchestrator snapshot
- final emitted signal sent to backtest execution
- Locked the contract with a regression test that proves `orchestrator_tp1` can differ from `emitted_signal_tp1` when the runtime TP selector skips the first candidate due to the RR floor.
- This removes the ambiguity that slowed the `2026-02-09` burst audit and makes the next upstream stop-width slice safer.

## Validation Result
- `python -m pytest -p no:cacheprovider -q tests/test_strategy_blueprint_runtime_bridge.py`
- Result: `23 passed`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py core/strategy_blueprint/telemetry.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: passed

## Follow-up
- Next slice should use the new emitted-signal fields to audit why the `2026-02-09 12:00 UTC` lead buy emitted a wide initial risk from the source setup itself, before fill re-anchoring.
