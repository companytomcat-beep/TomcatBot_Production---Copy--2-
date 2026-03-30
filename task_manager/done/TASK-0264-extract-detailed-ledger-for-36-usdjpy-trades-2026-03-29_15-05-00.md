- ID: TASK-0264
- Title: Extract detailed ledger for 36 USDJPY trades
- Status: done
- Priority: high
- Dependencies: [TASK-0263]
- Created At: 2026-03-29 15:05:00
- Updated At: 2026-03-29 15:22:00

## Summary
- Extract and summarize all 36 trades from the latest one-month USDJPY run with per-trade exit detail.

## Context
- After TASK-0263, the latest one-month fast replay on USDJPY produced 36 trades.
- The user asked to inspect the full trade ledger and understand how each trade won or lost and whether TP was hit.

## Scope
- In scope:
  - read the latest backtest ledger
  - summarize each trade with entry/exit time, side, pnl, exit reason, and TP state
  - provide a compact pattern summary across all 36 trades
- Out of scope:
  - code changes to strategy logic
  - new backtest runs unless needed for clarification

## Constraints
- No strategy/config changes.
- Use the latest monthly run from TASK-0263 as the source of truth.

## Done Criteria
- [x] All 36 trades are extracted from the latest monthly run.
- [x] Each trade has a concise readable summary.
- [x] A short aggregate summary is recorded.
- [x] task_manager/index.md is updated.

## Validation
- Required checks:
  - read `backtest_trades.csv`
  - cross-check against `backtest_report.json` total trade count

## Expected Output / Changed Files
- Files expected to change:
  - `task_manager/index.md`
  - this task file

## Final Report
- Outcome summary:
- Extracted and classified all 36 trades from the latest one-month USDJPY run.
- Confirmed 36 trades in `backtest_trades.csv` and matched them against the report totals.
- Main findings:
- 3 trades closed by full take-profit: tickets `8`, `9`, `11`.
- 5 trades had partial profit-taking before a final protective close: tickets `1`, `6`, `17`, `20`, `34`.
- 8 trades closed by protective stop while still profitable.
- 12 trades were true stop-loss losers.
- 4 trades closed by time-based edge invalidation, 3 by stalled-after-time, and 1 by hard edge invalidation.
- Net result of the 36-trade run: `+252.99`, profit factor `2.1362`, wins `24`, losses `12`.
- Validation result:
- Read `backtest/output/task0263b_v2_active_fast_prewar_1m_walllocalfix/backtest_trades.csv`
- Cross-checked with `backtest/output/task0263b_v2_active_fast_prewar_1m_walllocalfix/backtest_report.json`
- Changed files:
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0264-extract-detailed-ledger-for-36-usdjpy-trades-2026-03-29_15-05-00.md`
- Follow-up or blocker:
- No blocker. Trade ledger delivered to the user in-thread.
