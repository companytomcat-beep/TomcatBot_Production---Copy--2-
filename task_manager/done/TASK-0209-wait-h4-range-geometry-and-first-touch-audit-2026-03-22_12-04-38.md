- ID: TASK-0209
- Title: Audit WAIT_H4_RANGE candidate geometry and first-touch quality
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0208]
- Created At: 2026-03-22 12:04:38
- Updated At: 2026-03-22 12:08:05

## Summary
- Build a repeatable read-only audit for the five `WAIT_H4_RANGE + SET-READY + SELL` USDJPY rows so the next recovery step is based on exact zone position, signal-bar-close geometry, and first-touch outcome quality.

## Context
- `TASK-0208` ranked blocked non-`D1_RANGE*` candidates and isolated one dominant family:
- `WAIT_H4_RANGE + SET-READY + SELL`
- The next slice must decide whether that family contains a defensible executable path or another semantically invalid leak.
- Manual inspection already shows two distinct subclusters:
- `2026-01-21` `ASIA`
- `2026-01-22` `NY`

## Scope
- In scope:
- add one small read-only audit tool for candidate geometry and follow-through
- add focused automated coverage for the tool
- run the tool on `backtest/output/task0207_prewar_1m_20260322_101252`
- record the real-data findings under `TASK-0165`
- Out of scope:
- changing runtime behavior
- backtest reruns with modified logic
- reopening any `D1_RANGE*` branch

## Constraints
- Keep strategy execution logic unchanged.
- Do not overwrite unrelated dirty files such as `.obsidian/workspace.json` and `docs/trade_execution_audit_summary.md`.
- Use only existing real backtest output in the workspace.

## Assumptions
- The five isolated rows from `TASK-0208` are sufficient to judge whether this family deserves a narrower explicit contract.
- Raw `USDJPY_M15` candles are enough to reconstruct zone touch timing and coarse first-touch outcome quality.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted tool test with synthetic blocked-candidate rows and raw candles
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
- `tools/wait_h4_range_candidate_audit.py`
- `tests/test_wait_h4_range_candidate_audit_tool.py`
- `backtest/output/task0207_prewar_1m_20260322_101252/wait_h4_range_candidate_audit.md`
- Files that must remain unchanged:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/itee/mtf.py`
- `.obsidian/workspace.json`
- `docs/trade_execution_audit_summary.md`

## Risks / Regression Watch
- Possible failure modes:
- coarse OHLC-based first-touch reconstruction may overstate certainty when entry touch and SL/TP happen in the same bar
- signal-bar-close quality may be confused with zone-touch quality unless both are reported separately
- Sensitive logic that needs extra review:
- zone-state classification relative to side and entry zone
- first-touch outcome classification on same-bar overlap
- Rollback or containment note:
- revert only the new audit tool, test, and generated report if the report is not decision-useful

## Execution Notes
- Suggested implementation path:
- load the five blocked rows from `blueprint_candle_audit.csv`
- reconstruct signal-bar close from raw `M15`
- classify zone relation and signal-close RR
- reconstruct first entry-zone touch / execution-entry touch and coarse TP1-vs-SL ordering
- emit a short markdown report with row table and cluster summary
- Code areas to inspect first:
- `tools/blocked_candidate_audit.py`
- `tools/signal_fill_bridge_audit.py`
- `core/itee/mtf.py`
- Important references:
- `backtest/output/task0207_prewar_1m_20260322_101252/blueprint_candle_audit.csv`
- `backtest/output/task0207_prewar_1m_20260322_101252/raw_data/USDJPY_M15.csv`
- `backtest/output/task0207_prewar_1m_20260322_101252/blocked_candidate_audit.md`

## Handoff Notes
- If execution cannot complete, the blocker and exact technical reason must be recorded before moving the task.

## Result
- Added `tools/wait_h4_range_candidate_audit.py` to reconstruct signal-bar-close geometry, Avandra zone position, and coarse first-touch outcome quality for blocked `WAIT_H4_RANGE` candidates.
- Added focused coverage in `tests/test_wait_h4_range_candidate_audit_tool.py`.
- Generated the real-data report:
- `backtest/output/task0207_prewar_1m_20260322_101252/wait_h4_range_candidate_audit.md`
- Real-data outcome on the five isolated USDJPY rows:
- the family splits into two clusters, not one uniform contract
- `2026-01-21 ASIA`: `3` rows, all `3` keep positive market-valid signal-close RR, all first-touch paths are `TP1_BEFORE_SL`, no `Ghost` coherence failures
- `2026-01-22 NY`: `2` rows, both signal-close entries are already beyond the proposed stop so market-style RR is invalid, both carry `Ghost` coherence failure, and both first-touch bars overlap stop-loss
- This means the `WAIT_H4_RANGE + SET-READY + SELL` family is only partially defensible.
- The clean evidence is currently limited to the `2026-01-21 ASIA` subcluster, while the `2026-01-22 NY` rows remain semantically unsafe.

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_wait_h4_range_candidate_audit_tool.py -q`
- Result: passed (`1 passed`)
- `python -m py_compile tools/wait_h4_range_candidate_audit.py tests/test_wait_h4_range_candidate_audit_tool.py`
- Result: passed
- `python tools/wait_h4_range_candidate_audit.py --run-dir backtest/output/task0207_prewar_1m_20260322_101252 --symbol USDJPY`
- Result: passed; wrote `backtest/output/task0207_prewar_1m_20260322_101252/wait_h4_range_candidate_audit.md`

## Risks / Limitations
- First-touch quality is reconstructed from OHLC bars, so any bar that touches both entry and stop/target is classified conservatively as overlap rather than a clean hypothetical fill.
- This slice still does not prove profitability for reopening `WAIT_H4_RANGE`; it only separates the clean `ASIA` subset from the unsafe `NY` subset.
