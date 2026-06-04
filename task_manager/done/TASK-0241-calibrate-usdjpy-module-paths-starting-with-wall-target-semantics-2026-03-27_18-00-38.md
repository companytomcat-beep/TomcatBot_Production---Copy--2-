# Task Record

- ID: TASK-0241
- Title: Calibrate USDJPY module paths starting with wall target semantics
- Status: done
- Priority: critical
- Dependencies: [TASK-0240]
- Created At: 2026-03-27 18:00:38
- Updated At: 2026-06-03 18:30:00

## Summary
- Start module-by-module USDJPY calibration by repairing Wall Hunter target semantics so the fusion layer can only consume targets that match the trade side and liquidity meaning.

## Context
- TASK-0240 proved that the remaining month setups were not healthy four-module confirmations.
- A concrete semantic bug is now confirmed: target selection in `v2` can still pick `BSL` levels for sell setups and `SSL` levels for buy setups if the price happens to sit on the right side of entry.
- This breaks target quality and hides the next real blockers.

## Scope
- In scope:
- repair target semantics from `Wall Hunter` into `v2`
- add regression tests for side-aligned wall targets
- rerun one-month USDJPY validation on the fast profile
- Out of scope:
- broad parameter tuning
- non-USDJPY calibration

## Constraints
- Fix must happen as a root semantic repair, not as a blind filter softening.
- Keep changes focused on wall-target meaning and downstream fusion consumption.

## Done Criteria
- [ ] Wall targets carry enough semantics to distinguish buy-side and sell-side liquidity correctly.
- [ ] `v2` no longer consumes semantically wrong wall targets.
- [ ] Tests cover buy and sell target semantics.
- [ ] One-month USDJPY rerun is recorded.

## Validation
- Required checks:
- targeted fusion and wall tests
- one-month USDJPY fast rerun

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint_v2/contracts.py`
- `core/strategy_blueprint_v2/adapters.py`
- `core/strategy_blueprint_v2/fusion.py`
- related tests
- `task_manager/index.md`

## Final Report
- Outcome summary:
- Main findings:
- Validation result:
- Changed files:
- Follow-up or blocker:

## Progress Notes
- `WallTarget` is now semantically rich inside `v2`; every target carries its liquidity kind instead of just price and source text.
- `adapt_wall` now preserves target meaning from `Wall Hunter`:
- projected path target keeps `projected_path.target_type`
- pool targets keep their original `BSL` / `SSL` type
- `fuse_context` no longer chooses wall targets only by relative price. It now enforces semantic side alignment:
- buy setups can only consume `BSL`
- sell setups can only consume `SSL`
- Regression coverage was added for semantically wrong sell targets and for fallback degradation when only wrong-type wall targets exist.
- Effect on the fixed one-month `USDJPY` window:
- before this task, contract-fixed `v2` had `0` trades
- after the wall-semantic repair, the fast one-month rerun produced `2` trades and net `-3.62`
- fast run: `task0241_v2_active_fast_prewar_1m_wallsemanticfix`
- audit run: `task0241_v2_active_smoke_prewar_1m_wallsemanticfix`
- Opportunity-cluster effect:
- cluster `2026-02-06 SELL` moved from `0` executable rows to `6` executable rows
- the same cluster now uses `WALL_POOL_SSL` targets instead of semantically wrong `WALL_POOL_BSL` targets
- the surviving executable rows on that cluster still share the same setup family and need dedup / final execution analysis, but the wall-target contract itself is now materially cleaner.
- The next deeper blocker became easier to see:
- `Ghost` coherence still collapses lower-timeframe same-side stop candidates when `H4` bias disagrees.
- Real raw-module replay proved:
- `2026-02-09 12:15 UTC`: `Ghost` keeps `H4 = Bearish`, `M15 = Bullish`, then drops `M15` on coherence and returns only a sell-side `H4` stop.
- `2026-02-25 08:30 UTC`: `Ghost` keeps `H4 = Bullish`, `M15 = Bearish`, then drops `M15` on coherence and ends with no usable same-side stop.
- So the next module-level repair target is no longer wall-target meaning; it is `Ghost` timeframe coherence hierarchy.

## Validation Results
- `python -m pytest tests/test_strategy_blueprint_v2_fusion.py tests/test_ghost_protocol_gates.py tests/test_wall_hunter_engine.py -q`
- Result: `27 passed`
- `py_compile` passed for:
- `core/strategy_blueprint_v2/contracts.py`
- `core/strategy_blueprint_v2/adapters.py`
- `core/strategy_blueprint_v2/fusion.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- Real reruns:
- `task0241_v2_active_fast_prewar_1m_wallsemanticfix`
- `task0241_v2_active_smoke_prewar_1m_wallsemanticfix`

## Changed Files
- `core/strategy_blueprint_v2/contracts.py`
- `core/strategy_blueprint_v2/adapters.py`
- `core/strategy_blueprint_v2/fusion.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- `task_manager/in_progress/TASK-0241-calibrate-usdjpy-module-paths-starting-with-wall-target-semantics-2026-03-27_18-00-38.md`

## Follow-up or Blocker
- Next root repair should target `Ghost` coherence:
- stop letting `H4` forcibly invalidate lower-timeframe same-side candidates when the actual execution side is anchored by the lower timeframe
- then rerun the month to see whether the `2026-02-09 BUY` cluster becomes a genuine four-module setup instead of a fallback-only setup


## Closure (2026-06-03)
- Status changed to **done** during TASK-0277 housekeeping on branch cursor.
- Reason: work superseded or already delivered in later tasks; kept for project history only.
- Do not reopen unless new evidence contradicts the successor tasks listed below.
- Successors: Successor: TASK-0242, TASK-0244.
