# Task Record

- ID: TASK-0213
- Title: Run shock-window confirmation for WAIT_H4_RANGE ASIA contract
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0211, TASK-0212]
- Created At: 2026-03-22 16:03:01
- Updated At: 2026-03-22 16:06:29

## Summary
- Run a narrow real-data out-of-sample confirmation on the `SHOCK_16D` USDJPY window to verify whether the reopened `WAIT_H4_RANGE` `ASIA` contract stays clean outside the `TASK-0211` pre-war month.

## Context
- `TASK-0211` reopened a narrow `WAIT_H4_RANGE` path and `TASK-0212` proved the surviving `ASIA` trio collapses only through intended dedup, not a hidden downstream leak.
- The active chain under `TASK-0165` still needs broader evidence before the contract can be trusted or reused on another symbol.
- The project rules require real historical data for quality claims, so the next safe slice is a small out-of-sample confirmation rather than more threshold tuning.

## Scope
- In scope:
- run the same isolated USDJPY calibration profile on the fixed `SHOCK_16D` real-data window
- inspect the resulting `WAIT_H4_RANGE` behavior with existing reports and tools
- record whether the contract remains inactive, rejects cleanly, or produces any accepted/executed path
- Out of scope:
- changing runtime logic
- broadening the contract
- moving to the next symbol

## Constraints
- Keep strategy and backtest code unchanged unless a blocker makes that impossible.
- Do not touch unrelated dirty files such as `.obsidian/workspace.json` and `docs/trade_execution_audit_summary.md`.
- Use real historical data only; no synthetic data for quality conclusions.

## Assumptions
- The `SHOCK_16D` fixed window is the smallest meaningful out-of-sample confirmation for this contract chain.
- Existing audit tools are sufficient to classify any `WAIT_H4_RANGE` rows in the shock run without adding new instrumentation.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- run a real-data `SHOCK_16D` backtest with the isolated USDJPY calibration profile
- inspect `backtest_report.json` for accepted reasons and executed trades
- run `tools/wait_h4_range_candidate_audit.py` on the new run if relevant candidate rows exist
- Before/after comparison required: yes
- If yes, compare:
- `TASK-0211` pre-war one-month run versus the new shock-window run
- Tests or commands to run:
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-02-28 --end 2026-03-15 --window-id TASK0213_SHOCK_16D --label TASK0213_SHOCK_16D --run-id <new-run-id> --skip-post-backtest --log-level INFO`
- `python tools/wait_h4_range_candidate_audit.py --run-dir <new-run-dir> --symbol USDJPY`
- Behavior that must remain unchanged:
- `core/strategy_blueprint/runtime_bridge.py`
- `backtest/run_backtest.py`

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- this task file
- Files expected to be created:
- `backtest/output/task0213_shock_16d_20260322_160301`
- Files that must remain unchanged:
- `core/strategy_blueprint/runtime_bridge.py`
- `backtest/run_backtest.py`
- `.obsidian/workspace.json`
- `docs/trade_execution_audit_summary.md`

## Risks / Regression Watch
- Possible failure modes:
- the shock window may contain no `WAIT_H4_RANGE` path, giving only negative evidence
- the reopened path may appear but remain too data-light to justify any expansion
- Sensitive logic that needs extra review:
- explicit `WAIT_H4_RANGE` gate precedence relative to generic non-entry-ready rejection
- dedup behavior if multiple shock-window rows share the same rearm key
- Rollback or containment note:
- this slice is validation-only; rollback only means discarding the generated run directory if later analysis shows it is not needed

## Execution Notes
- Suggested implementation path:
- run the fixed shock-window backtest with the isolated calibration profile
- inspect the reason histogram and trade output first
- if `WAIT_H4_RANGE` rows exist, classify them with the existing audit tool
- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `tools/wait_h4_range_candidate_audit.py`
- Important references:
- `task_manager/done/TASK-0211-enable-asia-only-wait-h4-range-contract-2026-03-22_14-06-33.md`
- `task_manager/done/TASK-0212-audit-wait-h4-range-asia-dedup-collapse-2026-03-22_15-03-33.md`

## Handoff Notes
- If the shock window shows no `WAIT_H4_RANGE` path at all, treat that as evidence about rarity, not proof of robustness.

## Result
- Real-data out-of-sample run completed on:
- `backtest/output/task0213_shock_16d_20260322_160301`
- Shock-window summary:
- trades `1`
- net profit `-8.262594806374883`
- profit factor `0.0`
- max drawdown `0.24635781646367189%`
- blueprint accepted rows `1`
- The only accepted trade was not from the reopened `WAIT_H4_RANGE` contract.
- It came from:
- `2026-03-10T10:00:00+00:00`
- `ITEE entry_reason = TREND_ALIGNED`
- `Bullish_Trend`
- `Avandra status = CONDITIONAL`
- `killzone = LONDON`
- The trade entered at `2026-03-10T10:15:00+00:00` and stopped out on the same bar with realized RR about `-0.985`.
- The `WAIT_H4_RANGE` contract stayed narrow and clean out of sample:
- accepted `WAIT_H4_RANGE` rows: `0`
- executable `WAIT_H4_RANGE + SET-READY + SELL` rows surviving the explicit gate: `0`
- explicit `WAIT_H4_RANGE_NON_ASIA_KILLZONE` rejects: `12`
- All `12` explicit rejects belong to one cleanly blocked cluster:
- `2026-03-05 12:00 .. 14:45 UTC`
- side `SELL`
- phase `Weakening`
- `Avandra status = SET-READY`
- `killzone = LONDON`
- `ghost_coherence_failed = false`
- The reusable candidate audit on the new run found no surviving `WAIT_H4_RANGE` execution candidates after the explicit gate:
- `backtest/output/task0213_shock_16d_20260322_160301/wait_h4_range_candidate_audit.md`
- Result: `Candidate rows found: 0`
- This means the reopened `ASIA`-only contract did not leak into the shock window, but it also did not produce any new positive evidence there.

## Validation Result
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-02-28 --end 2026-03-15 --window-id TASK0213_SHOCK_16D --label TASK0213_SHOCK_16D --run-id task0213_shock_16d_20260322_160301 --skip-post-backtest --log-level INFO`
- Result: passed; wrote `backtest/output/task0213_shock_16d_20260322_160301`
- `python tools/wait_h4_range_candidate_audit.py --run-dir backtest/output/task0213_shock_16d_20260322_160301 --symbol USDJPY`
- Result: passed; wrote `backtest/output/task0213_shock_16d_20260322_160301/wait_h4_range_candidate_audit.md`
- Direct audit checks on `blueprint_candle_audit.csv` and `backtest_trades.csv`
- Result: passed; confirmed `WAIT_H4_RANGE_NON_ASIA_KILLZONE = 12`, `accepted WAIT_H4_RANGE = 0`, and the lone executed trade came from `TREND_ALIGNED`

## Risks / Limitations
- The contract remains data-light: this run adds only negative evidence for expansion, not positive robustness proof.
- The shock window proves the `ASIA` gate does not leak into `LONDON`, but it does not tell us whether the same contract repeats cleanly on another `ASIA` occurrence.
- The next safe slice should stay on USDJPY and search a broader real-data window for additional `WAIT_H4_RANGE + ASIA` occurrences before moving to the next symbol.
