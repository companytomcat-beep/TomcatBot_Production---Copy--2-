# Task Record

- ID: TASK-0242
- Title: Fix Ghost coherence hierarchy for USDJPY calibration
- Status: done
- Priority: critical
- Dependencies: [TASK-0241]
- Created At: 2026-03-27 18:20:00
- Updated At: 2026-03-27 18:52:40

## Summary
- Repair the Ghost timeframe coherence contract so lower-timeframe same-side stop candidates are not killed just because a higher timeframe disagrees, then rerun USDJPY monthly calibration.

## Context
- TASK-0241 proved that after wall-target semantics were repaired, the next real module blocker is Ghost.
- Real raw replays on `2026-02-09` and `2026-02-25` showed `H4` bias disagreement causes `M15` candidates to be removed before valid side-specific stop selection can happen.
- This is likely hiding real opportunity clusters and preventing four-module alignment on USDJPY.

## Scope
- In scope:
- inspect and repair Ghost Gate 4 coherence behavior
- add regression coverage for mixed-bias multi-timeframe cases
- rerun the fixed one-month USDJPY window on `v2`
- quantify which clusters revive and which still fail
- Out of scope:
- broad strategy tuning
- changing live risk limits
- non-USDJPY calibration

## Constraints
- Fix must preserve strict data-error handling and must not reintroduce blind fallback-only execution.
- Changes should stay focused on Ghost coherence and downstream `v2` consumption.

## Assumptions
- Lower-timeframe stop context can still be valid even when the highest available timeframe disagrees, as long as the selected stop is side-valid and structurally sane.
- `v2` fusion already performs side validation on the final stop package, so Ghost does not need to hard-delete every disagreeing lower timeframe at Gate 4.

## Done Criteria
- [ ] Ghost no longer hard-drops lower-timeframe contexts purely because a higher timeframe bias differs.
- [ ] Mixed-bias cases are covered by targeted tests.
- [ ] One-month USDJPY rerun is recorded after the fix.
- [ ] Revived or still-missed clusters are documented with root causes.

## Validation
- Required checks:
- targeted Ghost protocol tests
- targeted `v2` fusion/runtime tests if impacted
- one-month USDJPY fast rerun
- Before/after comparison required: yes
- If yes, compare:
- `task0241_v2_active_fast_prewar_1m_wallsemanticfix`
- new month rerun after Ghost repair
- Tests or commands to run:
- `python -m pytest tests/test_ghost_protocol_gates.py tests/test_strategy_blueprint_v2_fusion.py -q`
- month rerun command
- Behavior that must remain unchanged:
- data-error handling on incomplete or broken input
- no semantically wrong wall-target usage

## Expected Output / Changed Files
- Files expected to change:
- `core/sl_finder_ghost/protocol.py`
- `tests/test_ghost_protocol_gates.py`
- possibly `core/strategy_blueprint_v2/adapters.py`
- `task_manager/index.md`
- Files expected to be created:
- new backtest output folder for month rerun
- Files that must remain unchanged:
- live risk config unless directly required by the Ghost fix

## Risks / Regression Watch
- Possible failure modes:
- allowing too many lower-timeframe stops and reviving noisy setups
- changing selected stop timeframe unexpectedly on clean aligned cases
- Sensitive logic that needs extra review:
- Gate 4 coherence
- final chosen timeframe priority
- Rollback or containment note:
- keep the change narrow and test mixed-bias versus aligned-bias separately

## Execution Notes
- Suggested implementation path:
- inspect Gate 4 and how contexts are removed
- preserve disagreement in audit instead of deleting useful contexts
- let later gates and side validation decide which stop is usable
- Code areas to inspect first:
- `core/sl_finder_ghost/protocol.py`
- `core/strategy_blueprint_v2/adapters.py`
- Important references:
- TASK-0241 findings on `2026-02-09` and `2026-02-25`

## Final Report
- Outcome summary:
- Main findings:
- Validation result:
- Changed files:
- Follow-up or blocker:

## Progress Notes
- Ghost Gate 4 no longer hard-deletes lower-timeframe contexts when `H4` bias disagrees. Mismatch is now logged and carried forward for later side validation.
- Two regression tests were added for mixed-bias `H4/M15` buy and sell cases where `M15` must survive and become the selected stop timeframe.
- First month rerun after the Ghost repair revived real clusters:
- fast run `task0242_v2_active_fast_prewar_1m_ghostcoherencefix`
- audit run `task0242_v2_active_smoke_prewar_1m_ghostcoherencefix`
- result: `5` trades, `net = -76.81`
- The revived clusters exposed another real semantic bug:
- target selection in `v2` always used the nearest valid wall target even when a farther same-side target was required to satisfy minimum `RR`.
- This was repaired in `fusion.py`, with regression coverage.
- Second rerun after target promotion:
- fast run `task0242b_v2_active_fast_prewar_1m_tppromote`
- audit run `task0242b_v2_active_smoke_prewar_1m_tppromote`
- result: `7` trades, `net = -112.70`
- This revealed a second root execution bug:
- the `v2` rearm/setup-family key was too sensitive to tiny entry-zone shifts, so one opportunity cluster could fragment into multiple trades.
- The `v2` rearm identity was rebuilt around structural cluster identity instead of raw zone bounds:
- side
- zone source kind
- regime class
- primary target source
- primary target price bucket
- `H4` zone / killzone / ITEE direction context
- Final rerun after rearm stabilization:
- fast run `task0242c_v2_active_fast_prewar_1m_rearmfix`
- audit run `task0242c_v2_active_smoke_prewar_1m_rearmfix`
- result: `4` trades, `net = -61.84`
- Cluster count stayed at `5`, but now each active cluster collapses to at most one executed trade.
- Current executed clusters after cleanup:
- `2026-02-06 SELL` -> 1 trade, breakeven
- `2026-02-09 12:15 BUY` -> 1 trade, loss
- `2026-02-09 19:15 BUY` -> 1 trade, loss
- `2026-02-25 08:45 SELL` -> 1 trade, loss
- `2026-01-29 SELL` still blocked as `SETUP_READY` because `Wall Hunter` has no usable same-side downside target below entry and falls back to `Avandra`
- Deep structural finding:
- after all three repairs, there are still `0` truly strong four-module confirmations in this fixed one-month window.
- Every surviving executable row still depends on at least one weak path:
- weak or fallback `Wall Hunter` path
- or `D1_RANGE` override from `ITEE`
- That is now the main root blocker for profit factor, not hidden implementation bugs in `Ghost` coherence.

## Validation Results
- `python -m pytest tests/test_ghost_protocol_gates.py -q` -> `11 passed`
- `python -m pytest tests/test_strategy_blueprint_v2_fusion.py tests/test_ghost_protocol_gates.py -q` -> `26 passed`
- `python -m pytest tests/test_strategy_blueprint_v2_runtime_shadow.py tests/test_strategy_blueprint_v2_fusion.py tests/test_ghost_protocol_gates.py -q` -> `37 passed`
- `py_compile` passed for:
- `core/sl_finder_ghost/protocol.py`
- `core/strategy_blueprint_v2/fusion.py`
- `core/strategy_blueprint_v2/runtime.py`
- `tests/test_ghost_protocol_gates.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- `tests/test_strategy_blueprint_v2_runtime_shadow.py`
- Real reruns:
- `task0242_v2_active_fast_prewar_1m_ghostcoherencefix`
- `task0242_v2_active_smoke_prewar_1m_ghostcoherencefix`
- `task0242b_v2_active_fast_prewar_1m_tppromote`
- `task0242b_v2_active_smoke_prewar_1m_tppromote`
- `task0242c_v2_active_fast_prewar_1m_rearmfix`
- `task0242c_v2_active_smoke_prewar_1m_rearmfix`

## Changed Files
- `core/sl_finder_ghost/protocol.py`
- `core/strategy_blueprint_v2/fusion.py`
- `core/strategy_blueprint_v2/runtime.py`
- `tests/test_ghost_protocol_gates.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- `tests/test_strategy_blueprint_v2_runtime_shadow.py`
- `task_manager/in_progress/TASK-0242-fix-ghost-coherence-hierarchy-for-usdjpy-calibration-2026-03-27_18-20-00.md`

## Final Report
- Outcome summary:
- Ghost coherence was repaired, target selection was made RR-aware, and `v2` cluster identity was stabilized so one opportunity cluster no longer explodes into multiple trades.
- Main findings:
- `Ghost` was killing valid `M15` stop candidates under `H4` disagreement.
- `Fusion` was killing valid opportunity clusters by always choosing the nearest wall target even when a farther valid target satisfied `RR`.
- `v2` was overtrading the same cluster because its rearm key used raw zone bounds instead of structural identity.
- After these repairs, execution is structurally cleaner, but the month still contains zero strong four-module confirmations and remains negative.
- Validation result:
- All targeted tests passed and six real USDJPY reruns were recorded across the repair sequence.
- Changed files:
- `core/sl_finder_ghost/protocol.py`
- `core/strategy_blueprint_v2/fusion.py`
- `core/strategy_blueprint_v2/runtime.py`
- `tests/test_ghost_protocol_gates.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- `tests/test_strategy_blueprint_v2_runtime_shadow.py`
- Follow-up or blocker:
- The next root blocker is no longer `Ghost`. It is the quality contract for executable rows:
- `Wall Hunter` is still weak or fallback on every surviving cluster
- `ITEE` still injects `D1_RANGE` override paths into executable sells
- Until a truly strong four-module confirmation contract exists, USDJPY calibration will stay fragile even with the low-level bugs fixed.
