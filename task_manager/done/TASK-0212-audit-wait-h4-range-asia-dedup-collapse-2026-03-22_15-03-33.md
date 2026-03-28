# Task Record

- ID: TASK-0212
- Title: Audit WAIT_H4_RANGE ASIA dedup collapse
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0211]
- Created At: 2026-03-22 15:03:33
- Updated At: 2026-03-22 15:03:33

## Summary
- Verify whether the three accepted `WAIT_H4_RANGE` `ASIA` rows from `TASK-0211` are collapsing to one trade by the intended dedup contract or by an unintended downstream leak.

## Context
- `TASK-0211` reopened a narrow non-`D1_RANGE` path on the isolated USDJPY month and produced:
- `3` accepted `WAIT_H4_RANGE` rows on `2026-01-21 ASIA`
- `1` executed trade
- `2` accepted-but-unexecuted rows
- Before any broader reopening or out-of-sample expansion, the automation needed to prove that the remaining collapse is intentional duplicate control, not a hidden contract bug.

## Scope
- In scope:
- run a focused read-only dedup audit on the `2026-01-21 08:30 .. 09:00 UTC` `USDJPY` sell cluster from `TASK-0211`
- confirm effective dedup key, setup-family key, and direct downstream block events
- write the focused audit report into the run directory and record the result under `TASK-0165`
- Out of scope:
- changing runtime behavior
- widening the `WAIT_H4_RANGE` contract
- rerunning broader out-of-sample windows

## Constraints
- Keep strategy and backtest code unchanged.
- Do not modify unrelated dirty files such as `.obsidian/workspace.json` and `docs/trade_execution_audit_summary.md`.
- Use only the existing real-data output from `backtest/output/task0211_prewar_1m_20260322_140939`.

## Assumptions
- `tools/blueprint_rearm_audit.py` is already sufficiently capable of linking accepted rows to direct dedup block events without adding new instrumentation.
- Exact event-key matches in `management_events.csv` are strong enough to confirm intended dedup behavior for this narrow slice.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- generate a focused `blueprint_rearm_audit` report for the `2026-01-21 ASIA` cluster
- directly inspect dedup block events in `management_events.csv`
- Before/after comparison required: no
- Tests or commands to run:
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0211_prewar_1m_20260322_140939 --symbol USDJPY --timeframe M15 --start 2026-01-21T08:30:00+00:00 --end 2026-01-21T09:00:00+00:00 --direction SELL --output backtest/output/task0211_prewar_1m_20260322_140939/blueprint_rearm_wait_h4_range_asia.md`
- direct event check on `backtest/output/task0211_prewar_1m_20260322_140939/management_events.csv`
- Behavior that must remain unchanged:
- `core/strategy_blueprint/runtime_bridge.py`
- `backtest/run_backtest.py`

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- this task file
- Files expected to be created:
- `backtest/output/task0211_prewar_1m_20260322_140939/blueprint_rearm_wait_h4_range_asia.md`
- Files that must remain unchanged:
- `core/strategy_blueprint/runtime_bridge.py`
- `backtest/run_backtest.py`
- `.obsidian/workspace.json`
- `docs/trade_execution_audit_summary.md`

## Risks / Regression Watch
- Possible failure modes:
- the one-key collapse could be correct on this cluster yet still be too aggressive on future `WAIT_H4_RANGE` families
- a clean dedup result on one month does not prove the reopened path is robust out of sample
- Sensitive logic that needs extra review:
- precedence of explicit `rearm_key` over `signal_id`
- relationship between signal-layer dedup and later same-family open-position blocking
- Rollback or containment note:
- this slice is read-only; rollback only means discarding the generated report if later analysis finds it unhelpful

## Execution Notes
- Suggested implementation path:
- generate a focused rearm report on the accepted `ASIA` trio
- cross-check the same window against raw dedup block events
- record whether the two unexecuted rows are explained directly by `COOLDOWN_ACTIVE`
- Code areas to inspect first:
- `tools/blueprint_rearm_audit.py`
- `core/signal_dedup.py`
- `backtest/output/task0211_prewar_1m_20260322_140939/management_events.csv`
- Important references:
- `backtest/output/task0211_prewar_1m_20260322_140939/blueprint_candle_audit.csv`
- `backtest/output/task0211_prewar_1m_20260322_140939/backtest_report.json`

## Handoff Notes
- If a later executor expands `WAIT_H4_RANGE`, this report should be treated as proof only for the `2026-01-21 ASIA` cluster, not for the whole family.

## Result
- Generated focused audit report:
- `backtest/output/task0211_prewar_1m_20260322_140939/blueprint_rearm_wait_h4_range_asia.md`
- The three accepted `WAIT_H4_RANGE` `ASIA` rows all carry the same explicit keys:
- effective dedup key `REARM|USDJPY|SELL|BLUEPRINT|M15|OB_FVG|158.039000|158.057000|PREMIUM|ASIA|WAIT_H4_RANGE|CONFLICT`
- setup-family key `USDJPY|SELL|BLUEPRINT|M15|OB_FVG|158.039000|158.057000|PREMIUM|ASIA|WAIT_H4_RANGE|CONFLICT`
- Focused window result:
- accepted rows `3`
- executed trades `1`
- accepted-but-unexecuted rows `2`
- unique effective dedup keys `1 / 3`
- unique setup-family keys `1 / 3`
- Both unexecuted rows link directly to explicit downstream dedup events:
- `2026-01-21T08:45:00+00:00` -> `SIGNAL_DEDUP_BLOCK / COOLDOWN_ACTIVE / cooldown=11`
- `2026-01-21T09:00:00+00:00` -> `SIGNAL_DEDUP_BLOCK / COOLDOWN_ACTIVE / cooldown=10`
- No max-open saturation or hidden downstream blocker was needed to explain the collapse.
- The single executed trade kept the reopened path technically clean:
- entered `2026-01-21T08:45:00+00:00`
- exited `take_profit` at `2026-01-21T09:45:00+00:00`
- realized RR `1.107`
- This means the newly reopened `WAIT_H4_RANGE` `ASIA` path is currently collapsing exactly as intended by explicit dedup, not by a fresh semantic leak.

## Validation Result
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0211_prewar_1m_20260322_140939 --symbol USDJPY --timeframe M15 --start 2026-01-21T08:30:00+00:00 --end 2026-01-21T09:00:00+00:00 --direction SELL --output backtest/output/task0211_prewar_1m_20260322_140939/blueprint_rearm_wait_h4_range_asia.md`
- Result: passed; wrote `backtest/output/task0211_prewar_1m_20260322_140939/blueprint_rearm_wait_h4_range_asia.md`
- direct event check on `management_events.csv`
- Result: passed; found exactly `2` `SIGNAL_DEDUP_BLOCK` rows with exact matching `REARM|...|WAIT_H4_RANGE|CONFLICT` key and cooldowns `11` and `10`

## Risks / Limitations
- Evidence is still very narrow: one symbol, one month, one accepted family, one executed winner.
- This slice proves dedup correctness for the reopened `ASIA` trio only; it does not yet prove that the path deserves broader expansion or production trust.
