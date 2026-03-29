# Task Record

- ID: TASK-0251
- Title: Audit raw USDJPY opportunity count versus bot coverage
- Status: done
- Priority: critical
- Dependencies: [TASK-0245, TASK-0246, TASK-0248, TASK-0249]
- Created At: 2026-03-28 09:26:53
- Updated At: 2026-03-28 09:26:53

## Summary
- Recount the real monthly USDJPY opportunity clusters directly from raw data and compare them with what the robot actually saw and traded.

## Context
- The previous “10 raw clusters” statement was too blunt and mixed cluster definitions.
- The user wants a raw-market-first answer: how many strong moves the month actually offered, then why the robot failed to convert them into trades.

## Scope
- In scope:
- count raw directional opportunity clusters on the one-month prewar USDJPY window
- provide a transparent threshold and sensitivity band
- compare raw clusters with blueprint acceptance and execution coverage
- summarize the main rejection paths that killed real opportunities
- Out of scope:
- code changes

## Constraints
- Analytical task only.
- No strategy logic or configuration may be changed.

## Assumptions
- Analysis window is `2026-01-28 00:00:00+00:00` to `2026-02-27 23:59:59+00:00`.
- A “major raw opportunity cluster” is approximated as a directional swing leg on `M15` with a reversal threshold of `1.0` JPY.
- Sensitivity is also checked at `0.9` and `1.2` JPY to avoid overclaiming a single exact count.

## Done Criteria
- [x] Raw opportunity count is stated with a clear method.
- [x] Sensitivity band is provided.
- [x] Robot coverage versus raw opportunity count is quantified.
- [x] Main rejection causes on missed raw opportunities are summarized.

## Validation
- Required checks:
- raw `USDJPY_M15.csv` analysis
- cross-check against `blueprint_candle_audit.csv`
- Before/after comparison required: no
- Tests or commands to run:
- inline analytical scripts only
- Behavior that must remain unchanged:
- no code or config changes

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/done/TASK-0251-audit-raw-usdjpy-opportunity-count-vs-bot-coverage-2026-03-28_09-26-53.md`
- Files expected to be created:
- none
- Files that must remain unchanged:
- code files

## Risks / Regression Watch
- Possible failure modes:
- choosing an arbitrary raw-cluster threshold
- mixing accepted setup rows with actually executed trades
- Sensitive logic that needs extra review:
- interpretation of what should count as a “tradable” raw move
- Rollback or containment note:
- analytical task only

## Execution Notes
- Suggested implementation path:
- derive a coarse raw swing map from M15 data
- compare count sensitivity across nearby thresholds
- overlay blueprint audit reasons on each major swing leg
- Important references:
- `backtest/output/task0246b_v2_active_fast_prewar_1m_entryindexfix/raw_data/USDJPY_M15.csv`
- `backtest/output/task0245_v2_active_smoke_prewar_1m_wallstalefix/blueprint_candle_audit.csv`

## Handoff Notes
- This task was executed in the same chat and closed after analysis.

## Final Report
- Outcome summary:
- The earlier “10 raw clusters” wording was not precise enough.
- With a transparent raw-data swing map, the one-month `USDJPY` window contains about `15` major opportunity clusters under the primary threshold, with a sensitivity band of about `11` to `19`.
- The robot is therefore not just slightly undertrading; it is covering only a small fraction of the raw market opportunity.

- Main findings:
- Raw-data method:
- `M15` swing legs were extracted directly from raw candles.
- Primary threshold: `1.0` JPY reversal distance.
- Sensitivity band:
- `0.9` JPY -> `19` major legs
- `1.0` JPY -> `15` major legs
- `1.2` JPY -> `11` major legs
- Practical reading:
- a fair estimate for this month is about `15` major opportunity clusters
- even with a conservative allowance for non-predictable news-driven moves, `80%` coverage implies the robot should be materially engaging with about `12` of those `15`, not `1`

- Top raw opportunities under the primary threshold:
- `2026-01-29 17:45 -> 2026-02-09 01:15` up move, amplitude `4.979`
- `2026-02-09 01:15 -> 2026-02-11 08:00` down move, amplitude `4.858`
- `2026-02-17 11:00 -> 2026-02-20 11:00` up move, amplitude `2.942`
- `2026-02-23 03:00 -> 2026-02-25 13:45` up move, amplitude `2.823`
- `2026-02-11 15:30 -> 2026-02-12 05:30` down move, amplitude `2.380`

- Robot coverage against those raw opportunities:
- On the primary `15` raw legs, the audited blueprint produced accepted rows only inside `3` legs:
- `2026-01-28 21:00 -> 2026-01-29 17:45`
- `2026-01-29 17:45 -> 2026-02-09 01:15`
- `2026-02-23 03:00 -> 2026-02-25 13:45`
- In the stricter execution path, only `1` actual trade was executed.
- So raw-opportunity coverage is roughly:
- visibility level: `3 / 15 = 20%`
- execution level: `1 / 15 = 6.7%`

- Dominant reasons on missed raw opportunities:
- `ITEE_UNCERTAIN`
- `D1_RANGE`
- `NO_TRIGGER`
- Secondary blockers on specific legs:
- `WAIT_H4_RANGE`
- `WAIT_H1_BEARISH_FLIP`
- `SWEEP_DIRECTION_CONFLICT_WITH_H4_ZONE`

- Leg-by-leg examples:
- `2026-02-09 01:15 -> 2026-02-11 08:00` down move, amplitude `4.858`, accepted rows `0`
- top reasons: `NO_TRIGGER`, `D1_RANGE`, `SWEEP_DIRECTION_CONFLICT_WITH_H4_ZONE`
- `2026-02-17 11:00 -> 2026-02-20 11:00` up move, amplitude `2.942`, accepted rows `0`
- top reasons: `ITEE_UNCERTAIN`, `NO_TRIGGER`, `D1_RANGE`
- `2026-02-23 03:00 -> 2026-02-25 13:45` up move, amplitude `2.823`, accepted rows `6`
- but those rows were mostly weak/override paths, not rich strong confirmations

- Validation result:
- Raw swings were extracted from:
- `backtest/output/task0246b_v2_active_fast_prewar_1m_entryindexfix/raw_data/USDJPY_M15.csv`
- Coverage and reject reasons were overlaid from:
- `backtest/output/task0245_v2_active_smoke_prewar_1m_wallstalefix/blueprint_candle_audit.csv`
- No code changes were made.

- Changed files:
- `task_manager/index.md`
- `task_manager/done/TASK-0251-audit-raw-usdjpy-opportunity-count-vs-bot-coverage-2026-03-28_09-26-53.md`

- Follow-up or blocker:
- The next step should not start from random tuning.
- The correct next step is to open the top missed raw legs one by one and trace exactly why `ITEE`, `Avandra`, `Ghost`, and `Wall Hunter` failed to align on them.
