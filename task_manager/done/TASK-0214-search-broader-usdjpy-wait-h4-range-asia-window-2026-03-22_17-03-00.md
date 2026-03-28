# Task Record

- ID: TASK-0214
- Title: Search broader USDJPY window for WAIT_H4_RANGE ASIA occurrences
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0211, TASK-0213]
- Created At: 2026-03-22 17:03:00
- Updated At: 2026-03-22 17:16:52

## Summary
- Run one broader real-data USDJPY scan with the isolated calibration profile to measure whether the reopened `WAIT_H4_RANGE` `ASIA` contract appears again outside the already audited month and shock window.

## Context
- `TASK-0211` reopened a narrow `WAIT_H4_RANGE` `ASIA` path and `TASK-0212` proved its collapse is governed by the intended dedup contract.
- `TASK-0213` confirmed the same contract stays clean on the fixed `SHOCK_16D` window, but it produced no new positive evidence.
- The next smallest safe slice under `TASK-0165` is to widen the historical window on `USDJPY` before considering another symbol or another contract change.

## Scope
- In scope:
- run one read-only backtest on the full currently available `USDJPY` historical range with `config/profiles/usdjpy_single_symbol_calibration.yaml`
- inspect whether additional `WAIT_H4_RANGE + ASIA` candidate or accepted rows appear
- classify any surviving candidates with the existing audit tools and record the result
- Out of scope:
- changing runtime or strategy code
- broadening the `WAIT_H4_RANGE` contract
- moving to another symbol

## Constraints
- Keep runtime and backtest behavior unchanged.
- Do not modify unrelated dirty files such as `.obsidian/workspace.json`, `docs/trade_execution_audit_summary.md`, and the untracked Persian note in the repo root.
- Use real historical data only.

## Assumptions
- The available `USDJPY` history in `data_history` is sufficient to produce at least a broader rarity estimate even if new `ASIA` occurrences remain scarce.
- Existing audit tooling is enough for this slice; no new instrumentation should be added unless the scan uncovers a blocker.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- run a real-data backtest on the full available `USDJPY` history with the isolated calibration profile
- inspect `backtest_report.json` and `blueprint_candle_audit.csv` for `WAIT_H4_RANGE` acceptance/rejection behavior
- run `tools/wait_h4_range_candidate_audit.py` on the new run directory
- Before/after comparison required: yes
- If yes, compare:
- the broader-window run against the `TASK-0211` pre-war month and `TASK-0213` shock-window findings
- Tests or commands to run:
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2025-11-17 --end 2026-03-12 --window-id TASK0214_FULL_HISTORY --label TASK0214_FULL_HISTORY --run-id <new-run-id> --skip-post-backtest --log-level INFO`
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
- `backtest/output/task0214_full_history_<timestamp>`
- `backtest/output/task0214_full_history_<timestamp>/wait_h4_range_candidate_audit.md`
- Files that must remain unchanged:
- `core/strategy_blueprint/runtime_bridge.py`
- `backtest/run_backtest.py`
- `.obsidian/workspace.json`
- `docs/trade_execution_audit_summary.md`

## Risks / Regression Watch
- Possible failure modes:
- the wider run may still produce almost no `WAIT_H4_RANGE + ASIA` evidence
- a long run may expose older data gaps or report-shape inconsistencies not seen in the shorter windows
- Sensitive logic that needs extra review:
- `WAIT_H4_RANGE` explicit gate behavior relative to killzone and Ghost coherence on earlier data
- interpretation of candidate rarity versus contract invalidity
- Rollback or containment note:
- this slice is validation-only; rollback only means discarding the generated run directory if later analysis proves it unhelpful

## Execution Notes
- Suggested implementation path:
- run the broad historical scan first
- inspect high-level reason counts and any `WAIT_H4_RANGE` rows
- if candidate rows survive, classify them with the existing audit tool and summarize whether they are clean, blocked, or absent
- Code areas to inspect first:
- `tools/wait_h4_range_candidate_audit.py`
- `backtest/output/*/backtest_report.json`
- `backtest/output/*/blueprint_candle_audit.csv`
- Important references:
- `task_manager/done/TASK-0211-enable-asia-only-wait-h4-range-contract-2026-03-22_14-06-33.md`
- `task_manager/done/TASK-0213-run-shock-window-confirmation-for-wait-h4-range-asia-2026-03-22_16-03-01.md`

## Handoff Notes
- If the scan still finds only sparse evidence, the next executor should prefer another read-only confirmation slice over widening the runtime contract.

## Result
- Real-data broad scan completed on:
- `backtest/output/task0214_full_history_20260322_170300`
- Full-window run summary:
- data range `2025-11-17` to `2026-03-12`
- total trades `12`
- net profit `-63.11902966315979`
- profit factor `0.5258586097013428`
- max drawdown stayed limited relative to the earlier isolated-risk month, but the broader run still remains net negative
- The reopened `WAIT_H4_RANGE` path is no longer a one-off occurrence:
- total `USDJPY` rows with `ITEE entry_reason = WAIT_H4_RANGE`: `1404`
- rows ending in explicit `WAIT_H4_RANGE` rejection: `1316`
- explicit `WAIT_H4_RANGE_GHOST_COHERENCE_FAILED`: `32`
- explicit `WAIT_H4_RANGE_NON_ASIA_KILLZONE`: `18`
- accepted `WAIT_H4_RANGE` rows: `38`
- Accepted rows are concentrated in `ASIA` only and collapse into just `5` unique rearm keys:
- `2025-11-27` `ASIA` `SELL`: `16` accepted rows, `2` unique rearm keys
- `2025-11-28` `ASIA` `SELL`: `3` accepted rows, `1` unique rearm key
- `2025-11-28` `ASIA` `BUY`: `16` accepted rows, `1` unique rearm key
- `2026-01-21` `ASIA` `SELL`: `3` accepted rows, `1` unique rearm key
- Matching accepted rows back to executed trades shows only `5` real executions from those `5` keys:
- `2025-11-27 16:00` sell -> `EDGE_INVALID_AFTER_TIME`, `+6.378834`
- `2025-11-27 16:30` sell -> `EDGE_INVALID_AFTER_TIME`, `+7.566616`
- `2025-11-28 02:00` sell -> `stop_loss`, `-33.559578`
- `2025-11-28 15:00` buy -> `stop_loss`, `-32.918552`
- `2026-01-21 08:30` sell -> `take_profit`, `+35.784314`
- Net result of all executed `WAIT_H4_RANGE` trades in the broad run:
- wins `3`
- losses `2`
- net PnL `-16.748366`
- The candidate-geometry audit on surviving `SET-READY SELL` rows found a real semantic split inside `ASIA`:
- `2025-11-26 ASIA`: `5` candidate rows, all `TP1_BEFORE_SL` after delayed entry touch, but all lose under immediate `signal_bar_close` market-style evaluation
- `2025-11-27 ASIA`: `8` candidate rows, mostly market-valid RR yet all resolve `SL_BEFORE_TP1` after the first execution touch, with one row already invalid at signal close
- This means the reopened `WAIT_H4_RANGE` path now has broader evidence of recurrence, but it is still not homogeneous or reliably profitable.
- The next safe slice under `TASK-0165` should stay read-only and focus on the `2025-11-27` and `2025-11-28` `ASIA` clusters:
- explain why repeated accepted `ASIA` signals collapse into two small time-managed sells, two full stop-outs, and one clean winner across five keys
- decide whether the problem is still entry semantic quality, or the downstream management path for this family

## Validation Result
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2025-11-17 --end 2026-03-12 --window-id TASK0214_FULL_HISTORY --label TASK0214_FULL_HISTORY --run-id task0214_full_history_20260322_170300 --skip-post-backtest --log-level INFO`
- Result: passed; wrote `backtest/output/task0214_full_history_20260322_170300`
- `python tools/wait_h4_range_candidate_audit.py --run-dir backtest/output/task0214_full_history_20260322_170300 --symbol USDJPY`
- Result: passed; wrote `backtest/output/task0214_full_history_20260322_170300/wait_h4_range_candidate_audit.md`
- Direct audit checks on `blueprint_candle_audit.csv`, `backtest_trades.csv`, and `management_events.csv`
- Result: passed; confirmed `38` accepted `WAIT_H4_RANGE` rows collapse into `5` unique rearm keys and `5` executed trades, with only `ASIA` acceptance and explicit dedup on the repeated rows

## Risks / Limitations
- The broader run adds recurrence evidence, but the accepted path is still sparse at the execution-key level: `5` keys across almost four months.
- The most recent reopened winner on `2026-01-21` is still not enough to outweigh the losing `2025-11-28` sell and buy keys.
- The `2025-11-26` cluster shows delayed-entry-touch cleanliness that does not survive immediate market-entry semantics, so blindly broadening the family would likely reopen invalid or low-quality paths.
