- ID: TASK-0211
- Title: Enable ASIA-only WAIT_H4_RANGE contract
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0210]
- Created At: 2026-03-22 14:06:33
- Updated At: 2026-03-22 14:13:30

## Summary
- Add one minimal explicit runtime contract for `WAIT_H4_RANGE` so only the clean `ASIA` subset can promote, then validate it on targeted tests and the isolated USDJPY month.

## Context
- `TASK-0208` ranked `WAIT_H4_RANGE + SET-READY + SELL` as the strongest remaining non-`D1_RANGE*` recovery family.
- `TASK-0209` and `TASK-0210` proved that family is not uniform:
- `2026-01-21 ASIA` stays structurally clean under the active `signal_bar_close` entry contract.
- `2026-01-22 NY` stays structurally unsafe with invalid market geometry and Ghost coherence failure.
- The next safe slice is to isolate only the defensible subset, not to reopen the whole family.

## Scope
- In scope:
- add an explicit `WAIT_H4_RANGE` acceptance contract in `core/strategy_blueprint/runtime_bridge.py`
- hard-limit that contract to the clean `ASIA` subset conditions found in `TASK-0210`
- add focused unit coverage for accept/reject cases
- run one isolated real-data month rerun on USDJPY calibration profile
- Out of scope:
- changing ITEE bias construction
- changing Avandra thresholds or trigger rules
- reopening the `NY` subset

## Constraints
- Keep the change narrow and local to the runtime bridge.
- Do not modify unrelated dirty files such as `.obsidian/workspace.json` and `docs/trade_execution_audit_summary.md`.
- Do not reopen any `D1_RANGE*` path that was already closed for semantic reasons.

## Assumptions
- The clean-vs-unsafe split observed in `TASK-0210` is strong enough to justify an explicit `ASIA`-only gate as a first recovery slice.
- The isolated month at `2026-01-20 .. 2026-02-20` remains the correct validation window for this decision.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted runtime-bridge tests for accept and reject cases
- one isolated USDJPY rerun with `config/profiles/usdjpy_single_symbol_calibration.yaml`
- Before/after comparison required: yes
- If yes, compare:
- accepted `WAIT_H4_RANGE` rows by killzone
- total trades, profit factor, and drawdown versus `TASK-0207`
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "wait_h4_range"`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-01-20 --end 2026-02-20 --window-id TASK0211_PREWAR_1M --label TASK0211_PREWAR_1M --run-id <new-run-id> --skip-post-backtest --log-level INFO`
- Behavior that must remain unchanged:
- `D1_RANGE*` rejection behavior
- non-`ASIA` `WAIT_H4_RANGE` rows must remain blocked

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- this task file
- Files expected to be created:
- this task file
- new isolated backtest output directory under `backtest/output`
- Files that must remain unchanged:
- `core/itee/mtf.py`
- `core/avandra_v9/engine.py`
- `.obsidian/workspace.json`
- `docs/trade_execution_audit_summary.md`

## Risks / Regression Watch
- Possible failure modes:
- the `ASIA` gate could still admit low-quality rows outside the audited five-row sample
- downstream invalid-level filtering could hide a semantic mistake if the contract is too loose
- Sensitive logic that needs extra review:
- ordering of the new `WAIT_H4_RANGE` contract relative to the existing Ghost and state gates
- killzone and Ghost coherence conditions used to isolate the safe subset
- Rollback or containment note:
- revert only the explicit `WAIT_H4_RANGE` contract and its tests if the isolated rerun does not stay cleanly separated

## Execution Notes
- Suggested implementation path:
- model the new contract beside the existing explicit `D1_RANGE` helpers
- add explicit reject reasons for non-`ASIA` and Ghost-failed `WAIT_H4_RANGE` rows
- validate with focused unit tests first
- then rerun the isolated month and inspect accepted rows plus top-line report metrics
- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- Important references:
- `backtest/output/task0207_prewar_1m_20260322_101252/wait_h4_range_candidate_audit.md`
- `backtest/output/task0207_prewar_1m_20260322_101252/blueprint_candle_audit.csv`

## Handoff Notes
- If execution cannot complete, the blocker and exact technical reason must be recorded before moving the task.

## Result
- Added a narrow explicit `WAIT_H4_RANGE` contract in `core/strategy_blueprint/runtime_bridge.py`.
- The contract admits only:
- non-entry-ready `ITEE` rows with `entry_reason = WAIT_H4_RANGE`
- directional `D1` with `H4 = RANGE` and `H1 = RANGE`
- setup already at `EXECUTE_READY`
- `Avandra` `SET-READY` with `flags_reason = OK`
- H4 zone aligned with side
- `killzone = ASIA`
- no Ghost coherence failure
- Added explicit reject reasons:
- `WAIT_H4_RANGE_NON_ASIA_KILLZONE`
- `WAIT_H4_RANGE_GHOST_COHERENCE_FAILED`
- Added focused regression coverage in `tests/test_strategy_blueprint_runtime_bridge.py`.
- Fresh isolated rerun:
- `backtest/output/task0211_prewar_1m_20260322_140939`
- Real-data outcome versus `TASK-0207` zero-trade month:
- trades: `0 -> 1`
- net profit: `0.0 -> 37.133795961942035`
- accepted `WAIT_H4_RANGE` rows: `0 -> 3`
- accepted `WAIT_H4_RANGE` killzone split: `ASIA = 3`, non-`ASIA = 0`
- unsafe near-execution `NY` rows now surface `WAIT_H4_RANGE_GHOST_COHERENCE_FAILED = 2`
- the three accepted `ASIA` rows collapse to one executed trade because downstream dedup still blocks `2` of them
- the single executed trade exits via `take_profit` on `2026-01-21`

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "wait_h4_range" -q`
- Result: passed (`3 passed`)
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range or wait_h4_range" -q`
- Result: passed (`14 passed`)
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: passed
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-01-20 --end 2026-02-20 --window-id TASK0211_PREWAR_1M --label TASK0211_PREWAR_1M --run-id task0211_prewar_1m_20260322_140939 --skip-post-backtest --log-level INFO`
- Result: passed; wrote `backtest/output/task0211_prewar_1m_20260322_140939`

## Risks / Limitations
- Evidence is still narrow: one symbol, one month, three accepted rows, one executed trade.
- `profit_factor` and `max_drawdown_pct` are not decision-useful yet on this rerun because the month contains only one winner and no losing sequence.
- The next slice should inspect whether the accepted `ASIA` trio is correctly collapsed by dedup into one trade, or whether this newly reopened path needs broader out-of-sample confirmation before any further expansion.
