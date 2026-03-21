- ID: TASK-0167
- Title: Stop Avandra no-trigger setups from promoting to conditional
- Status: done
- Priority: critical
- Dependencies: [TASK-0165, TASK-0166]
- Created At: 2026-03-17 00:23:47
- Updated At: 2026-03-17 00:39:09

## Summary
- Prevent AVANDRA from promoting non-trigger setups into `CONDITIONAL`, because that lets technically invalid setups leak into execution.

## Context
- Clean one-month USDJPY audit still showed accepted BUY signals while `ITEE` bias was `Range_Bearish_Probe`.
- Those accepted rows had `avandra_status=CONDITIONAL` together with `avandra_flags_reason=NO_TRIGGER`.
- This indicates AVANDRA can overwrite an `OBSERVATION`/`NO_TRIGGER` state with `CONDITIONAL` later in the pipeline.

## Scope
- In scope:
- patch AVANDRA status promotion logic
- add regression coverage
- rerun the clean one-month USDJPY window
- compare buy-side leakage and overall quality
- Out of scope:
- threshold tuning
- removing all `CONDITIONAL` handling from blueprint

## Constraints
- No blind softening or tightening.
- Keep the change limited to the proven invalid promotion path.

## Assumptions
- `CONDITIONAL` should only be a downgrade of an otherwise executable setup, not an upgrade of a failed trigger.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted AVANDRA regression test
- one-month USDJPY pre-war rerun on active clean config
- Before/after comparison required: yes
- If yes, compare:
- accepted BUY signals on bearish ITEE bias
- total trades
- profit factor
- net profit

## Expected Output / Changed Files
- Files expected to change:
- `core/avandra_v9/engine.py`
- `tests/test_avandra_golden_fixture.py`
- `task_manager/index.md`
- Files expected to be created:
- this task file

## Risks / Regression Watch
- Possible failure modes:
- trade count may fall if invalid conditional promotions were contributing throughput
- other true `CONDITIONAL` paths must remain intact

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Result
- AVANDRA no longer upgrades a failed `NO_TRIGGER` observation into `CONDITIONAL`.
- The invalid promotion path was in `core/avandra_v9/engine.py`, where H4/H1 conflict downgrade logic could overwrite a non-executable setup.
- A regression test now locks this behavior.

## Validation Result
- Targeted validation:
- `python -m pytest tests/test_avandra_golden_fixture.py tests/test_avandra_sweep_displacement_delta.py tests/test_blueprint_conflict_rules.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: `30 passed`
- Syntax validation:
- `python -m py_compile core/avandra_v9/engine.py tests/test_avandra_golden_fixture.py`
- One-month rerun:
- `backtest/output/task0167_prewar_1m_condfix_20260317_0032/backtest_report.json`

## Measured Delta
- Baseline clean run:
- `backtest/output/task0166_prewar_1m_active_clean_20260316_1636/backtest_report.json`
- After fix:
- `backtest/output/task0167_prewar_1m_condfix_20260317_0032/backtest_report.json`
- total trades: `10 -> 2`
- accepted signals: `32 -> 3`
- profit factor: `0.166509 -> 0.0`
- net profit: `-94.21 -> -47.94`
- max drawdown pct: `3.32 -> 1.43`
- exceptions caught: `0 -> 0`

## Interpretation
- The removed throughput was not healthy throughput.
- The rerun showed that the remaining accepted signals were still structurally suspect and required a second audit slice.
- This fix exposed the next real bug: accepted signals could still survive while ITEE directional bias and AVANDRA execution side disagreed.

## Changed Files
- `core/avandra_v9/engine.py`
- `tests/test_avandra_golden_fixture.py`
- `task_manager/index.md`
- `task_manager/done/TASK-0167-stop-avandra-no-trigger-from-promoting-to-conditional-2026-03-17_00-23-47.md`
