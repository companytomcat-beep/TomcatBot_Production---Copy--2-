- ID: TASK-0164
- Title: Run pre-war baseline audit and dissect zero-candidate days
- Status: done
- Priority: critical
- Dependencies: [TASK-0163, TASK-0159]
- Created At: 2026-03-16 14:39:15
- Updated At: 2026-03-16 14:45:06

## Summary
- Run the fixed one-month pre-war USDJPY baseline again with the new per-candle audit file and dissect the volatile days that previously produced no usable candidates.

## Context
- Phase one of the quality-recovery plan is now complete: every candle can expose module snapshots and final decision data.
- The next plan step is to inspect suspicious volatile days that were previously observed with no candidate flow.
- The current target days are `2026-02-09` and `2026-02-11`.

## Scope
- In scope:
- run the fixed one-month pre-war USDJPY window with per-candle audit enabled
- inspect `2026-02-09` and `2026-02-11`
- quantify whether those days truly had zero detected setups or were blocked later
- identify the dominant module/orchestrator reasons on those days
- Out of scope:
- changing strategy logic
- tuning thresholds

## Constraints
- Use the fixed pre-war one-month window already chosen for this project.
- Do not relax filters or modify execution logic in this task.

## Assumptions
- The new audit file is detailed enough to isolate why volatile days did not become trades.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- one-month pre-war backtest with candle audit output
- direct inspection of `blueprint_candle_audit.csv` for the two target days
- Before/after comparison required: yes
- If yes, compare:
- previous suspicion of zero-candidate volatile days versus actual per-candle decision flow
- Tests or commands to run:
- `python backtest/run_backtest.py --symbols USDJPY --start 2026-01-28 --end 2026-02-27 ...`
- Behavior that must remain unchanged:
- trading logic

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- Files expected to be created:
- this task file
- a new backtest output directory with `blueprint_candle_audit.csv`

## Risks / Regression Watch
- Possible failure modes:
- one-month run may still be slow
- audit file may reveal that the issue is upstream of the previously suspected days
- Sensitive logic that needs extra review:
- per-day opportunity counting versus per-candle detected setups

## Execution Notes
- Suggested implementation path:
- rerun the one-month pre-war USDJPY baseline
- filter audit rows for `2026-02-09` and `2026-02-11`
- summarize dominant states, reasons, and module outputs

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Result
- The fixed one-month pre-war USDJPY baseline was rerun with the new per-candle audit file.
- The previous suspicion about `2026-02-09` and `2026-02-11` was corrected:
- those days were not zero-candidate days
- each day produced `96` audited candle decisions
- each day produced `0` accepted signals
- Day `2026-02-09` is mainly blocked by ITEE entry gating:
- final reasons: `D1_RANGE` = `83`, `STATE_NOT_EXECUTE_READY` = `13`
- ITEE entry-ready false on `84/96` rows
- market range was `1.49x` the window average daily range
- Day `2026-02-11` is mainly blocked inside Avandra/runtime readiness:
- final reasons: `STATE_NOT_EXECUTE_READY` = `72`, `D1_RANGE` = `24`
- Avandra flag reasons dominated by `SWEEP_DIRECTION_CONFLICT_WITH_H4_ZONE` and `NO_TRIGGER`
- market range was `1.46x` the window average daily range
- The one-month run confirms the broader monthly pattern:
- `109` accepted blueprint signals
- `20` executed trades
- `profit_factor = 0.6077`
- `net_profit = -107.2645`

## Validation Result
- One-month rerun:
- `python backtest/run_backtest.py --symbols USDJPY --start 2026-01-28 --end 2026-02-27 --run-id task0164_prewar_1m_audit_20260316_1440 --runtime-profile --skip-post-backtest --log-level WARNING`
- Result:
- run completed successfully
- new audit file emitted: `backtest/output/task0164_prewar_1m_audit_20260316_1440/blueprint_candle_audit.csv`
- total trades: `20`
- backtest wall time: about `150.5s`
- Key inspection outputs:
- `2026-02-09`: `96` rows, `0` accepted, dominant final reason `D1_RANGE`
- `2026-02-11`: `96` rows, `0` accepted, dominant final reason `STATE_NOT_EXECUTE_READY`
- Whole-month top final reasons:
- `D1_RANGE = 908`
- `STATE_NOT_EXECUTE_READY = 787`
- `WAIT_H4_RANGE = 260`
- `WAIT_H1_BEARISH_FLIP = 144`
- `SIGNAL_ACCEPTED = 109`

## Changed Files
- `task_manager/index.md`

## Follow-up
- Next task should audit the code path behind:
- ITEE `D1_RANGE` dominance
- Avandra `SWEEP_DIRECTION_CONFLICT_WITH_H4_ZONE`
- Avandra `NO_TRIGGER`
