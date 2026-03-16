# TASK-0145

- ID: TASK-0145
- Title: Audit pre-war 20-day opportunities and trades
- Status: done
- Priority: high
- Dependencies: [TASK-0144]
- Created At: 2026-03-15 13:22:10
- Updated At: 2026-03-15 13:23:15

## Summary
- Read the 20-day pre-war USDJPY backtest artifacts, inspect each trade, and determine how many real trading opportunities existed versus how many were blocked or lost.

## Context
- The user questioned the low trade count in the 20-day pre-war window and asked whether the data itself only contained around a dozen opportunities.
- The latest run is `usdjpy_prewar_20d_20260315_1241_rerun`.

## Scope
- In scope:
- Inspect report, trade list, management events, and raw data.
- Count raw candidate opportunities seen by the engine.
- Identify anything unusual in the report or data path.
- Out of scope:
- Any config or strategy change in this task.

## Constraints
- Keep the active config unchanged.
- Work only from the generated artifacts and existing code/data.

## Assumptions
- Opportunity count is measured first by post-dedup generated signals, then by clustered time windows if needed for interpretation.

## Done Criteria
- [x] Opportunity count extracted and explained.
- [x] Trade list reviewed for notable anomalies.
- [x] Weird or suspicious report/data findings documented.
- [x] Task manager updated.

## Expected Output / Changed Files
- Files expected to change:
- task_manager/index.md

## Result
- The engine did not see only `11` raw opportunities.
- In the pre-war 20-day window, it generated `64` post-dedup candidate signals and scheduled `13` trades.
- Those `64` candidate timestamps compress into `11` same-direction 15-minute clusters, so the user intuition about roughly `11` distinct waves is close, but not because only `11` signals existed.
- Funnel for the run:
- `64` accepted/generated signals
- `45` blocked by `OPEN_POSITION_SAME_SIDE_LIMIT`
- `6` blocked by `SCHEDULE_RR_BELOW_MIN_FLOOR`
- `13` executed trades
- All `13` executed trades were `SELL`.
- Opportunity days were concentrated on only `6` dates:
- `2026-02-18`, `2026-02-19`, `2026-02-20`, `2026-02-24`, `2026-02-25`, `2026-02-27`
- Notable suspicious finding:
- `688` exceptions were recorded at `core.strategy_blueprint.runtime_bridge.generate_blueprint_signals`
- Blueprint reason histogram included `ORCHESTRATOR_EXCEPTION: 688`
- Raw `H4` data contains normal weekend/holiday gaps such as `52h`, `32h`, and `28h`, and the current validator is flagging them as hard errors.
- This means the strategy was partially blind during the 20-day run, so the real market opportunity count may be higher than `64`.
- Management-event summary for the same run:
- `45` `SIGNAL_BLOCK, OPEN_POSITION_SAME_SIDE_LIMIT`
- `6` `RR_QUALITY_BLOCK, SCHEDULE_RR_BELOW_MIN_FLOOR`
