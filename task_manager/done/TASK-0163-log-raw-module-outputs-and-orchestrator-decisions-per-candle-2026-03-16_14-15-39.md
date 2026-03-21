- ID: TASK-0163
- Title: Log raw module outputs and orchestrator decisions per candle
- Status: done
- Priority: critical
- Dependencies: [TASK-0160, TASK-0161, TASK-0162]
- Created At: 2026-03-16 14:15:39
- Updated At: 2026-03-16 14:39:15

## Summary
- Implement the first quality-recovery phase by storing raw outputs of the four active modules and the final orchestrator decision on each analyzed candle.

## Context
- The quality-recovery plan starts with full observability on every candle.
- The active bot now runs only through the four-module blueprint path.
- Existing stage tracing shows timing, but not enough raw decision detail to explain why a setup was accepted, blocked, or silently lost.

## Scope
- In scope:
- inspect active blueprint/orchestrator telemetry path
- add per-candle raw module snapshots for ITEE / Avandra / Ghost SL / Wall Hunter
- add per-candle orchestrator decision snapshot
- surface the snapshots in backtest outputs with a stable file
- add targeted tests
- Out of scope:
- changing trading logic or relaxing filters
- broad strategy tuning

## Constraints
- Changes must stay on the active blueprint path only.
- Output must be deterministic enough for debugging and later comparison across runs.
- No unrelated cleanup or tuning in this task.

## Assumptions
- The most useful first delivery is backtest-visible logging on the active path.
- Live/runtime wiring can reuse the same payload later if needed.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted blueprint/runtime tests
- a smoke backtest that emits the new per-candle file
- Before/after comparison required: yes
- If yes, compare:
- presence of new per-candle raw-output file in backtest output
- Tests or commands to run:
- `python -m pytest` on targeted blueprint/runtime/backtest telemetry tests
- a short `USDJPY` smoke backtest with the new logging enabled
- Behavior that must remain unchanged:
- strategy behavior and trade logic

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint/orchestrator.py`
- `core/strategy_blueprint/telemetry.py`
- `backtest/run_backtest.py`
- targeted tests
- `task_manager/index.md`
- Files expected to be created:
- this task file

## Risks / Regression Watch
- Possible failure modes:
- too-heavy payload causing avoidable runtime slowdown
- brittle serialization of rich module result objects
- Sensitive logic that needs extra review:
- runtime tracing and backtest output writing
- Rollback or containment note:
- if payload is too large, keep a concise normalized snapshot instead of dumping whole objects

## Execution Notes
- Suggested implementation path:
- inspect current blueprint telemetry path
- add normalized snapshot builders
- wire snapshot collection through runtime bridge/backtest
- validate with tests and a smoke run

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Result
- Per-candle blueprint audit rows were added to the active runtime/backtest path.
- Diagnostics now carry normalized snapshots for the four active modules plus:
- orchestrator snapshot
- final decision snapshot
- The backtest writer now emits a stable file:
- `blueprint_candle_audit.csv`
- The CLI return payload now exposes `blueprint_candle_audit_path`.
- Runtime-bridge tests were hardened with an automatic cache reset fixture to prevent cross-test leakage.

## Validation Result
- Targeted tests:
- `python -m pytest tests/test_strategy_blueprint_runtime_bridge.py tests/test_blueprint_orchestrator_stubbed.py`
- Result: `25 passed`
- Bytecode compile:
- `python -m py_compile core/strategy_blueprint/telemetry.py core/strategy_blueprint/runtime_bridge.py backtest/run_backtest.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: passed
- Smoke backtest:
- `python backtest/run_backtest.py --symbols USDJPY --start 2026-03-12 --end 2026-03-15 --run-id task0163_candle_audit_smoke_20260316_1458 --stage-trace --runtime-profile --skip-post-backtest --log-level WARNING`
- Result:
- run completed successfully
- new file emitted: `backtest/output/task0163_candle_audit_smoke_20260316_1458/blueprint_candle_audit.csv`
- audit rows written: `188`
- sample rows clearly show module snapshots, orchestrator snapshot, and final rejection reason per candle

## Changed Files
- `core/strategy_blueprint/telemetry.py`
- `core/strategy_blueprint/runtime_bridge.py`
- `backtest/run_backtest.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `task_manager/index.md`

## Follow-up
- Use the new `blueprint_candle_audit.csv` on the one-month pre-war USDJPY window.
- Audit the volatile zero-candidate days `2026-02-09` and `2026-02-11` with this new file.
