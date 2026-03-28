# Task Record

- ID: TASK-0224
- Title: Build v2 shadow gap audit and run real window
- Status: done
- Priority: critical
- Dependencies: [TASK-0220, TASK-0223]
- Created At: 2026-03-27 12:27:27
- Updated At: 2026-03-27 12:44:55

## Summary
- Build a focused audit tool for `v2_shadow` candle outputs, then run a fixed real-data USDJPY window so the gap between healthy modules and weak real backtest behavior becomes explicit and actionable.

## Context
- The raw synthetic lab now passes `18/18`, so the next bottleneck is no longer module correctness in isolation.
- We need a precise real-data audit that explains where `v1` and `v2` diverge, which module contexts dominate the divergence, and what reasons keep `v2` from emitting trades.

## Scope
- In scope:
- Add a tool that reads `blueprint_candle_audit.csv` and summarizes `v1/v2` shadow divergence.
- Add tests for the audit tool.
- Run a fixed `USDJPY` real-data shadow backtest on a stable window.
- Generate a report that lists dominant divergence causes and representative rows.
- Out of scope:
- Broad fusion-rule redesign.
- Trade-result optimization.

## Constraints
- Active strategy behavior must remain unchanged unless a strictly necessary telemetry fix is required.
- Keep changes small and reviewable.

## Assumptions
- Existing `blueprint_candle_audit.csv` has enough fields to explain the first real-data gap layer.
- A one-month prewar `USDJPY` window is the best first real-data audit target.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Audit tool writes machine-readable and markdown outputs.
- Tool test passes.
- Real-data shadow run completes and the audit report is generated from its candle audit file.
- Before/after comparison required: yes
- If yes, compare:
- Top `v2` rejection reasons on changed rows
- Count of `v1 accepted / v2 rejected` rows
- Dominant module states on changed rows
- Tests or commands to run:
- `python -m pytest tests/test_blueprint_v2_shadow_gap_audit_tool.py`
- `python tools/blueprint_v2_shadow_gap_audit.py --input <blueprint_candle_audit.csv> --output-dir <dir>`
- `python backtest/run_backtest.py --config-path config/profiles/blueprint_v2_shadow_smoke.yaml --symbol USDJPY --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label PREWAR_1M --run-id task0224_v2_shadow_prewar_1m_gap --skip-post-backtest`

## Expected Output / Changed Files
- Files expected to change:
- `tools/blueprint_v2_shadow_gap_audit.py`
- `tests/test_blueprint_v2_shadow_gap_audit_tool.py`
- Files expected to be created:
- `backtest/output/task0224_v2_shadow_prewar_1m_gap/*`
- `backtest/output/task0224_v2_shadow_gap_audit/*`
- Files that must remain unchanged:
- Active live config and fusion rules

## Risks / Regression Watch
- Possible failure modes:
- Backtest runtime may still be high on the one-month window.
- Candle audit may miss some deeper module details, requiring a later telemetry pass.
- Sensitive logic that needs extra review:
- Shadow-diff parsing and reason aggregation.
- Rollback or containment note:
- If the real-data run is too slow or fails, record the blocker and keep the audit tool itself completed.

## Execution Notes
- Suggested implementation path:
- Build the CSV audit tool first, then run the fixed shadow window, then summarize the gap.
- Code areas to inspect first:
- `core/strategy_blueprint/telemetry.py`
- `core/strategy_blueprint_v2/telemetry.py`
- `backtest/run_backtest.py`

## Handoff Notes
- This task is registered for direct execution in the current chat.

## Completion Notes
- Added a dedicated shadow-gap audit tool to summarize `v1/v2` divergence from `blueprint_candle_audit.csv`.
- Ran a fixed real-data `USDJPY` one-month prewar shadow backtest and generated a gap report from its candle audit.
- Real-data result: `2208` rows, `39` changed rows, all of them `v1_trade_v2_block`.
- Dominant `v2` rejection reason: `D1_RANGE` with `36/39` changed rows.
- Dominant module signature on changed rows: `ITEE=Choppy_Wait | AV=SET-READY`.
- This means the next bottleneck is no longer module correctness; it is the live-data contract between `ITEE` range/chop states and `v2` fusion gating.

## Output / Changed Files
- Changed:
- `tools/blueprint_v2_shadow_gap_audit.py`
- `tests/test_blueprint_v2_shadow_gap_audit_tool.py`
- Generated:
- `backtest/output/task0224_v2_shadow_prewar_1m_gap/backtest_report.json`
- `backtest/output/task0224_v2_shadow_prewar_1m_gap/blueprint_candle_audit.csv`
- `backtest/output/task0224_v2_shadow_gap_audit/blueprint_v2_shadow_gap_audit.json`
- `backtest/output/task0224_v2_shadow_gap_audit/blueprint_v2_shadow_gap_audit.md`

## Validation Results
- `python -m pytest tests/test_blueprint_v2_shadow_gap_audit_tool.py`
- Result: `2 passed`
- `python -m py_compile tools/blueprint_v2_shadow_gap_audit.py tests/test_blueprint_v2_shadow_gap_audit_tool.py`
- Result: passed
- `python backtest/run_backtest.py --config-path config/profiles/blueprint_v2_shadow_smoke.yaml --symbols USDJPY --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label PREWAR_1M --run-id task0224_v2_shadow_prewar_1m_gap --output-dir backtest/output --skip-post-backtest`
- Result: completed in about `761.6` seconds, `12` trades, net `-188.62`, `profit factor = 0.0`
- `python tools/blueprint_v2_shadow_gap_audit.py --input backtest/output/task0224_v2_shadow_prewar_1m_gap/blueprint_candle_audit.csv --output-dir backtest/output/task0224_v2_shadow_gap_audit`
- Result: `39` changed rows, top reason `D1_RANGE`
