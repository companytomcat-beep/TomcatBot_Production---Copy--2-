# TASK-0142

- ID: TASK-0142
- Title: Raise safe lot cap and set RR floor to one
- Status: done
- Priority: high
- Dependencies: [TASK-0140, TASK-0141]
- Created At: 2026-03-15 11:57:08
- Updated At: 2026-03-15 12:02:46

## Summary
- Increase the active maximum lot cap to a safe higher value and lower the active runtime RR floor to `1.0`, then validate on the USDJPY shock window.

## Context
- The user explicitly requested a higher maximum lot per trade while keeping things safe.
- The latest analysis showed all trades were capped at `0.01` lot by active config.

## Scope
- In scope:
- Update only the active runtime config used by the current backtest flow.
- Rerun the shock-window USDJPY backtest and record the effect.
- Out of scope:
- Broad profile cleanup across inactive profile files.

## Done Criteria
- [x] Active config updated.
- [x] Shock-window validation rerun completed.
- [x] Task manager updated.

## Expected Output / Changed Files
- Files expected to change:
- config/config.yaml
- task_manager/index.md

## Result
- Active config updated:
- `risk.max_lot_cap` changed from `0.01` to `1.0`.
- `strategy.min_rr_quality_floor` changed from `1.2` to `1.0`.
- Shock-window validation rerun completed with run id `usdjpy_shock_16d_rr1_lot1_20260315_1200`.
- Outcome:
- Trade count stayed at `11`.
- RR-quality rejects stayed at `5`, which means those blocked setups were already below `1.0`.
- Volume was no longer pinned to `0.01` lot. Executed volumes became `{0.07, 0.12, 0.29, 0.33, 0.37, 0.42, 1.0}` with `5` trades hitting the new cap.
- Net profit moved from `-2.93` to `-315.85`.
- Profit factor moved from `0.5339` to `0.0994`.
- Interpretation:
- The previous tiny cap was hiding the real loss profile.
- With a safer but usable cap, the strategy is still structurally weak in the current shock window.
