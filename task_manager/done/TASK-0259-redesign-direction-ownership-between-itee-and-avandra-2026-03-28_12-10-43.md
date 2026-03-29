# Task Record

- ID: TASK-0259
- Title: Redesign direction ownership between ITEE and Avandra
- Status: done
- Priority: critical
- Dependencies: [TASK-0256, TASK-0257, TASK-0258]
- Created At: 2026-03-28 12:10:43
- Updated At: 2026-03-28 12:26:09

## Summary
- Redesign the v2 direction contract so ITEE owns directional permission, Avandra owns trigger and entry geometry for the allowed side, and Fusion stops trying to reconcile two independently chosen sides.

## Context
- The current USDJPY monthly audit showed that ITEE correctly read raw direction in only `7/20` logical windows at all and only `5/20` windows in a usable non-blocked way.
- Avandra is still choosing side primarily from `PREMIUM/DISCOUNT`, which can invert direction against the raw move and against ITEE/Wall.
- The user wants a root-level fix, not threshold softening.

## Scope
- In scope:
- redesign direction ownership between ITEE and Avandra in `v2`
- update the fusion contract to consume directional permission instead of repairing side conflicts late
- validate on targeted tests and a focused USDJPY replay
- Out of scope:
- broad parameter tuning
- symbol-wide calibration beyond the direction contract

## Constraints
- Keep the four modules themselves intact unless a hard interface defect is unavoidable.
- Do not reintroduce legacy soft-bypass contracts.
- Keep changes limited to the active `v2` path and supporting tests.

## Assumptions
- ITEE should express directional permission as `allowed`, `conditional`, or `blocked` for each side rather than acting as a late binary veto.
- Avandra should search for executable geometry for the side allowed by upstream context, not invent the final side from zone alone.

## Done Criteria
- [x] Direction ownership is explicit in the v2 contract.
- [x] Avandra no longer inverts direction solely because of `PREMIUM/DISCOUNT`.
- [x] Fusion no longer needs to repair independent side choices from ITEE and Avandra.
- [x] Targeted tests and a focused USDJPY replay confirm the contract change.

## Validation
- Required checks:
- targeted unit tests for v2 fusion/runtime and Avandra side selection
- focused USDJPY replay on known missed windows
- Before/after comparison required: yes
- If yes, compare:
- ITEE/Avandra side alignment on the three audited missed windows
- Tests or commands to run:
- targeted `pytest`
- inline analytical replay scripts if needed
- Behavior that must remain unchanged:
- no changes to legacy `v1`

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint_v2/contracts.py`
- `core/strategy_blueprint_v2/adapters.py`
- `core/strategy_blueprint_v2/fusion.py`
- `core/strategy_blueprint_v2/runtime.py`
- `core/avandra_v9/engine.py`
- relevant tests under `tests/`
- Files expected to be created:
- none
- Files that must remain unchanged:
- legacy `v1` strategy path

## Risks / Regression Watch
- Possible failure modes:
- making ITEE too permissive and letting low-quality range noise pass
- breaking Avandra synthetic test parity
- Sensitive logic that needs extra review:
- side ownership in `DISCOUNT/PREMIUM`
- range-probe treatment
- Rollback or containment note:
- keep the change isolated to `v2`

## Execution Notes
- Suggested implementation path:
- first make side ownership explicit in contracts
- then constrain Avandra to the upstream allowed side
- then simplify Fusion to judge only the chosen side
- Code areas to inspect first:
- `core/strategy_blueprint_v2/fusion.py`
- `core/strategy_blueprint_v2/adapters.py`
- `core/avandra_v9/engine.py`
- Important references:
- `task_manager/done/TASK-0256-find-direction-inversion-root-cause-in-itee-and-avandra-2026-03-28_11-18-00.md`
- `task_manager/done/TASK-0257-evaluate-root-fix-vs-better-redesign-for-itee-and-avandra-2026-03-28_11-36-17.md`
- `task_manager/done/TASK-0258-measure-itee-direction-accuracy-on-logical-windows-2026-03-28_12-06-16.md`

## Final Report
- Outcome summary:
- Direction ownership in `v2` was redesigned in three layers:
- `ITEE` now emits an explicit permission state (`ALLOWED | CONDITIONAL | BLOCKED`) instead of collapsing every uncertain state into a hard binary veto.
- `Avandra` now accepts an upstream direction hint and no longer turns `PREMIUM/DISCOUNT` into a final trade side when a valid upstream side already exists.
- `Fusion` no longer performs the old late `D1_RANGE -> Avandra` override and now treats conditional ITEE permission as a degraded but explicit state.

- Main findings:
- Contract changes:
- `ITEEContext` gained `permission_state`.
- `adapt_itee()` now maps:
- resolved but uncertain/choppy/waiting states -> `CONDITIONAL`
- unresolved or broken states -> `BLOCKED`
- clean resolved states -> `ALLOWED`
- `analyze_avandra()` gained `direction_hint`.
- If the local sweep conflicts with the upstream hinted side, Avandra now drops to `NONE/OBSERVATION` instead of inventing the opposite side from zone semantics.
- `fuse_context()` no longer uses the old `D1_RANGE_TO_AVANDRA` repair path.
- Conditional ITEE permission now degrades the setup with `ITEE_CONDITIONAL_PERMISSION` instead of pretending it was fully aligned.

- Real replay findings:
- Full fast monthly replay:
- `backtest/output/task0259_v2_active_fast_prewar_1m_direction_ownership/backtest_report.json`
- still `1` trade, net `-12.36`
- important histogram changes:
- `SWEEP_DIRECTION_CONFLICT_WITH_DIRECTION_HINT = 39`
- `ITEE_SIDE_UNRESOLVED = 1072`
- This means the Avandra inversion path is now explicitly blocked, and the dominant blocker has shifted to unresolved ITEE direction.

- Focused window replay `2026-02-10`:
- `backtest/output/task0259_v2_active_smoke_feb10_direction_ownership/blueprint_candle_audit.csv`
- raw down window that previously had `ITEE=SELL`, `Wall=SELL`, but `Avandra=BUY`
- after the redesign:
- `Avandra side = NONE` on `33/33` rows
- dominant reason = `NO_TRIGGER`
- This proves Avandra no longer flips the final side to `BUY` just because the H4 zone was `DISCOUNT`.

- Focused window replay `2026-02-18`:
- `backtest/output/task0259_v2_active_smoke_feb18_direction_ownership/blueprint_candle_audit.csv`
- `Avandra side = SELL` on `71/73` rows
- but final result remained `NO_TRADE` on `73/73`
- dominant reason = `ITEE_SIDE_UNRESOLVED`
- This proves the next root bottleneck is no longer Avandra inversion; it is ITEE failing to emit a usable side in `CHOPPY_WAIT`.

- Validation result:
- `python -m pytest tests\\test_strategy_blueprint_v2_fusion.py tests\\test_strategy_blueprint_v2_runtime_shadow.py tests\\test_avandra_golden_fixture.py -q`
- result: `38 passed`
- Monthly fast replay completed successfully.
- Two focused smoke replays completed successfully on the audited missed windows.

- Changed files:
- `core/strategy_blueprint_v2/contracts.py`
- `core/strategy_blueprint_v2/adapters.py`
- `core/strategy_blueprint_v2/fusion.py`
- `core/strategy_blueprint_v2/runtime.py`
- `core/avandra_v9/engine.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- `tests/test_strategy_blueprint_v2_runtime_shadow.py`
- `tests/test_avandra_golden_fixture.py`
- `task_manager/index.md`
- `task_manager/done/TASK-0259-redesign-direction-ownership-between-itee-and-avandra-2026-03-28_12-10-43.md`

- Follow-up or blocker:
- The next root task should move from Avandra to ITEE:
- extract a usable directional-permission contract out of `Choppy_Wait`
- decide whether `CHOPPY_WAIT` should expose a weak side instead of `NONE`
- only then re-open raw-up windows such as `2026-02-18` and `2026-02-23`
