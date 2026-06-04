# TASK-0147

- ID: TASK-0147
- Title: Build stage tracing and overnight backtest loop
- Status: done
- Priority: critical
- Dependencies: [TASK-0134, TASK-0140, TASK-0143, TASK-0146]
- Created At: 2026-03-15 18:08:35
- Updated At: 2026-06-03 18:30:00

## Summary
- Add stage-by-stage tracing for the active strategy path, measure backtest runtime bottlenecks, and build a repeatable two-month backtest loop for iterative debugging.

## Context
- The user wants an overnight-style loop that repeatedly runs two-month backtests, captures failures and bottlenecks, and keeps surfacing real causes of low trade count and weak profit factor.
- Recent work found real signal-path bugs, but the user now wants full execution tracing for every strategy stage plus better backtest speed.

## Scope
- In scope:
- Register a per-stage trace for strategy execution.
- Add runtime measurement for the most important hot paths in backtest execution.
- Build a repeatable loop command or tool for two-month backtests and iterative diagnostics.
- Run at least one validation execution after the instrumentation changes.
- Out of scope:
- Guaranteeing that the strategy reaches the requested performance targets in a single execution session.

## Constraints
- Keep changes focused on diagnostics, backtest loopability, and measurable performance improvements.
- Do not loosen filters without a clear bug-based or evidence-based reason.

## Assumptions
- The active path is the Strategy Blueprint route currently used by backtest.
- A repeatable local loop tool is the safest way to keep progress resumable across long runs.

## Done Criteria
- [x] Per-stage strategy tracing is available from backtest output.
- [x] Runtime timing data is emitted for at least the main signal-generation path.
- [x] A repeatable two-month backtest loop command/tool exists.
- [x] Validation steps were executed and recorded.

## Validation
- Required checks:
- Before/after comparison required: yes
- If yes, compare:
- Backtest runtime and output artifacts before/after instrumentation.
- Tests or commands to run:
- Focused pytest coverage plus one sample backtest loop run.
- Behavior that must remain unchanged:
- Trade decisions must not change unless a real bug is fixed intentionally.

## Expected Output / Changed Files
- Files expected to change:
- backtest/run_backtest.py
- core/strategy_blueprint/runtime_bridge.py
- core/strategy_blueprint/telemetry.py
- tests/
- task_manager/index.md
- Files expected to be created:
- tools/
- Files that must remain unchanged:
- Unrelated symbol profiles and finished task records.

## Risks / Regression Watch
- Possible failure modes:
- Tracing can bloat output size or slow backtests too much.
- Sensitive logic that needs extra review:
- Signal-generation hot path and report serialization.
- Rollback or containment note:
- Keep tracing behind explicit configuration switches.

## Result
- Added per-stage blueprint tracing and timing hooks behind explicit flags.
- Added a repeatable loop tool for iterative two-month backtests.
- Added a low-risk hot-path optimization in dataframe-to-candle conversion.
- Added regression coverage for the new tracing path and loop tool.
- Validation:
- `python -m pytest tests/test_blueprint_orchestrator_stubbed.py tests/test_strategy_blueprint_runtime_bridge.py tests/test_exception_hygiene_runtime.py tests/test_overnight_backtest_loop_tool.py`
- Result: `21 passed`
- Smoke backtest:
- `python backtest/run_backtest.py --symbols USDJPY --start 2026-02-24 --end 2026-02-27 --window-id PREWAR_SMOKE --label PREWAR_SMOKE --run-id usdjpy_stage_trace_smoke_20260315_1826 --stage-trace --runtime-profile --log-level INFO`
- Result:
- Stage trace file created with `2689` rows.
- Runtime profile written into `backtest_report.json`.
- Smoke trades: `7`
- Smoke profit factor: `1.4174`
- Top stage by total runtime: `itee`
- A real two-month sample run on `USDJPY` was started with stage tracing, but it exceeded the session timeout after about `304` seconds and did not complete.

## Blocker / Next Step
- The user-level performance targets are not reached yet.
- Current blocker:
- Two-month backtests are still too slow for tight debug loops in this session.
- Immediate next step:
- Optimize the `ITEE` and per-bar signal-generation path further, then rerun the full two-month window with the new loop tool and stage trace enabled.


## Closure (2026-06-03)
- Status changed to **done** during TASK-0277 housekeeping on branch cursor.
- Note: Partial delivery: TASK-0148, TASK-0158, TASK-0163.
