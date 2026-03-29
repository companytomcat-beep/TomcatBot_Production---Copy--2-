# Task Record

- ID: TASK-0253
- Title: Trace logical USDJPY windows to module misses
- Status: done
- Priority: critical
- Dependencies: [TASK-0251, TASK-0252]
- Created At: 2026-03-28 10:09:41
- Updated At: 2026-03-28 10:09:41

## Summary
- Map the estimated logical trade windows inside the raw monthly USDJPY opportunity clusters to what the four modules and the coordinator actually emitted.

## Context
- The user wants to know why roughly twenty logical monthly trade windows were not converted into actual trades.
- The next step is to inspect each logical window and identify whether the failure happened at regime reading, setup detection, stop-loss validation, target projection, or final execution.

## Scope
- In scope:
- derive the logical monthly trade windows from raw data
- overlay accepted rows and execution on those windows
- classify the dominant miss reason for each window
- summarize which module is the main bottleneck on each major cluster
- Out of scope:
- code changes unless a fresh hard bug is proven

## Constraints
- Analytical task unless a new confirmed bug appears.

## Assumptions
- The one-month USDJPY window is `2026-01-28` to `2026-02-27`.
- Logical trade windows follow the thresholding method documented in TASK-0252.

## Done Criteria
- [x] Logical monthly trade windows are counted and grouped.
- [x] Each window is mapped to robot visibility and execution outcome.
- [x] The dominant miss module or miss path is summarized.

## Validation
- Required checks:
- raw `USDJPY_M15.csv` analysis
- overlay with `blueprint_candle_audit.csv`
- overlay with executed trades
- Before/after comparison required: no
- Tests or commands to run:
- inline analytical scripts only
- Behavior that must remain unchanged:
- no code or config changes

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- Files expected to be created:
- none
- Files that must remain unchanged:
- code files

## Risks / Regression Watch
- Possible failure modes:
- overcounting tiny internal pushes as tradable windows
- mixing setup-ready visibility with true execution
- Sensitive logic that needs extra review:
- mapping rejection reasons back to modules
- Rollback or containment note:
- analytical task only

## Execution Notes
- Important references:
- `backtest/output/task0246b_v2_active_fast_prewar_1m_entryindexfix/raw_data/USDJPY_M15.csv`
- `backtest/output/task0245_v2_active_smoke_prewar_1m_wallstalefix/blueprint_candle_audit.csv`
- `backtest/output/task0246b_v2_active_fast_prewar_1m_entryindexfix/backtest_trades.csv`

## Final Report
- Outcome summary:
- About `20` logical trade windows were extracted inside the five largest raw monthly USDJPY opportunity clusters.
- The robot produced accepted blueprint rows inside only `1` of those `20` windows, and even that single visible window was in the wrong direction versus the raw market leg.
- So the current system is not merely undertrading; it is effectively failing to align with the dominant raw opportunity flow.

- Main findings:
- Visibility and execution:
- logical windows: `20`
- windows with any accepted blueprint row: `1`
- windows with a real executed trade: `1`
- windows seen in the correct raw direction: `0`
- This means:
- raw-window visibility: `5%`
- raw-window execution: `5%`
- correct-direction visibility: `0%`

- Dominant miss path by module:
- `ITEE`: `14` windows
- `Avandra`: `5` windows
- `Wall Hunter`: `1` window
- `Ghost`: `0` windows at this stage

- Dominant reasons by module family:
- `ITEE` family:
- `ITEE_UNCERTAIN`
- `D1_RANGE`
- `WAIT_H4_RANGE`
- `WAIT_H1_BEARISH_FLIP`
- `Avandra` family:
- `NO_TRIGGER`
- `SWEEP_DIRECTION_CONFLICT_WITH_H4_ZONE`
- `Wall Hunter` family:
- `WALL_PATH_SIDE_CONFLICT`

- Per-window summary:
- `2026-01-29 17:45 -> 2026-01-30 07:30`, raw `UP`, amplitude `1.321`, duration `13.75h`
- accepted `0`, executed `0`, dominant blocker `ITEE_UNCERTAIN`
- `2026-01-30 14:00 -> 2026-01-30 17:30`, raw `UP`, amplitude `0.961`, duration `3.5h`
- accepted `0`, executed `0`, dominant blocker `NO_TRIGGER`
- `2026-01-30 18:00 -> 2026-02-02 00:15`, raw `UP`, amplitude `1.158`, duration `6.25h`
- accepted `0`, executed `0`, dominant blocker `WAIT_H4_RANGE`
- `2026-02-02 08:45 -> 2026-02-02 21:30`, raw `UP`, amplitude `1.232`, duration `12.75h`
- accepted `0`, executed `0`, dominant blocker `WAIT_H1_BEARISH_FLIP`
- `2026-02-03 06:30 -> 2026-02-03 16:00`, raw `UP`, amplitude `0.778`, duration `9.5h`
- accepted `0`, executed `0`, dominant blocker `ITEE_UNCERTAIN`
- `2026-02-03 19:15 -> 2026-02-04 13:15`, raw `UP`, amplitude `1.332`, duration `18h`
- accepted `0`, executed `0`, dominant blocker `ITEE_UNCERTAIN`
- `2026-02-04 17:00 -> 2026-02-05 12:00`, raw `UP`, amplitude `0.989`, duration `19h`
- accepted `0`, executed `0`, dominant blocker `ITEE_UNCERTAIN`
- `2026-02-06 03:30 -> 2026-02-09 00:00`, raw `UP`, amplitude `1.024`, duration `20.5h`
- accepted `6`, executed `1`, but all accepted rows were `SELL`, not `BUY`
- dominant blocker on the rest of the window `WAIT_H1_BEARISH_FLIP`
- this is the key proof that the robot saw a window and still aligned against the raw move
- `2026-02-09 02:00 -> 2026-02-09 03:30`, raw `DOWN`, amplitude `1.075`, duration `1.5h`
- accepted `0`, executed `0`, dominant blocker `NO_TRIGGER`
- `2026-02-09 10:30 -> 2026-02-09 16:30`, raw `DOWN`, amplitude `1.259`, duration `6h`
- accepted `0`, executed `0`, dominant blocker `WALL_PATH_SIDE_CONFLICT`
- `2026-02-10 02:30 -> 2026-02-10 07:15`, raw `DOWN`, amplitude `1.204`, duration `4.75h`
- accepted `0`, executed `0`, dominant blocker `D1_RANGE`
- `2026-02-10 10:00 -> 2026-02-10 18:15`, raw `DOWN`, amplitude `1.581`, duration `8.25h`
- accepted `0`, executed `0`, dominant blocker `NO_TRIGGER`
- `2026-02-17 11:00 -> 2026-02-17 17:45`, raw `UP`, amplitude `1.115`, duration `6.75h`
- accepted `0`, executed `0`, dominant blocker `ITEE_UNCERTAIN`
- `2026-02-18 02:45 -> 2026-02-18 21:00`, raw `UP`, amplitude `1.735`, duration `18.25h`
- accepted `0`, executed `0`, dominant blocker `ITEE_UNCERTAIN`
- `2026-02-18 21:00 -> 2026-02-19 08:00`, raw `UP`, amplitude `0.965`, duration `11h`
- accepted `0`, executed `0`, dominant blocker `NO_TRIGGER`
- `2026-02-19 14:00 -> 2026-02-19 16:30`, raw `UP`, amplitude `0.738`, duration `2.5h`
- accepted `0`, executed `0`, dominant blocker `D1_RANGE`
- `2026-02-23 03:00 -> 2026-02-23 14:30`, raw `UP`, amplitude `1.028`, duration `11.5h`
- accepted `0`, executed `0`, dominant blocker `D1_RANGE`
- `2026-02-23 19:00 -> 2026-02-24 09:00`, raw `UP`, amplitude `1.603`, duration `14h`
- accepted `0`, executed `0`, dominant blocker `D1_RANGE`
- `2026-02-24 09:00 -> 2026-02-24 10:15`, raw `UP`, amplitude `1.333`, duration `1.25h`
- accepted `0`, executed `0`, dominant blocker `D1_RANGE`
- `2026-02-11 17:45 -> 2026-02-11 19:30`, raw `DOWN`, amplitude `1.134`, duration `1.75h`
- accepted `0`, executed `0`, dominant blocker `NO_TRIGGER`

- Validation result:
- Logical windows were derived from raw `M15` candles using the same method documented in TASK-0252.
- Visibility was overlaid from `blueprint_candle_audit.csv`.
- Execution was overlaid from `backtest_trades.csv`.
- No code changes were made.

- Changed files:
- `task_manager/index.md`
- `task_manager/done/TASK-0253-trace-logical-usdjpy-windows-to-module-misses-2026-03-28_10-09-41.md`

- Follow-up or blocker:
- The next correct step is to open the worst raw windows in this order:
- `2026-02-23 19:00 -> 2026-02-24 09:00` because it is a large `UP` window blocked by `D1_RANGE`
- `2026-02-18 02:45 -> 2026-02-18 21:00` because it is a large `UP` window blocked by `ITEE_UNCERTAIN`
- `2026-02-10 10:00 -> 2026-02-10 18:15` because it is a large `DOWN` window blocked by `NO_TRIGGER`
