- ID: TASK-0203
- Title: Block uncertain explicit D1-range contract
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0202]
- Created At: 2026-03-22 06:05:02
- Updated At: 2026-03-22 06:10:14

## Summary
- Hard-block the explicit `D1_RANGE` acceptance path when ITEE is already in an uncertain regime, then measure the real-data impact on the isolated USDJPY month run.

## Context
- `TASK-0202` made the remaining sell-side asymmetry explicit: accepted `SELL` rows on `2026-02-18` are all `D1_RANGE + Choppy_Wait + SOFT_UNCERTAIN_REGIME`, while the smaller buy comparator does not rely on the uncertainty band.
- Current runtime still accepts that path because the explicit `D1_RANGE` contract only requires `EXECUTE_READY + SET-READY + h4_zone side match`; uncertainty only halves size and does not block.
- The active month run `task0197_prewar_1m_20260322_000239` shows all executed uncertain sell trades ended as full stop-losses with zero management protection.

## Scope
- In scope:
- tighten the explicit `D1_RANGE` acceptance contract for uncertain ITEE regimes
- add regression coverage for the tightened contract
- rerun the isolated USDJPY month to measure trade-count, side mix, PF, and drawdown impact
- Out of scope:
- broad tuning of ITEE thresholds
- changes to non-`D1_RANGE` execution paths
- portfolio-risk or trade-management changes

## Constraints
- Keep the change localized to the explicit `D1_RANGE` acceptance gate.
- Do not soften or widen other gates.
- Validation must include at least one targeted test and one real-data rerun.

## Assumptions
- The current accepted uncertain `D1_RANGE` path is a true quality leak, not a reporting artifact.
- Blocking the uncertain explicit `D1_RANGE` branch is safer than changing ITEE scoring or Avandra thresholds.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- isolated real-data rerun on the USDJPY month calibration profile
- Before/after comparison required: yes
- If yes, compare:
- `backtest/output/task0197_prewar_1m_20260322_000239`
- new rerun produced by this task
- Tests or commands to run:
- targeted runtime-bridge tests
- focused backtest rerun with `config/profiles/usdjpy_single_symbol_calibration.yaml`
- Behavior that must remain unchanged:
- non-uncertain explicit `D1_RANGE` acceptance still works

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `task_manager/index.md`
- this task file
- Files expected to be created:
- one new backtest output directory for the rerun
- Files that must remain unchanged:
- user-dirty docs and workspace files

## Risks / Regression Watch
- Possible failure modes:
- overly broad blocking could suppress valid non-uncertain range setups
- diagnostics may still report a generic `D1_RANGE` reason unless the gate exposes a sharper reason
- Sensitive logic that needs extra review:
- `generate_blueprint_signals()` explicit `D1_RANGE` bypass
- Rollback or containment note:
- revert only the narrow gate change if the rerun shows collateral damage without quality recovery

## Execution Notes
- Suggested implementation path:
- inspect the explicit `D1_RANGE` gate helper
- add an uncertainty rejection there with regression coverage
- rerun the isolated month and compare side-specific outcomes
- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- Important references:
- `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_sell_burst_2026-02-18.md`
- `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_buy_burst_2026-02-09.md`

## Handoff Notes
- If execution cannot complete, record the blocker and exact technical reason before moving the task.

## Result
- The explicit `D1_RANGE` acceptance gate in `core/strategy_blueprint/runtime_bridge.py` now rejects ITEE-uncertain regimes before the range contract can promote them to executable signals.
- Diagnostics now expose the rejection explicitly as `D1_RANGE_UNCERTAIN_REGIME` instead of collapsing it into the generic `D1_RANGE` bucket.
- Regression coverage in `tests/test_strategy_blueprint_runtime_bridge.py` now proves:
- non-uncertain explicit `D1_RANGE` acceptance still works
- uncertain explicit `D1_RANGE` is blocked even when Avandra side/zone alignment is otherwise valid
- Fresh isolated month rerun completed at:
- `backtest/output/task0203_prewar_1m_20260322_060502`
- Before/after versus `task0197_prewar_1m_20260322_000239`:
- trades: `22 -> 13`
- blueprint accepted rows: `74 -> 44`
- accepted uncertain rows: `30 -> 0`
- explicit `D1_RANGE_UNCERTAIN_REGIME` rejects surfaced: `212`
- sell trades: `11 -> 3`
- net profit: `-338.91 -> -216.67`
- profit factor: `0.007357 -> 0.011461`
- max drawdown: `10.75% -> 7.13%`
- win rate: `13.64% -> 23.08%`
- The surviving loss concentration is now clearer:
- `2026-02-09` buy path remains dominant at `9` trades / `-136.66`
- remaining sell losses are only `3` trades on `2026-02-06`, all `D1_RANGE + Choppy_Wait + ASIA + PREMIUM`, but now with ITEE phase `Exhausted` and `TES 71.35 .. 73.57`

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- Result: passed (`4 passed`)
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: passed
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-01-20 --end 2026-02-20 --window-id TASK0203_PREWAR_1M --label TASK0203_PREWAR_1M --run-id task0203_prewar_1m_20260322_060502 --skip-post-backtest --log-level INFO`
- Result: passed

## Risks / Limitations
- The change is intentionally narrow: it only blocks the explicit `D1_RANGE` bypass when ITEE is uncertain; it does not address `Exhausted` but non-uncertain range paths.
- Strategy quality is still far below the project target even after the improvement; this slice removes one bad path, not the remaining quality issues in the dominant buy cluster.
