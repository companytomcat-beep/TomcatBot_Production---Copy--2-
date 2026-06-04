# Task Record

- ID: TASK-0237
- Title: Repair Wall Hunter stale direction and quantify missed clusters
- Status: done
- Priority: critical
- Dependencies: [TASK-0235]
- Created At: 2026-03-27 16:10:27
- Updated At: 2026-06-03 18:30:00

## Summary
- Prove whether stale `Wall Hunter` direction is a major cause of missed opportunity clusters, repair that logic inside the module itself, and remeasure trade count, cluster visibility, and edge on the fixed one-month `USDJPY` window.

## Context
- TASK-0235 already proved two root execution bugs and showed that `Wall Hunter` often keeps a strong bearish path based on a very old confirmed break.
- The user explicitly wants root repair, not coordinator-only guards.
- The next step is to verify how much stale `Wall Hunter` direction suppresses real opportunity clusters and fix the module-level cause.

## Scope
- In scope:
- Quantify stale confirmed-direction age on real `USDJPY` clusters.
- Repair `Wall Hunter` projected-direction logic if it uses obsolete confirmed structure.
- Add targeted regression coverage.
- Rerun the fixed one-month fast `v2` window and compare trade count, cluster visibility, and edge.
- Out of scope:
- Broad multi-symbol calibration.
- Blind loosening of unrelated filters.

## Constraints
- Fix must happen inside module logic, not as a coordinator-only veto.
- No unrelated profile or symbol work.
- Keep the fast iteration profile as the validation baseline.

## Assumptions
- The fixed one-month pre-war `USDJPY` window remains the reference until this root issue is either fixed or disproved.
- A confirmed structural direction that stays unchanged for many H4 bars while newer opposite structure appears should not keep emitting a strong continuation path.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Measure stale-direction age and contradiction frequency on real clusters.
- Run targeted `Wall Hunter` and `v2` tests.
- Rerun one-month `USDJPY` fast active backtest after the fix.
- Before/after comparison required: yes
- If yes, compare:
- stale-direction signature on sampled clusters
- one-month trade count
- one-month profit factor and net profit
- Tests or commands to run:
- targeted `pytest`
- one-month fast `USDJPY` backtest

## Expected Output / Changed Files
- Files expected to change:
- `core/wall_hunter/engine.py`
- `tests/test_wall_hunter_*.py`
- `task_manager/index.md`
- This task file
- Files expected to be created:
- optional new backtest output folder
- Files that must remain unchanged:
- unrelated symbols and legacy paths

## Risks / Regression Watch
- Possible failure modes:
- turning valid strong paths into neutral too aggressively
- overfitting the stale rule to one month of `USDJPY`
- Sensitive logic that needs extra review:
- confirmed-vs-stale structure semantics
- projected target selection when direction is degraded

## Execution Notes
- Suggested implementation path:
- inspect real cluster age and contradiction signature
- implement explicit stale-direction downgrade inside `Wall Hunter`
- rerun one-month fast validation
- Important references:
- `TASK-0235`
- `core/wall_hunter/engine.py`
- `core/wall_hunter/structure.py`

## Handoff Notes
- This task is registered for direct execution in the current chat.

## Final Report
- Outcome summary:
- Main findings:
- Validation result:
- Changed files:
- Follow-up or blocker:

## Progress Notes
- `Wall Hunter` now downgrades a stale confirmed direction to `UNKNOWN` when the last confirmed break is old and newer opposite structure has appeared. This repair is inside `core/wall_hunter/engine.py`.
- Real-cluster replay on the fixed one-month `USDJPY` window proved the change on the three key clusters:
- `2026-02-06 06:45 UTC`: raw `DOWN` -> effective `UNKNOWN`
- `2026-02-09 08:00 UTC`: raw `DOWN` -> effective `UNKNOWN`
- `2026-02-25 08:30 UTC`: raw `DOWN` -> effective `UNKNOWN`
- Across the full sampled one-month H4 stream, `142 / 431` states were classified as stale and no longer emitted a strong continuation path.
- A second root bug was confirmed in `v2`: emitted signals had unique per-bar `signal_id` values but no stable `rearm_key` / `setup_family_key`, so one setup family could reappear on many bars as if it were new.
- `core/strategy_blueprint_v2/runtime.py` now emits a stable family identity for `v2`, and `core/strategy_blueprint_v2/telemetry.py` exposes that identity in signal snapshots.
- The validation profiles `blueprint_v2_active_fast.yaml` and `blueprint_v2_active_smoke.yaml` were also made explicit about dedup settings so the test harness does not rely on ambiguous inherited defaults.

## Current Findings
- Yes, stale `Wall Hunter` direction was one major cause of poor opportunity handling, but not the only one.
- Full-month fast `v2` moved through these stages:
- before this task: `2` trades, net `-4.34`
- after stale-direction repair only: `9` trades, net `-62.61`
- after stable family identity repair: `4` trades, net `-20.66`
- after explicit profile dedup alignment: `3` trades, net `-14.54`
- The `2026-02-09` burst was not seven independent opportunities. It was one repeated setup family with the same emitted entry `156.455`.
- After the identity + dedup repair, `2026-02-09` dropped from `7` trades to `1` trade, and that day's net loss improved from about `-59.71` to `-11.65`.
- Profit factor is still `0.0`; the remaining non-breakeven trades still lose. The active blocker is now the geometry and timing quality of the three surviving setups, not stale wall direction or blind same-family repetition.

## Validation Results
- `python -m pytest tests/test_wall_hunter_engine.py tests/test_wall_hunter_structure.py tests/test_strategy_blueprint_v2_runtime_shadow.py tests/test_strategy_blueprint_runtime_bridge.py -q`
- Result: `53 passed`
- `py_compile` passed for:
- `core/strategy_blueprint_v2/runtime.py`
- `core/strategy_blueprint_v2/telemetry.py`
- `core/wall_hunter/engine.py`
- Real reruns:
- `task0237_v2_active_fast_wallstale_fix`
- `task0237_v2_active_fast_wallstale_rearmfix`
- `task0237_v2_active_fast_profilefix`
- Focused `2026-02-09` reruns:
- `task0237_v2_active_smoke_feb09_audit`
- `task0237_v2_active_smoke_feb09_rearmfix`
- `task0237_v2_active_smoke_feb09_profilefix`

## Changed Files
- `core/wall_hunter/engine.py`
- `core/strategy_blueprint_v2/runtime.py`
- `core/strategy_blueprint_v2/telemetry.py`
- `tests/test_wall_hunter_engine.py`
- `tests/test_strategy_blueprint_v2_runtime_shadow.py`
- `config/profiles/blueprint_v2_active_fast.yaml`
- `config/profiles/blueprint_v2_active_smoke.yaml`
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0237-repair-wall-hunter-stale-direction-and-quantify-missed-clusters-2026-03-27_16-10-27.md`

## Follow-up or Blocker
- Next root audit should focus on the three surviving setups:
- why the `2026-02-09` buy still exits only by stop
- why the `2026-02-25` sell still has weak realized `RR`
- whether entry anchor, `Ghost` stop selection, or trailing management is distorting otherwise valid four-module confirmations


## Closure (2026-06-03)
- Status changed to **done** during TASK-0277 housekeeping on branch cursor.
- Reason: work superseded or already delivered in later tasks; kept for project history only.
- Do not reopen unless new evidence contradicts the successor tasks listed below.
- Successors: Delivered in-file (Progress Notes); follow-up in TASK-0239+.
