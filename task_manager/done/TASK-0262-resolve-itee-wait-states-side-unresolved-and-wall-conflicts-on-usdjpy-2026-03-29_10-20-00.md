- ID: TASK-0262
- Title: Resolve ITEE wait states side-unresolved and Wall conflicts on USDJPY
- Status: done
- Priority: critical
- Dependencies: [TASK-0253, TASK-0255, TASK-0256, TASK-0260, TASK-0261]
- Created At: 2026-03-29 10:20:00
- Updated At: 2026-03-29 13:05:00

## Summary
- Root-fix the three remaining USDJPY bottlenecks after TASK-0261:
  - `WAIT_H4_RANGE / WAIT_H1_BULLISH_FLIP`
  - `ITEE_SIDE_UNRESOLVED`
  - `WALL_PATH_SIDE_CONFLICT`
- Re-validate on focused real windows and on the one-month prewar fast replay.

## Context
- After TASK-0261 the system recovered to `8` trades and `profit_factor > 3`, but the remaining misses were concentrated in:
  - conditional ITEE wait states that never promoted to execution
  - stale or unresolved ITEE side on some real windows
  - stale Wall Hunter continuation bias conflicting with fresh opportunity flow
- The user asked to continue in the same root-cause-first style and avoid cosmetic guards.

## Scope
- In scope:
  - add a structure-based side fallback inside ITEE when label-only side collapses to `NONE`
  - redesign conditional-permission execution in `v2` so strong aligned stacks can pass real `WAIT_*` states
  - weaken stale Wall Hunter confirmed bias when very old confirmed direction conflicts with strong recent pressure
  - replay `2026-02-10`, `2026-02-23/24`, the monthly fast window, and the 20 raw logical windows
- Out of scope:
  - risk sizing
  - trade management tuning
  - unrelated config changes

## Constraints
- No blind threshold loosening without direct replay evidence.
- Keep the new direction-ownership contract from TASK-0259 intact.
- Keep Ghost stop contract and Wall target semantics intact unless directly needed.

## Assumptions
- The 20 logical windows defined in TASK-0253 remain the comparison baseline.
- The monthly reference window remains `2026-01-28` to `2026-02-27` on `USDJPY`.

## Done Criteria
- [x] Root cause for each of the three bottlenecks identified in code and addressed.
- [x] Focused windows `2026-02-10` and `2026-02-23/24` replayed after the fixes.
- [x] One-month fast replay rerun and compared against TASK-0261 baseline.
- [x] 20 raw logical windows replayed again and coverage recorded.
- [x] Final report recorded in this task file.

## Validation
- Required checks:
  - `python -m pytest tests\\test_itee_mtf_bias.py tests\\test_wall_hunter_engine.py tests\\test_strategy_blueprint_v2_fusion.py -q`
  - `python -m py_compile core\\itee\\mtf.py core\\itee\\engine.py core\\wall_hunter\\engine.py core\\strategy_blueprint_v2\\fusion.py tests\\test_itee_mtf_bias.py tests\\test_wall_hunter_engine.py tests\\test_strategy_blueprint_v2_fusion.py`
  - focused replay: `2026-02-10`
  - focused replay: `2026-02-23` to `2026-02-24`
  - one-month fast replay
  - 20-window raw replay after fixes

## Expected Output / Changed Files
- Changed files:
  - `core/itee/mtf.py`
  - `core/itee/engine.py`
  - `core/wall_hunter/engine.py`
  - `core/strategy_blueprint_v2/fusion.py`
  - `tests/test_itee_mtf_bias.py`
  - `tests/test_wall_hunter_engine.py`
  - `tests/test_strategy_blueprint_v2_fusion.py`
  - `task_manager/index.md`
  - `task_manager/done/TASK-0262-resolve-itee-wait-states-side-unresolved-and-wall-conflicts-on-usdjpy-2026-03-29_10-20-00.md`

## Risks / Regression Watch
- Remaining risk:
  - more windows are now tradable, so trade count rose materially and profit factor compressed versus TASK-0261
  - several remaining blocked windows still point to `ITEE_UNCERTAIN`, `WAIT_H1_BEARISH_FLIP`, `NO_TRIGGER`, and `ASIA_WINDOW_INSUFFICIENT_CANDLES`
- Containment note:
  - focused replays and raw-window replay were rerun before closing this task

## Final Report
- Outcome summary:
  - The three bottlenecks were materially reduced with root fixes in ITEE, Wall Hunter, and v2 fusion.
  - The system now converts more real USDJPY opportunity windows into aligned executable setups instead of stalling on conditional ITEE states or stale Wall direction.

- Main findings:
  - Root fix 1: `ITEE_SIDE_UNRESOLVED`
    - Cause: label-only direction resolution could collapse to `NONE` even when recent structure flow was directional.
    - Fix: added structure-based fallback resolution in `core/itee/mtf.py` and applied it in `core/itee/engine.py`.
  - Root fix 2: `WAIT_H4_RANGE / WAIT_H1_BULLISH_FLIP`
    - Cause: `Fusion` treated all conditional ITEE states as one hard downgrade path unless they were explicit `D1_RANGE`.
    - Fix: replaced that narrow contract with a broader aligned-stack conditional contract in `core/strategy_blueprint_v2/fusion.py`.
    - Result: real windows can now pass when ITEE is only conditional but Avandra, Ghost, Wall, and RR are all aligned.
  - Root fix 3: `WALL_PATH_SIDE_CONFLICT`
    - Cause: very stale confirmed Wall direction could still dominate fresh opposite pressure even with a large recent-pressure gap.
    - Fix: in `core/wall_hunter/engine.py`, very stale confirmed bias can now yield to strong recent opposite pressure even without a new confirmed event.

- Focused replay result:
  - `2026-02-10` focused replay:
    - output: `backtest/output/task0262_v2_active_smoke_feb10_waitfix/backtest_report.json`
    - result: `4` trades, `+56.34` net, `75%` win rate
    - previously this window was blocked mainly by `WAIT_H4_RANGE / WAIT_H1_BULLISH_FLIP`
    - after the fix it produced real `SELL` executions with `ITEE_CONDITIONAL_STACK_CONFIRMED`
  - `2026-02-23` to `2026-02-24` focused replay:
    - output: `backtest/output/task0262_v2_active_smoke_feb23_wallfix/backtest_report.json`
    - result: `5` trades, `+3.71` net, `60%` win rate
    - the previous `WALL_PATH_SIDE_CONFLICT` bottleneck no longer dominates the focused window

- Monthly replay result:
  - baseline from TASK-0261:
    - `8` trades
    - `net_profit = +72.22`
    - `profit_factor = 3.4666`
  - after this task:
    - output: `backtest/output/task0262_v2_active_fast_prewar_1m_waitwallfix/backtest_report.json`
    - `22` trades
    - `net_profit = +146.85`
    - `profit_factor = 2.4389`
    - `win_rate = 68.18%`
    - `max_drawdown_pct = 1.3971`
  - interpretation:
    - coverage and net profit improved strongly
    - profit factor compressed because many more valid-but-not-perfect windows were opened
    - this is still a net step forward for opportunity capture on USDJPY

- 20 raw logical windows replay:
  - output: `backtest/output/task0262_raw_window_replay_after_waitwallfix/raw_window_replay.json`
  - before (TASK-0261):
    - `correct_ready = 6/20`
    - `correct_trigger = 0/20`
  - after:
    - `correct_ready = 8/20`
    - `correct_trigger = 5/20`
    - `wrong_side = 5/20`
  - key window outcomes:
    - window 12 `2026-02-10 10:00 -> 18:15` SELL:
      - now `correct_ready = true`
      - now `correct_trigger = true`
      - dominant reason still records `WAIT_H1_BULLISH_FLIP`, but it is no longer a hard blocker because the aligned stack now confirms execution
    - window 14 `2026-02-18 02:45 -> 21:00` BUY:
      - now `correct_ready = true`
      - now `correct_trigger = true`
      - reasons include `ITEE_CONDITIONAL_STACK_CONFIRMED`
    - window 18 `2026-02-23 19:00 -> 2026-02-24 09:00` BUY:
      - now `correct_ready = true`
      - now `correct_trigger = true`
      - Wall conflict no longer dominates; remaining weakness is mostly fallback stop and fallback target behavior
    - window 19 `2026-02-24 09:00 -> 10:15` BUY:
      - now `correct_ready = true`
      - now `correct_trigger = true`
      - reasons: `D1_RANGE`, `D1_RANGE_STRONG_STACK_CONFIRMED`, `RANGE_PROBE_WALL_POOL_CONFIRMED`

- Validation result:
  - `python -m pytest tests\\test_itee_mtf_bias.py tests\\test_wall_hunter_engine.py tests\\test_strategy_blueprint_v2_fusion.py -q` -> `37 passed`
  - `python -m py_compile ...` -> passed
  - focused replays and monthly replay -> passed
  - 20-window raw replay generated and stored

- Follow-up or blocker:
  - Main remaining bottlenecks have shifted again. The next highest-value path is:
    - `WAIT_H1_BEARISH_FLIP` on several missed `BUY` windows
    - residual `ITEE_UNCERTAIN`
    - `NO_TRIGGER`
    - `ASIA_WINDOW_INSUFFICIENT_CANDLES`
  - Also, several `2026-02-23` rows still degrade to `SETUP_READY` because of `Ghost` stop fallback or `TP_FALLBACK_TO_AVANDRA`.
