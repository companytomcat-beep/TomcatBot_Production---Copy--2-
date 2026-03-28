# Task Record

- ID: TASK-0243
- Title: Walk through full bot path from data to execution
- Status: in_progress
- Priority: high
- Dependencies: [TASK-0219, TASK-0242]
- Created At: 2026-03-27 19:05:00
- Updated At: 2026-03-27 19:18:00

## Summary
- Build a precise layer-by-layer walkthrough of the bot from raw data ingestion to final trade execution and post-fill management.

## Context
- The user wants a slow, detailed, step-by-step review of the bot as a whole so tomorrow we can continue from the same mental model.
- Recent calibration work showed major bugs were mostly in the coordinator and execution contract, so the walkthrough must clearly separate module logic from orchestration logic.

## Scope
- In scope:
- data loading and timeframe preparation
- module execution order and contracts
- blueprint v2 fusion path
- signal emission, dedup, scheduling, fill, and trade management
- current bottlenecks and known root blockers
- Out of scope:
- new code changes to strategy behavior
- parameter tuning

## Constraints
- The walkthrough must stay grounded in current code, not memory alone.
- The answer should be in Persian and technically clear.

## Done Criteria
- [ ] The main runtime path is re-read from code.
- [ ] The walkthrough explains each layer and handoff clearly.
- [ ] Current known blockers are tied to exact layers.

## Validation
- Required checks:
- reread core path files before answering
- Before/after comparison required: no
- Tests or commands to run:
- none
- Behavior that must remain unchanged:
- no code path changes in this task

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- this task file
- Files expected to be created:
- none
- Files that must remain unchanged:
- code paths

## Final Report
- Outcome summary:
- Main findings:
- Validation result:
- Changed files:
- Follow-up or blocker:

## Progress Notes
- Core path files were re-read:
- `core/config_loader.py`
- `backtest/run_backtest.py`
- `core/strategy_blueprint_v2/runtime.py`
- `core/strategy_blueprint_v2/fusion.py`
- `core/itee/engine.py`
- `core/avandra_v9/engine.py`
- `core/sl_finder_ghost/engine.py`
- `core/wall_hunter/engine.py`
- Current walkthrough anchor for next session:
- layer 1: config contract and active engine selection
- layer 2: data fetch and timeframe bundle construction
- layer 3: raw module execution (`ITEE`, `Avandra`, `Ghost`, `Wall Hunter`)
- layer 4: adapter layer into `FusionContext`
- layer 5: `v2` fusion decision (`NO_TRADE / SETUP_READY / EXECUTE_READY`)
- layer 6: signal identity, dedup, scheduling, fill and post-fill reanchor
- layer 7: trade management and close path
- Current root blockers to keep in mind while narrating:
- we fixed low-level bugs in `Ghost`, target selection, and rearm identity
- but still have zero truly strong four-module confirmations on the fixed USDJPY month
- the next architectural explanation tomorrow should dwell on why executable rows still lean on weak `Wall Hunter` paths or `D1_RANGE` override paths
