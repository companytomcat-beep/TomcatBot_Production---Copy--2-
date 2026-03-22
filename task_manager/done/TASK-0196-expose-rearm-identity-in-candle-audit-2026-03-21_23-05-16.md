- ID: TASK-0196
- Title: Expose stable rearm identity in candle audit
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0195]
- Created At: 2026-03-21 23:05:16
- Updated At: 2026-03-21 23:08:53

## Summary
- Expose explicit `rearm_key` and `setup_family_key` in blueprint candle-audit output and teach the focused rearm-audit tool to prefer those fields.

## Context
- TASK-0195 narrowed the open blocker to the remaining `2026-02-18` sell burst versus the smaller `2026-02-09` buy burst.
- Deep audit in this run showed duplicate control is active, but accepted rows in `blueprint_candle_audit.csv` do not persist the accepted signal identity fields.
- That forces future burst analysis to infer accepted identities indirectly from `management_events.csv`, which is weaker than reading the accepted row itself.

## Scope
- In scope:
- add explicit accepted-signal identity fields to runtime diagnostic snapshots and candle-audit rows
- update the focused rearm-audit tool to prefer explicit keys when present
- add regression coverage for the new telemetry contract
- Out of scope:
- changing trading thresholds
- rerunning the full one-month backtest
- altering live-facing risk logic

## Constraints
- No behavior change is allowed in signal generation, duplicate control, or execution rules.
- Shared dirty files outside this slice must remain untouched.

## Assumptions
- The accepted signal already carries stable `rearm_key` and `setup_family_key` attributes when the blueprint path emits them.
- Improving audit observability is the smallest safe step before another burst-quality investigation.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py tests/test_blueprint_rearm_audit_tool.py -q`
- Before/after comparison required: no
- Tests or commands to run:
- targeted pytest command above
- Behavior that must remain unchanged:
- accepted signal generation and duplicate-control semantics

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint/telemetry.py`
- `tools/blueprint_rearm_audit.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `tests/test_blueprint_rearm_audit_tool.py`
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- Files expected to be created:
- this task file
- Files that must remain unchanged:
- backtest outputs from prior validated runs

## Risks / Regression Watch
- Possible failure modes:
- telemetry schema drift could break downstream CSV consumers
- the audit tool could stop supporting older runs if fallback behavior regresses
- Sensitive logic that needs extra review:
- emitted signal snapshot contract
- backward-compatible fallback inside `tools/blueprint_rearm_audit.py`
- Rollback or containment note:
- if validation fails, keep the slice at instrumentation only and do not broaden into runtime logic changes

## Execution Notes
- Suggested implementation path:
- add explicit fields to emitted signal snapshot
- surface them in candle-audit rows
- make the rearm-audit tool prefer explicit fields while preserving fallback reconstruction
- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint/telemetry.py`
- `tools/blueprint_rearm_audit.py`
- Important references:
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- `task_manager/done/TASK-0195-rerun-usdjpy-month-after-stable-rearm-2026-03-21_22-02-56.md`

## Handoff Notes
- If execution cannot finish, record which telemetry field or fallback path failed and stop without touching backtest logic.

## Result
- Blueprint emitted-signal diagnostics now persist:
- `rearm_key`
- `setup_family_key`
- `blueprint_killzone`
- `blueprint_bias`
- Candle-audit rows now surface those values directly, so future burst analysis can read accepted identity from `blueprint_candle_audit.csv` without inferring it from side-channel events.
- `tools/blueprint_rearm_audit.py` now prefers explicit identity fields when present and keeps backward-compatible fallback behavior for older runs.
- A targeted backward-compatible audit was generated on the existing `TASK-0195` run:
- `backtest/output/task0195_prewar_1m_20260321_220259/blueprint_rearm_sell_burst_2026-02-18.md`
- `backtest/output/task0195_prewar_1m_20260321_220259/blueprint_rearm_buy_burst_2026-02-09.md`

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py tests/test_blueprint_rearm_audit_tool.py -q`
- Result: `27 passed`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py core/strategy_blueprint/telemetry.py tools/blueprint_rearm_audit.py tests/test_strategy_blueprint_runtime_bridge.py tests/test_blueprint_rearm_audit_tool.py`
- Result: passed
- Backward-compatible tool runs on the historical `TASK-0195` output succeeded and wrote both comparison reports without requiring a rerun.

## Risks / Limitations
- Existing historical runs, including `TASK-0195`, still show `0` explicit identity rows because their candle-audit CSV files were generated before this telemetry change.
- The next rerun is required to observe the new explicit identity fields on real burst data instead of fallback reconstruction.
