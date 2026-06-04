# Task Record

- ID: TASK-0240
- Title: Root-cause audit of opportunity clusters and three losses
- Status: done
- Priority: critical
- Dependencies: [TASK-0237, TASK-0239]
- Created At: 2026-03-27 17:20:32
- Updated At: 2026-06-03 18:30:00

## Summary
- Audit the month at the opportunity-cluster level instead of raw monthly reject counts, explain why the three surviving trades lost, and identify the deepest remaining blockers that prevent four-module agreement from turning clusters into valid trades.

## Context
- The user explicitly rejected coarse monthly reject totals and asked for cluster-level root causes.
- TASK-0237 removed stale `Wall Hunter` continuation bias and unstable `v2` setup identity.
- TASK-0239 reran the one-month audit and showed only three surviving trades, but the remaining blockers still need a sharper opportunity-level breakdown and downstream loss autopsy.

## Scope
- In scope:
- cluster-level audit for all near-execution opportunity windows on the fixed one-month `USDJPY` run
- one-by-one loss autopsy for the three surviving trades
- identification of the deepest current blockers in `ITEE`, `Wall Hunter`, `Ghost`, `Avandra`, and the `v2` fusion layer
- Out of scope:
- multi-symbol calibration
- parameter sweeping

## Constraints
- Evidence must stay tied to the fixed one-month `USDJPY` window and its current reruns.
- No blind softening of filters.
- Prefer root-cause fixes over protective guards.

## Done Criteria
- [ ] Opportunity clusters are enumerated and their conversion failures are quantified.
- [ ] The three surviving trades are dissected with entry, stop, target, and management context.
- [ ] The next root blockers are identified with evidence from real runs.
- [ ] Validation commands and key outputs are recorded.

## Validation
- Required checks:
- analyze `task0239_v2_active_smoke_prewar_1m_audit`
- compare with `task0237_v2_active_fast_profilefix`
- inspect downstream trade and management files for the three surviving trades

## Expected Output / Changed Files
- Files expected to change:
- this task file
- `task_manager/index.md`
- optional code files if a root fix is implemented after the audit

## Final Report
- Outcome summary:
- Main findings:
- Validation result:
- Changed files:
- Follow-up or blocker:

## Progress Notes
- Opportunity rows were regrouped by real `SET-READY` clusters instead of raw monthly reject counts.
- The fixed one-month `USDJPY` window currently contains `10` opportunity clusters, not just `3` trades.
- Before the new contract fix, the month had `3` executed trades and every executed trade depended on module fallback:
- `2026-01-29 SELL`: `Ghost` was valid, but `Wall Hunter` had no valid same-side target below entry; TP came entirely from `Avandra`.
- `2026-02-09 BUY`: `ITEE` and `Avandra` were bullish, `Wall Hunter` was only weak/fallback, and `Ghost` delivered a stop that was coherent only with the opposite side; execution survived only through `Avandra` stop fallback.
- `2026-02-25 SELL`: `ITEE` was still `Choppy_Wait` and only reached the setup through `D1_RANGE_TO_AVANDRA`; `Wall Hunter` again had no valid same-side target, so TP came from `Avandra`.
- A root repair was added inside `Wall Hunter`: stale confirmed direction is no longer the only source of direction. The module now derives a weak fresh direction from recent structure pressure when the old confirmed break becomes stale.
- A second root repair was added inside `Ghost`: a localized stop now fails if it ends on the wrong side of the entry for that module bias.
- The decisive coordinator repair was then applied in `v2` fusion: any setup that still relies on `Avandra` fallback for stop or target can no longer become `EXECUTE_READY`.
- After the contract repair, the same one-month window moved from `3` trades to `0` trades:
- fast run: `task0240_v2_active_fast_prewar_1m_contractfix`
- audit run: `task0240_v2_active_smoke_prewar_1m_contractfix`
- This does not mean the opportunities vanished. It means the month currently contains no fully-aligned four-module setup under the declared module roles.

## Current Findings
- Cluster-level root blockers on the contract-fixed month:
- Cluster 1 (`2026-01-28 BUY`): direct `ITEE` / `Avandra` side conflict.
- Cluster 2 (`2026-01-29 SELL`): TP missing from `Wall Hunter`; only `Avandra` TP existed.
- Cluster 3 (`2026-02-06 SELL`): `ITEE` partially blocked by `WAIT_H4_RANGE`, and when the setup survived, RR stayed below floor.
- Cluster 4 (`2026-02-09 BUY`): `Ghost` stop geometry belongs to the opposite side, so the setup survives only through `Avandra` stop fallback.
- Cluster 5 (`2026-02-09 BUY` late session): no valid stop after `Ghost` side mismatch plus `WAIT_H4_RANGE`.
- Clusters 6, 7, 8, 10: `ITEE` still classifies them as uncertain / choppy and never grants a tradable direction.
- Cluster 9 (`2026-02-25 SELL`): the setup exists, but TP only exists through `Avandra`, and the path still depends on `D1_RANGE_TO_AVANDRA`.
- A new structural issue is now visible in real data:
- on `2026-02-06 08:00 UTC`, the sell setup uses `WALL_POOL_BSL` levels as sell targets even though the fresh wall direction is bullish. This shows that target picking is still using price-only selection and not the semantic side of the liquidity pool.
- So the deepest blockers are now clearer than before:
- `ITEE` uncertainty / `Choppy_Wait` kills four clusters outright.
- `Ghost` often disagrees on side with `ITEE/Avandra` during bullish burst setups.
- `Wall Hunter` still provides too many fallback-only or semantically wrong targets for the surviving sell clusters.
- The old coordinator bug is now closed: fallback-only setups no longer become live trades.

## Validation Results
- `python -m pytest tests/test_wall_hunter_engine.py tests/test_strategy_blueprint_v2_runtime_shadow.py -q`
- `python -m pytest tests/test_ghost_protocol_gates.py tests/test_wall_hunter_engine.py tests/test_strategy_blueprint_v2_runtime_shadow.py -q`
- `python -m pytest tests/test_strategy_blueprint_v2_fusion.py tests/test_ghost_protocol_gates.py tests/test_wall_hunter_engine.py -q`
- `py_compile` passed for:
- `core/wall_hunter/engine.py`
- `core/strategy_blueprint_v2/adapters.py`
- `core/sl_finder_ghost/protocol.py`
- `core/strategy_blueprint_v2/fusion.py`
- Real reruns:
- `task0240_v2_active_fast_prewar_1m_wallpressurefix`
- `task0240_v2_active_smoke_prewar_1m_wallpressurefix`
- `task0240_v2_active_fast_prewar_1m_wallghostfix`
- `task0240_v2_active_fast_prewar_1m_contractfix`
- `task0240_v2_active_smoke_prewar_1m_contractfix`

## Changed Files
- `core/wall_hunter/engine.py`
- `core/strategy_blueprint_v2/adapters.py`
- `core/sl_finder_ghost/protocol.py`
- `core/strategy_blueprint_v2/fusion.py`
- `tests/test_wall_hunter_engine.py`
- `tests/test_ghost_protocol_gates.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- `task_manager/in_progress/TASK-0240-root-cause-audit-of-opportunity-clusters-and-three-losses-2026-03-27_17-20-32.md`

## Follow-up or Blocker
- The next root repair should target wall-target semantics directly:
- `v2` must stop using liquidity pools only by relative price and start respecting the semantic side of the pool (`BSL` for buys, `SSL` for sells).
- After that, the next audit should reopen `ITEE` uncertain clusters one by one to see whether they are true no-trade regimes or hidden missed opportunities.


## Closure (2026-06-03)
- Status changed to **done** during TASK-0277 housekeeping on branch cursor.
- Reason: work superseded or already delivered in later tasks; kept for project history only.
- Do not reopen unless new evidence contradicts the successor tasks listed below.
- Successors: Successor: TASK-0245 through TASK-0266.
