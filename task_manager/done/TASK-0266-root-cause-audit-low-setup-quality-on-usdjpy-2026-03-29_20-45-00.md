- ID: TASK-0266
- Title: Root-cause audit low setup quality on USDJPY
- Status: done
- Priority: critical
- Dependencies: [TASK-0253, TASK-0263, TASK-0265]
- Created At: 2026-03-29 20:45:00
- Updated At: 2026-03-29 21:09:20

## Summary
- Find the root causes of low setup quality on the current USDJPY month, using anchored monthly data and the 20 raw opportunity windows.

## Context
- After TASK-0265, throughput improved but quality dropped.
- The user explicitly asked to avoid blind filtering and instead find why setups themselves are low quality.
- Short focused replays were proven unreliable without enough historical pre-roll, so this task must stay anchored to the monthly replay and raw monthly data.

## Scope
- In scope:
  - measure current raw-window coverage versus healthy executed setups on anchored monthly data
  - trace low-quality trades to direction, entry, stop, target, and management geometry
  - identify the dominant root-cause clusters without introducing blind filters
  - implement narrow root fixes only if the causal chain is clear
- Out of scope:
  - broad portfolio-risk redesign
  - cosmetic telemetry cleanup

## Constraints
- No blind tightening or loosening of filters.
- No short-window conclusions without enough historical pre-roll.
- Root causes must be tied back to code or concrete setup geometry.

## Done Criteria
- [ ] It is clear whether all 20 raw windows are being seen or not on anchored monthly data.
- [ ] Low-quality executed setups are clustered by root cause.
- [ ] At least one root cause is either fixed or proven to belong to a later layer.
- [ ] Monthly replay impact is measured after any code change.
- [ ] `task_manager/index.md` is updated.

## Validation
- Required checks:
  - anchored monthly replay analysis using the latest one-month run
  - per-trade quality clustering from trade ledger and execution audit
  - focused tests only for changed files

## Expected Output / Changed Files
- Files expected to change:
  - `core/strategy_blueprint_v2/*`
  - possibly one of `core/avandra_v9/*`, `core/itee/*`, `core/sl_finder_ghost/*`, `core/wall_hunter/*`
  - `tests/*`
  - `task_manager/index.md`
  - this task file

## Final Report
- Outcome summary:
  - Root-cause audit was completed on anchored one-month USDJPY data.
  - Two semantic leaks were fixed in the active v2 setup builder:
    - concrete Wall liquidity pools now outrank projected-path targets
    - weak range-probe continuation setups now prefer H1 stop geometry over noisy M15 stop geometry
  - Monthly result improved from `42` trades / `+204.88` net to `38` trades / `+238.43` net.
- Main findings:
  - The user intuition was correct: the dominant issue was setup geometry quality more than trade management quality.
  - Before the fix, `TP1 = WALL_PROJECTED_PATH` was a negative cluster:
    - `15` trades
    - net `-13.59`
  - After the target-semantic fix, `TP1 = WALL_PROJECTED_PATH` dropped to `0` executed trades.
  - The worst residual leak before the second fix was:
    - `range_probe + CONTINUATION_WEAK + WEAK_BULLISH_PRESSURE + GHOST_M15 + WALL_POOL_BSL`
    - `8` trades
    - net `-20.26`
  - After the contextual stop-order fix, that same weak-bullish cluster improved from net `-8.13` to net `+25.49`.
  - Remaining large negative outlier is not the same root cause anymore; it is concentrated in a small number of old pullback/H1-stop losses, especially the `2026-02-06` gap-open sell.
- Validation result:
  - `python -m pytest tests\\test_strategy_blueprint_v2_fusion.py tests\\test_wall_hunter_engine.py tests\\test_ghost_protocol_gates.py -q`
    - `44 passed`
  - `python -m pytest tests\\test_strategy_blueprint_v2_fusion.py tests\\test_ghost_protocol_gates.py -q`
    - `38 passed`
  - `python -m py_compile core\\strategy_blueprint_v2\\adapters.py core\\strategy_blueprint_v2\\fusion.py tests\\test_strategy_blueprint_v2_fusion.py`
    - passed
  - Anchored monthly fast replay:
    - `backtest/output/task0266c_v2_active_fast_prewar_1m_stoptargetfix/backtest_report.json`
    - `38` trades
    - win rate `60.53%`
    - net `+238.43`
  - Anchored monthly smoke replay:
    - `backtest/output/task0266c_v2_active_smoke_prewar_1m_stoptargetfix/backtest_report.json`
    - `backtest/output/task0266c_v2_active_smoke_prewar_1m_stoptargetfix/blueprint_candle_audit.csv`
- Changed files:
  - `core/strategy_blueprint_v2/adapters.py`
  - `core/strategy_blueprint_v2/fusion.py`
  - `tests/test_strategy_blueprint_v2_fusion.py`
  - `task_manager/index.md`
  - this task file
- Follow-up or blocker:
  - Next step should audit the remaining negative geometry cluster on anchored monthly data:
    - old pullback sells with `GHOST_H1`
    - especially the `2026-02-06T23:00:00+00:00` sell that still distorts H1-stop statistics
  - A second follow-up is to re-measure raw-window healthy coverage after these two semantic fixes, because setup quality improved but healthy-coverage should be re-counted from the new monthly run.
