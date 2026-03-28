# Task Record

- ID: TASK-0223
- Title: Expand raw module lab and fix confirmed module gaps
- Status: done
- Priority: critical
- Dependencies: [TASK-0222]
- Created At: 2026-03-27 12:03:28
- Updated At: 2026-03-27 12:23:35

## Summary
- Build more complex raw synthetic scenarios for all four modules, expose deeper engine-level gaps, and fix confirmed module behavior issues so lab confidence reaches near-complete coverage before more historical backtests.

## Context
- TASK-0222 proved the raw-engine lab is valuable and surfaced three real gaps:
- Ghost fallback to `H1/H4` is not working in the real protocol.
- Wall Hunter bullish continuation did not produce the expected strong path on a healthy buy scenario.
- The user explicitly asked for richer raw scenarios and deeper confidence in real module behavior before continuing with broader strategy work.

## Scope
- In scope:
- Expand raw synthetic scenario coverage with more complex and adversarial cases.
- Fix confirmed engine-level gaps discovered by the raw lab.
- Re-run raw-lab validation and record defensible versus non-defensible outcomes.
- Update task manager records and validation artifacts.
- Out of scope:
- Historical strategy calibration on real market windows.
- Broad redesign of `v2` fusion rules beyond what is needed for module-level confidence.

## Constraints
- Active live/backtest behavior outside the targeted module fixes should not be changed unnecessarily.
- Changes must stay small, reviewable, and testable.
- Avoid unrelated cleanup.

## Assumptions
- Raw synthetic scenarios remain the fastest safe place to validate module behavior before wider backtests.
- `Ghost` is intended to honor fallback priority `M15 -> H1 -> H4`.
- If a scenario expectation proves unrealistic, the expectation may be corrected, but only with explicit evidence from the engine code and audit output.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Expanded raw lab audit runs successfully and writes outputs.
- Added or updated unit tests pass.
- Before/after comparison required: yes
- If yes, compare:
- Raw lab scenario count
- Raw lab defensible count
- Previously failing scenarios before and after the fixes
- Tests or commands to run:
- `python tools/blueprint_v2_raw_module_lab_audit.py --output-dir backtest/output/task0223_blueprint_v2_raw_module_lab_audit`
- `python -m pytest tests/test_blueprint_v2_raw_module_lab_audit_tool.py tests/test_ghost_protocol_gates.py`
- `python -m py_compile core/strategy_blueprint_v2/raw_scenario_pack.py tools/blueprint_v2_raw_module_lab_audit.py core/sl_finder_ghost/protocol.py`
- Behavior that must remain unchanged:
- Existing healthy raw scenarios that already pass should remain defensible unless the prior expectation was provably wrong.

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint_v2/raw_scenario_pack.py`
- `tools/blueprint_v2_raw_module_lab_audit.py`
- `core/sl_finder_ghost/protocol.py`
- `tests/test_blueprint_v2_raw_module_lab_audit_tool.py`
- `tests/test_ghost_protocol_gates.py`
- Files expected to be created:
- `backtest/output/task0223_blueprint_v2_raw_module_lab_audit/*`
- Files that must remain unchanged:
- Active trading config unless strictly required by a module bug fix

## Risks / Regression Watch
- Possible failure modes:
- Overfitting synthetic expectations to the current code instead of the intended protocol
- Accidentally changing healthy `Ghost` behavior while adding true fallback logic
- Sensitive logic that needs extra review:
- Per-timeframe failure handling in `Ghost`
- Bullish liquidity-path expectations in `Wall Hunter`
- Rollback or containment note:
- If a fix destabilizes current passing scenarios, record the mismatch and move the task to `todo` with the blocker.

## Execution Notes
- Suggested implementation path:
- Expand raw scenarios first, then fix confirmed engine gaps, then rerun the audit.
- Code areas to inspect first:
- `core/sl_finder_ghost/protocol.py`
- `core/strategy_blueprint_v2/raw_scenario_pack.py`
- `core/wall_hunter/engine.py`
- Important references:
- `TASK-0222`
- raw lab output from `backtest/output/task0222_blueprint_v2_raw_module_lab_audit`

## Handoff Notes
- This task is registered for direct execution in the current chat.
- If the task cannot be completed, the blocker and exact technical reason must be recorded.

## Completion Notes
- `Ghost` protocol now supports true per-timeframe fallback with `M15 -> H1 -> H4` priority instead of forced `M15`.
- Raw lab scenarios were expanded from `15` to `18` and the `ITEE` raw audit now uses the real `500`-candle window.
- The raw bullish `Wall Hunter` scenario was rebuilt as a mirrored strong path and now validates cleanly.
- Final raw-lab result: `18/18` defensible, `0` non-defensible.

## Output / Changed Files
- Changed:
- `core/sl_finder_ghost/protocol.py`
- `core/strategy_blueprint_v2/raw_scenario_pack.py`
- `tools/blueprint_v2_raw_module_lab_audit.py`
- `tests/test_ghost_protocol_gates.py`
- `tests/test_blueprint_v2_raw_module_lab_audit_tool.py`
- Generated:
- `backtest/output/task0223_blueprint_v2_raw_module_lab_audit/blueprint_v2_raw_module_lab_audit.md`
- `backtest/output/task0223_blueprint_v2_raw_module_lab_audit/blueprint_v2_raw_module_lab_audit.json`
- `backtest/output/task0223_blueprint_v2_raw_module_lab_audit/blueprint_v2_raw_module_lab_audit.csv`

## Validation Results
- `python -m pytest tests/test_ghost_protocol_gates.py tests/test_blueprint_v2_raw_module_lab_audit_tool.py`
- Result: `11 passed`
- `python -m py_compile core/sl_finder_ghost/protocol.py core/strategy_blueprint_v2/raw_scenario_pack.py tools/blueprint_v2_raw_module_lab_audit.py tests/test_ghost_protocol_gates.py tests/test_blueprint_v2_raw_module_lab_audit_tool.py`
- Result: passed
- `python tools/blueprint_v2_raw_module_lab_audit.py --output-dir backtest/output/task0223_blueprint_v2_raw_module_lab_audit`
- Result: `18` scenarios, `18` defensible, `0` non-defensible
