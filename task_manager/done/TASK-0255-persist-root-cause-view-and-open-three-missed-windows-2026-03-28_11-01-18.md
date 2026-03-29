# Task Record

- ID: TASK-0255
- Title: Persist root-cause view and open three missed windows
- Status: done
- Priority: critical
- Dependencies: [TASK-0254]
- Created At: 2026-03-28 11:01:18
- Updated At: 2026-03-28 11:01:18

## Summary
- Persist the ranked root-cause view and begin the next step: candle-by-candle audit of three real missed USDJPY windows.

## Context
- The root-cause ranking must be kept as the working frame.
- The next highest-value action is to inspect one `ITEE_UNCERTAIN` window, one `D1_RANGE` window, and one `NO_TRIGGER` window in detail.

## Scope
- In scope:
- register the root-cause view as the current working frame
- open three missed windows and inspect module outputs inside each
- summarize the first concrete findings
- Out of scope:
- code changes unless a new hard bug is proven

## Constraints
- Analytical task unless a new confirmed defect appears.

## Assumptions
- Candidate windows:
- `2026-02-18 02:45 -> 2026-02-18 21:00` (`ITEE_UNCERTAIN`)
- `2026-02-23 19:00 -> 2026-02-24 09:00` (`D1_RANGE`)
- `2026-02-10 10:00 -> 2026-02-10 18:15` (`NO_TRIGGER`)

## Done Criteria
- [x] The root-cause frame is persisted in the task log.
- [x] The three windows are inspected with module-level detail.
- [x] Initial concrete failure points are recorded.

## Validation
- Required checks:
- artifact inspection only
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
- reading too much into one candle without checking the whole window
- Sensitive logic that needs extra review:
- JSON snapshots inside `blueprint_candle_audit.csv`
- Rollback or containment note:
- analytical task only

## Execution Notes
- Important references:
- `task_manager/done/TASK-0254-rank-root-cause-hypotheses-for-usdjpy-collapse-2026-03-28_10-44-27.md`
- `backtest/output/task0245_v2_active_smoke_prewar_1m_wallstalefix/blueprint_candle_audit.csv`

## Final Report
- Outcome summary:
- The ranked root-cause view was persisted and three real missed windows were opened candle-by-candle.
- Two concrete failure patterns emerged:
- stale or inverted bearish context on strong raw `UP` windows
- side mismatch inside `Avandra` on a strong raw `DOWN` window

- Main findings:
- Window 1: `2026-02-18 02:45 -> 2026-02-18 21:00` (`ITEE_UNCERTAIN`, raw `UP`)
- rows inspected: `74`
- final reasons:
- `ITEE_UNCERTAIN = 53`
- `D1_RANGE = 21`
- `ITEE` view:
- `itee_combined_bias = CHOPPY_WAIT` on all `74` rows
- phase was `Near Exhaustion` or `Weakening`
- `Avandra` view:
- `SET-READY = 22`
- side mostly `SELL`
- `H4 zone = PREMIUM`
- `Wall Hunter` view:
- mostly `FALLBACK_TO_HIGHEST_SCORE_POOL`
- sometimes `BEARISH_CONTINUATION_TO_SELL_SIDE_LIQUIDITY`
- concrete reading:
- raw market was pushing strongly upward
- but the stack was still leaning bearish or waiting
- this is a strong sign of stale or wrong higher-timeframe directional context

- Window 2: `2026-02-23 19:00 -> 2026-02-24 09:00` (`D1_RANGE`, raw `UP`)
- rows inspected: `57`
- final reasons:
- `D1_RANGE = 41`
- `ITEE_UNCERTAIN = 16`
- `ITEE` view:
- `CHOPPY_WAIT` on all `57` rows
- phase mostly `Weakening`
- `Avandra` view:
- `OBSERVATION` on all `57` rows
- side mostly `NONE`
- `Wall Hunter` view:
- mostly `BEARISH_CONTINUATION_TO_SELL_SIDE_LIQUIDITY`
- concrete reading:
- again the raw move was upward
- but both `ITEE` and `Wall Hunter` were stuck in a bearish/range frame
- this is not a random miss; it repeats the same directional lag pattern from the first window

- Window 3: `2026-02-10 10:00 -> 2026-02-10 18:15` (`NO_TRIGGER`, raw `DOWN`)
- rows inspected: `34`
- final reasons:
- `NO_TRIGGER = 34`
- `ITEE` view:
- `RANGE_BEARISH_PROBE` on all `34` rows
- phase `Weakening`
- `Wall Hunter` view:
- `BEARISH_CONTINUATION_TO_SELL_SIDE_LIQUIDITY` on all `34` rows
- `Avandra` view:
- `OBSERVATION` on all `34` rows
- side was `BUY` on all `34` rows
- `H4 zone = DISCOUNT` on all `34` rows
- concrete reading:
- here `ITEE` and `Wall Hunter` agreed on a bearish market
- but `Avandra` kept looking for `BUY` and therefore never triggered
- this is a cleaner coordinator/module-side mismatch than the first two windows

- Synthesis:
- Failure mode A:
- on strong raw `UP` windows, `ITEE` and often `Wall Hunter` remain trapped in bearish or waiting context
- Failure mode B:
- on at least one strong raw `DOWN` window, `Avandra` points the opposite way and never triggers
- This means the collapse is not coming from one tiny bug.
- It is coming from at least two distinct semantic mismatches in the active decision stack.

- Validation result:
- Analysis was performed directly on:
- `backtest/output/task0245_v2_active_smoke_prewar_1m_wallstalefix/blueprint_candle_audit.csv`
- No code changes were made.

- Changed files:
- `task_manager/index.md`
- `task_manager/done/TASK-0255-persist-root-cause-view-and-open-three-missed-windows-2026-03-28_11-01-18.md`

- Follow-up or blocker:
- The next correct move is now narrower and sharper:
- reopen `ITEE` directional semantics on the two raw `UP` windows
- reopen `Avandra` side-selection semantics on the raw `DOWN` window
