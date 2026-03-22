# Task Record

- ID: TASK-0210
- Title: Audit WAIT_H4_RANGE signal-bar-close outcome quality
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0209]
- Created At: 2026-03-22 13:04:31
- Updated At: 2026-03-22 13:06:59

## Summary
- Extend the read-only `WAIT_H4_RANGE` audit so it also reconstructs the actual market-style `signal_bar_close` outcome path, not only the later zone-touch path.

## Context
- `TASK-0209` proved the five `WAIT_H4_RANGE + SET-READY + SELL` rows split into one clean `2026-01-21 ASIA` cluster and one unsafe `2026-01-22 NY` cluster.
- The active runtime uses `signal_bar_close` entry semantics in the isolated USDJPY calibration profile.
- Before any runtime contract is reopened, the clean subset must be verified under the same entry semantics the runtime would actually emit.

## Scope
- In scope:
- extend `tools/wait_h4_range_candidate_audit.py` with market-style outcome reconstruction from signal-bar close
- add focused automated coverage for the new report fields
- regenerate the report on `backtest/output/task0207_prewar_1m_20260322_101252`
- record the findings under `TASK-0165`
- Out of scope:
- changing runtime behavior
- reopening `WAIT_H4_RANGE` in the runtime bridge
- backtest reruns with behavior changes

## Constraints
- Keep strategy execution logic unchanged.
- Do not modify unrelated dirty files such as `.obsidian/workspace.json` and `docs/trade_execution_audit_summary.md`.
- Use only existing real backtest output already present in the workspace.

## Assumptions
- Reconstructing the first-touch outcome from signal-bar close with existing raw M15 candles is sufficient to decide whether the clean subset is compatible with the active `signal_bar_close` contract.
- The isolated month from `TASK-0207` remains the authoritative decision window for this slice.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted tool test with synthetic rows covering both clean and unsafe signal-bar-close paths
- direct run on `backtest/output/task0207_prewar_1m_20260322_101252`
- Before/after comparison required: no
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider tests/test_wait_h4_range_candidate_audit_tool.py -q`
- `python -m py_compile tools/wait_h4_range_candidate_audit.py tests/test_wait_h4_range_candidate_audit_tool.py`
- `python tools/wait_h4_range_candidate_audit.py --run-dir backtest/output/task0207_prewar_1m_20260322_101252 --symbol USDJPY`
- Behavior that must remain unchanged:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/itee/mtf.py`

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- this task file
- Files expected to be created:
- `backtest/output/task0207_prewar_1m_20260322_101252/wait_h4_range_candidate_audit.md`
- Files that must remain unchanged:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/itee/mtf.py`
- `.obsidian/workspace.json`
- `docs/trade_execution_audit_summary.md`

## Risks / Regression Watch
- Possible failure modes:
- OHLC-only reconstruction may still overstate certainty when signal-close entry and SL/TP1 happen in the same bar
- a clean zone-touch path may still be poor under immediate market entry, which would rule out reopening under the current runtime semantics
- Sensitive logic that needs extra review:
- first-touch ordering from signal-bar close versus zone-touch entry
- report wording so that reconstructed quality is not overstated as proven profitability
- Rollback or containment note:
- revert only the audit tool, test, regenerated report, and task records if the extra metric is not decision-useful

## Execution Notes
- Suggested implementation path:
- add a second first-touch reconstruction path that starts from signal-bar close
- expose separate summary counts for market-style outcome quality
- regenerate the report and compare the clean `ASIA` cluster against the unsafe `NY` cluster
- Code areas to inspect first:
- `tools/wait_h4_range_candidate_audit.py`
- `core/strategy_blueprint/orchestrator.py`
- `core/strategy_blueprint/runtime_bridge.py`
- Important references:
- `backtest/output/task0207_prewar_1m_20260322_101252/blueprint_candle_audit.csv`
- `backtest/output/task0207_prewar_1m_20260322_101252/raw_data/USDJPY_M15.csv`
- `backtest/output/task0207_prewar_1m_20260322_101252/wait_h4_range_candidate_audit.md`

## Handoff Notes
- If execution cannot complete, the blocker and exact technical reason must be recorded before moving the task.

## Result
- Extended `tools/wait_h4_range_candidate_audit.py` so each blocked row now reports both:
- zone-touch outcome quality after the later Avandra entry touch
- market-style outcome quality under immediate `signal_bar_close` entry
- Updated `tests/test_wait_h4_range_candidate_audit_tool.py` with focused coverage for the new market-style report fields.
- Regenerated the real-data report:
- `backtest/output/task0207_prewar_1m_20260322_101252/wait_h4_range_candidate_audit.md`
- Real-data result on the five isolated USDJPY rows:
- `2026-01-21 ASIA`: `3 / 3` rows remain `TP1_BEFORE_SL` even under immediate `signal_bar_close` market entry
- `2026-01-22 NY`: `2 / 2` rows are already `INVALID_SIGNAL_CLOSE_GEOMETRY` before any later zone-touch argument, and both still carry `Ghost` coherence failure
- This means the clean `ASIA` subset is not only a later zone-touch artifact.
- On the current calibration data it is also compatible with the active runtime entry semantics, while the unsafe `NY` subset still fails structurally.

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_wait_h4_range_candidate_audit_tool.py -q`
- Result: passed (`1 passed`)
- `python -m py_compile tools/wait_h4_range_candidate_audit.py tests/test_wait_h4_range_candidate_audit_tool.py`
- Result: passed
- `python tools/wait_h4_range_candidate_audit.py --run-dir backtest/output/task0207_prewar_1m_20260322_101252 --symbol USDJPY`
- Result: passed; rewrote `backtest/output/task0207_prewar_1m_20260322_101252/wait_h4_range_candidate_audit.md`

## Risks / Limitations
- The reconstruction still uses OHLC bars, so any intra-bar path inside a touched bar remains conservative rather than tick-accurate.
- This slice proves compatibility with the current entry semantics on the isolated month only; it does not yet prove that reopening the clean subset improves month-level profitability.
