# TASK-0141

- ID: TASK-0141
- Title: Review USDJPY shock-window trade count and profit-factor realism
- Status: done
- Priority: high
- Dependencies: [TASK-0140]
- Created At: 2026-03-15 11:46:18
- Updated At: 2026-03-15 11:46:18

## Summary
- Check whether the latest USDJPY shock-window trade count and profit factor are natural, and determine whether the low result is caused by strategy behavior, sample size, or configuration constraints.

## Context
- The latest shock-window rerun produced `11` trades after the spread-source bug was fixed.
- The user asked whether the trade count and profit factor are natural.

## Scope
- In scope:
- Read the latest shock-window report and trade ledger.
- Check whether volume sizing, risk usage, and sample size make the result interpretable.
- Out of scope:
- Changing filters or configuration in this task.

## Done Criteria
- [x] Statistical and configuration context was reviewed.
- [x] A direct answer was prepared for the user.
- [x] Task manager was updated.

## Expected Output / Changed Files
- Files expected to change:
- task_manager/index.md

## Result
- The latest shock-window report produced `11` trades on `USDJPY` over `16` days. For a multi-gate M15/H1/H4 blueprint running on one symbol under a shock regime, this trade count is plausible.
- The reported `profit_factor = 0.5338645418` is not statistically reliable as a strategy-quality number because the sample is only `11` trades and the whole run is dominated by `9` stop-loss exits and only `2` positive exits.
- The very small PnL magnitude is mainly explained by configuration, not a new sizing bug:
- `risk.max_lot_cap` in `config/config.yaml` is set to `0.01`, so all `11` trades were capped at `0.01` lot.
- Trade ledger shows target risk per trade was roughly `25` to `100` dollars, but realized absolute PnL averaged only about `0.88` dollars because the lot cap prevented the engine from reaching the requested risk.
- Estimated uncapped raw volumes for these trades were roughly `0.08` to `2.57` lots, so the cap materially compresses both drawdown and profit factor.
- Conclusion: the trade count is natural enough for this shock window, but the current profit factor is not a trustworthy performance judgment because it comes from a very small sample under an intentionally tiny lot cap.
