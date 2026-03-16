# TASK-0152

- ID: TASK-0152
- Title: Estimate monthly USDJPY trades and opportunity count
- Status: done
- Priority: medium
- Dependencies: []
- Created At: 2026-03-16 10:09:27
- Updated At: 2026-03-16 10:10:50

## Summary
- Estimate how many trades the current bot should execute per month on USDJPY and how many distinct opportunity waves exist per month.

## Context
- The user clarified that they want monthly trade frequency, not just total sample size.
- Recent repository work contains exact-window USDJPY runs for pre-war and shock periods.
- Opportunity interpretation needs both raw candidate counts and clustered market-wave counts.

## Scope
- In scope:
- Read existing USDJPY run artifacts and recent task notes.
- Estimate monthly executed-trade range and monthly distinct-opportunity range.
- Out of scope:
- Any tuning, reruns, or config changes.

## Constraints
- Keep the answer short, direct, and in Persian.
- Do not modify strategy or configuration.

## Assumptions
- "JPY" refers to the currently studied `USDJPY` symbol, since that is the in-repo calibrated single-symbol reference.

## Done Criteria
- [x] Relevant USDJPY artifacts were reviewed.
- [x] Monthly trade and opportunity estimates were prepared.
- [x] Task manager was updated.
- [x] No unrelated files were changed.

## Validation
- Required checks:
- Compare pre-war and shock exact-window USDJPY artifacts.
- Distinguish raw signal count from clustered opportunity count.
- Before/after comparison required: no
- If yes, compare:
- Tests or commands to run:
- Read-only inspection and lightweight counting from existing artifacts.
- Behavior that must remain unchanged:
- All code and config behavior.

## Expected Output / Changed Files
- Files expected to change:
- task_manager/index.md
- task_manager/in_progress/TASK-0151-estimate-usdjpy-monthly-trades-and-opportunities-2026-03-16_10-09-28.md
- Files expected to be created:
- None
- Files that must remain unchanged:
- Strategy, execution, risk, and profile files.

## Execution Notes
- Important references:
- backtest/output/usdjpy_prewar_20d_20260315_1241_rerun/backtest_report.json
- backtest/output/usdjpy_prewar_20d_20260315_1241_rerun/backtest_trades.csv
- backtest/output/usdjpy_prewar_20d_20260315_1241_rerun/management_events.csv
- backtest/output/usdjpy_shock_16d_blockaudit_20260315_1238/backtest_report.json
- backtest/output/usdjpy_shock_16d_blockaudit_20260315_1238/backtest_trades.csv
- backtest/output/usdjpy_shock_16d_blockaudit_20260315_1238/management_events.csv

## Result
- Pre-war window (`20` days):
- `13` executed trades, which scales to about `19.5` trades per 30 days.
- `64` raw candidate events, which scales to about `96` raw events per 30 days.
- Those `64` raw events compress into `11` same-direction 15-minute clusters, which scales to about `16.5` distinct opportunity waves per 30 days.
- Shock window (`16` days, latest block-audit run):
- `22` executed trades, which scales to about `41.25` trades per 30 days.
- `162` raw candidate events, which scales to about `304` raw events per 30 days.
- Those `162` raw events also compress into `11` same-direction 15-minute clusters, which scales to about `20.6` distinct opportunity waves per 30 days.
- Practical interpretation for the current bot on `USDJPY`:
- Distinct market opportunities are roughly `16` to `21` per month.
- Executed trades are roughly `20` to `40` per month, depending on whether the runtime allows repeated entries across the same opportunity wave.
- Therefore, expecting only `5` to `10` trades per month is too low, and expecting well above `40` trades per month on the current strict one-symbol setup would be aggressive.
