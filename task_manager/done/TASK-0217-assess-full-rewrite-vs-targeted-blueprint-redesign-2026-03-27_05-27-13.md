- ID: TASK-0217
- Title: Assess full rewrite versus targeted blueprint redesign
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0216]
- Created At: 2026-03-27 05:27:13
- Updated At: 2026-03-27 05:31:42

## Summary
- Give a technical recommendation on whether the current quality problems justify a full rewrite or a narrower redesign of the blueprint coordination layer.

## Context
- The user has lost confidence in incremental fixes because execution quality stayed poor and the coordination layer proved hard to stabilize.
- Recent work found many real bugs in:
- same-side gating
- correlation guard
- D1-range contract
- Ghost data-error handling
- Avandra trigger/conflict paths
- The user is specifically asking for an honest technical opinion before starting a rewrite.

## Scope
- In scope:
- inspect the current blueprint coordination layer shape
- compare full rewrite risk versus targeted redesign value
- recommend a practical rewrite boundary if needed
- Out of scope:
- implementing the rewrite
- changing live behavior

## Constraints
- Opinion must be grounded in the current code and recent findings, not generic advice.

## Assumptions
- The main decision is architectural scope, not whether the strategy idea itself is valid.

## Done Criteria
- [x] Recommendation is explicit and technically justified.
- [x] No unrelated code or config is changed.
- [x] Task manager was updated.

## Validation
- Required checks:
- inspect current in-progress audit context
- inspect key blueprint coordination files
- Before/after comparison required: no

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- this task file

## Risks / Regression Watch
- Possible failure modes:
- overestimating what can be salvaged
- recommending a rewrite boundary that is too wide or too narrow

## Execution Notes
- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint/orchestrator.py`
- `core/strategy_blueprint/contracts.py`
- `core/strategy_blueprint/state_machine.py`
- `TASK-0165`

## Handoff Notes
- If deeper implementation starts later, it should be registered as a separate execution task.

## Result
- Full rewrite of all module engines plus the blueprint layer is not the recommended first move.
- A targeted redesign of the blueprint coordination layer is recommended.
- Current code shape supports that:
- `core/strategy_blueprint/runtime_bridge.py` is about `1865` lines and currently mixes:
- frame slicing
- caching
- module invocation
- diagnostics shaping
- veto translation
- legacy signal materialization
- The narrower coordination kernel is much smaller and cleaner to replace:
- `core/strategy_blueprint/orchestrator.py` about `322` lines
- `core/strategy_blueprint/contracts.py` about `144` lines
- `core/strategy_blueprint/state_machine.py` about `44` lines

## Recommendation
- Do not rewrite the module engines first:
- `core/itee/*`
- `core/avandra_v9/*`
- `core/sl_finder_ghost/*`
- `core/wall_hunter/*`
- First, reread them deeply and freeze their raw input/output contracts.
- Then rewrite only this boundary:
- `core/strategy_blueprint/contracts.py`
- `core/strategy_blueprint/state_machine.py`
- `core/strategy_blueprint/orchestrator.py`
- `core/strategy_blueprint/runtime_bridge.py`
- plus the thin adapters in:
- `backtest/run_backtest.py`
- `main.py`

## Why
- Recent work showed many real bugs were in translation, gating, and coordination, not necessarily inside the core strategy idea.
- Removing guards often increased throughput but made quality and drawdown much worse.
- That pattern looks more like semantic inconsistency in orchestration than proof that the strategy idea is dead.
- Full rewrite would throw away the bug knowledge already earned and expand the search space too much.

## Practical Rewrite Boundary
- Phase 1:
- freeze module contracts with golden fixtures and per-candle snapshots
- Phase 2:
- rebuild blueprint as a small deterministic stage pipeline
- Phase 3:
- only after that, decide whether any individual module truly needs a rewrite

## Changed Files
- `task_manager/index.md`
- this task file
