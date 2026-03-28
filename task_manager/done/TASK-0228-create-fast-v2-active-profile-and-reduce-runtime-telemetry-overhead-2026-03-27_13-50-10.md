# Task Record

- ID: TASK-0228
- Title: Create fast v2 active profile and reduce runtime telemetry overhead
- Status: done
- Priority: critical
- Dependencies: [TASK-0227]
- Created At: 2026-03-27 13:50:10
- Updated At: 2026-03-27 14:09:20

## Summary
- Build a fast `v2_active` backtest profile and reduce avoidable runtime telemetry overhead, then rerun the fixed one-month `USDJPY` window to measure runtime improvement.

## Context
- The user asked to create a fast profile and work on execution architecture because current one-month runs are too slow.
- TASK-0227 concluded that hardware is weak, but the dominant slowdown also comes from software architecture and especially the heavy `v2_shadow` path.

## Scope
- In scope:
- Add a fast `v2_active` profile for one-symbol iteration.
- Add a config contract flag to disable candle-audit generation for speed runs.
- Reduce `v2_active` telemetry payload when full candle audit is disabled.
- Rerun the fixed one-month `USDJPY` prewar window and record runtime.
- Out of scope:
- Deep rewrite of the whole backtest engine.
- Strategy-quality changes.

## Constraints
- Keep behavior-compatible defaults for existing profiles.
- No broad logic change to `v1` or `v2_shadow`.
- Keep audit-heavy paths available for investigation profiles.

## Assumptions
- `v2_active` plus lighter telemetry is the right fast-iteration mode.
- Existing shadow-audit workflows can stay on their own dedicated profiles.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- `python -m pytest tests\\test_strategy_blueprint_v2_runtime_shadow.py`
- `python backtest\\run_backtest.py --config-path config\\profiles\\blueprint_v2_active_fast.yaml --symbols USDJPY --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label PREWAR_1M --run-id task0228_v2_active_fast_prewar_1m --output-dir backtest\\output --skip-post-backtest`
- Before/after comparison required: yes
- If yes, compare:
- Latest `v2_shadow` one-month wall time versus new `v2_active_fast` wall time
- Presence/absence of `blueprint_candle_audit.csv`
- Behavior that must remain unchanged:
- Existing `v2_shadow` tests and active signal emission behavior

## Expected Output / Changed Files
- Files expected to change:
- `core/config_loader.py`
- `core/strategy_blueprint_v2/runtime.py`
- `backtest/run_backtest.py`
- `task_manager/index.md`
- Files expected to be created:
- `config/profiles/blueprint_v2_active_fast.yaml`
- `backtest/output/task0228_v2_active_fast_prewar_1m/*`
- Files that must remain unchanged:
- `v1` fusion rules
- module engines

## Risks / Regression Watch
- Possible failure modes:
- Hiding diagnostics needed by existing audit workflows
- Breaking active `v2` tests that expect full diagnostic payload
- Sensitive logic that needs extra review:
- `build_candle_audit_row` expectations versus reduced diagnostics
- Rollback or containment note:
- Keep full diagnostics as default and only slim them when the fast profile explicitly disables candle audit.

## Handoff Notes
- This task is registered for direct execution in the current chat.

## Result
- Added a dedicated fast profile:
- `config/profiles/blueprint_v2_active_fast.yaml`
- Added `strategy_blueprint.candle_audit_enabled` to keep full audit as the default but allow fast runs to disable candle-audit generation.
- `backtest/run_backtest.py` now skips building and writing `blueprint_candle_audit.csv` when that flag is off.
- `core/strategy_blueprint_v2/runtime.py` now emits slim diagnostics in `v2_active` fast mode and adds caches for:
- converted timeframe candle dictionaries
- `ITEE` actual-module results
- `Wall Hunter` actual-module results

## Validation Result
- `python -m pytest tests/test_strategy_blueprint_v2_runtime_shadow.py` -> `7 passed`
- `py_compile` on touched files -> passed
- Config load check for `blueprint_v2_active_fast.yaml` -> passed

## Runtime Comparison
- Same fast profile before runtime-cache change:
- run id `task0228_v2_active_fast_prewar_1m`
- wall time: `506.441s`
- trades: `1`
- net profit: about `-1.44723`
- Same fast profile after runtime-cache change:
- run id `task0228_v2_active_fast_prewar_1m_cache`
- wall time: `168.860s`
- trades: `1`
- net profit: about `-1.44705`
- Improvement versus same fast profile baseline: about `66.66%`
- Improvement versus last one-month `v2_shadow` run (`~521.2s`): about `67.60%`
- `blueprint_candle_audit.csv` is no longer produced in fast mode, as intended.

## Follow-up
- Fast iteration is now cheap enough to resume logic-gap debugging on `v2_active_fast`.
- When deep comparison is needed, keep using the heavier `v2_shadow` audit profile separately.
