- ID: TASK-0208
- Title: Audit non-D1-range blocked candidates near execution
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0207]
- Created At: 2026-03-22 11:05:39
- Updated At: 2026-03-22 11:08:55

## Summary
- Build a reusable audit for the highest-quality rejected candidates that are not explicit `D1_RANGE` and not `Exhausted`, then run it on the isolated USDJPY month from `TASK-0207`.

## Context
- `TASK-0207` removed the last executed explicit `D1_RANGE` path and collapsed the calibrated month to zero trades.
- The next safe slice must inspect which other candidate families are closest to execution so recovery does not reopen a semantically invalid range path.
- Quick read-only inspection on `backtest/output/task0207_prewar_1m_20260322_101252/blueprint_candle_audit.csv` shows two small candidate families near execution:
- `WAIT_H4_RANGE + SET-READY`
- `WAIT_H1_BULLISH_FLIP + CONDITIONAL`

## Scope
- In scope:
- add one small analysis tool for ranking blocked near-execution blueprint candidates from `blueprint_candle_audit.csv`
- add focused automated coverage for the tool
- generate one report on `TASK-0207` output and record the findings
- Out of scope:
- changing runtime behavior
- soft-enabling any new entry family
- backtest reruns with behavior changes

## Constraints
- Do not modify unrelated dirty files such as `.obsidian/workspace.json` and `docs/trade_execution_audit_summary.md`.
- Keep the change read-only with respect to strategy execution logic.
- Use only real backtest output already present in the workspace for this slice.

## Assumptions
- Ranking candidate families by execution proximity and basic setup quality is sufficient to choose the next recovery slice.
- The isolated USDJPY month from `TASK-0207` remains the authoritative calibration window for this decision.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted tool test with synthetic candle-audit rows
- direct run on `backtest/output/task0207_prewar_1m_20260322_101252`
- Before/after comparison required: no
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider tests/test_blocked_candidate_audit_tool.py -q`
- `python -m py_compile tools/blocked_candidate_audit.py tests/test_blocked_candidate_audit_tool.py`
- `python tools/blocked_candidate_audit.py --run-dir backtest/output/task0207_prewar_1m_20260322_101252 --symbol USDJPY`
- Behavior that must remain unchanged:
- runtime bridge rejection behavior
- existing backtest artifacts outside the new generated report

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- this task file
- Files expected to be created:
- `tools/blocked_candidate_audit.py`
- `tests/test_blocked_candidate_audit_tool.py`
- `backtest/output/task0207_prewar_1m_20260322_101252/blocked_candidate_audit.md`
- Files that must remain unchanged:
- `core/strategy_blueprint/runtime_bridge.py`
- `config/profiles/usdjpy_single_symbol_calibration.yaml`
- `.obsidian/workspace.json`
- `docs/trade_execution_audit_summary.md`

## Risks / Regression Watch
- Possible failure modes:
- a simplistic ranking heuristic could over-prioritize noisy candidates
- report wording may overstate data-only evidence as a behavioral recommendation
- Sensitive logic that needs extra review:
- filtering rules for excluding explicit `D1_RANGE` and `Exhausted` paths
- Rollback or containment note:
- revert only the new tool and test if the report is not decision-useful

## Execution Notes
- Suggested implementation path:
- load `blueprint_candle_audit.csv`
- filter to rejected rows with meaningful Avandra status
- aggregate by candidate family and sort by execution proximity
- emit a short markdown report with top families and example rows
- Code areas to inspect first:
- `tools/blueprint_rearm_audit.py`
- `tools/blueprint_funnel_report.py`
- Important references:
- `backtest/output/task0207_prewar_1m_20260322_101252/blueprint_candle_audit.csv`
- `core/itee/mtf.py`
- `core/strategy_blueprint/runtime_bridge.py`

## Handoff Notes
- If execution cannot complete, the blocker and exact technical reason must be recorded before moving the task.

## Result
- Added `tools/blocked_candidate_audit.py` to rank rejected blueprint rows that are still near execution using only `blueprint_candle_audit.csv`.
- Added focused coverage in `tests/test_blocked_candidate_audit_tool.py`.
- Generated the real-data report:
- `backtest/output/task0207_prewar_1m_20260322_101252/blocked_candidate_audit.md`
- Report result on the isolated USDJPY month:
- candidate rows after filtering: `14`
- candidate families after filtering: `3`
- top family is now clearly:
- `WAIT_H4_RANGE + SET-READY + SELL`
- `5` rows from `2026-01-21T08:30:00+00:00` to `2026-01-22T15:45:00+00:00`
- ITEE signature: `UP/RANGE/RANGE`, phase `Weakening`, combined bias `Conflict`
- Avandra signature: flags `OK`, median score `69`
- setup quality snapshot: finite RR rows `3 / 5`, positive RR rows `3 / 3`, median RR `1.063`, max RR `1.252`
- weaker competing family:
- `WAIT_H1_BULLISH_FLIP + CONDITIONAL + BUY`
- `8` rows, but still carries `MTF_CONFLICT_H4_BEARISH_H1_BULLISH`
- median RR is negative at `-0.383`
- only `1 / 3` finite RR rows is positive
- This narrows the next recovery question:
- do not reopen any `D1_RANGE*` branch
- do not prioritize `WAIT_H1_BULLISH_FLIP`
- inspect whether `WAIT_H4_RANGE + SET-READY + SELL` is a defensible explicit contract or just another semantically invalid conflict path

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_blocked_candidate_audit_tool.py -q`
- Result: passed (`1 passed`)
- `python -m py_compile tools/blocked_candidate_audit.py tests/test_blocked_candidate_audit_tool.py`
- Result: passed
- `python tools/blocked_candidate_audit.py --run-dir backtest/output/task0207_prewar_1m_20260322_101252 --symbol USDJPY`
- Result: passed; wrote `backtest/output/task0207_prewar_1m_20260322_101252/blocked_candidate_audit.md`

## Risks / Limitations
- The ranking is intentionally heuristic and measures execution proximity plus basic setup quality, not realized hypothetical PnL.
- This slice is read-only with respect to runtime behavior, so it identifies the next candidate family but does not prove that enabling it would be profitable.
