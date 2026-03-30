- ID: TASK-0265
- Title: Fix Avandra no-trigger and D1-range residual bottlenecks
- Status: done
- Priority: critical
- Dependencies: [TASK-0263]
- Created At: 2026-03-29 15:30:00
- Updated At: 2026-03-29 20:35:00

## Summary
- Root-cause and fix the remaining Avandra `NO_TRIGGER` and residual `D1_RANGE` bottlenecks on the latest one-month USDJPY run.

## Context
- After TASK-0263, monthly USDJPY replay improved materially but several raw opportunity windows still fail to build healthy executable setups.
- The remaining dominant blockers are clustered around Avandra trigger formation and residual D1-range handling.

## Scope
- In scope:
  - inspect remaining failed raw windows from the latest raw replay
  - trace Avandra trigger construction and D1-range handling in v2
  - implement root fixes with focused regression tests
  - rerun targeted windows and the one-month fast replay
- Out of scope:
  - unrelated portfolio or execution-layer redesign

## Constraints
- Keep changes small, reviewable, and rooted in the current four-module contract.
- Do not introduce new legacy bypasses.

## Done Criteria
- [x] Remaining `NO_TRIGGER` windows are explained from code and improved where the logic is wrong.
- [x] Residual `D1_RANGE` wrong-side behavior is fixed at the root.
- [x] Targeted regressions are added.
- [x] A fresh targeted replay and monthly replay are recorded.
- [x] `task_manager/index.md` is updated.

## Validation
- Required checks:
  - targeted replay on the missed raw windows
  - one-month fast USDJPY replay
  - focused test run for changed modules

## Expected Output / Changed Files
- Files expected to change:
  - `core/avandra_v9/*`
  - `core/strategy_blueprint_v2/*`
  - `tests/*`
  - `task_manager/index.md`
  - this task file

## Final Report
- Outcome summary:
  - Two root fixes were applied:
    - `Avandra` no longer stops at the latest same-side sweep blindly; it now prefers the latest same-side sweep that can actually produce a valid displacement trigger.
    - `ITEE` pullback direction no longer trusts pullback labels when they conflict with structural fallback; in those cases structure wins.
  - The residual bottleneck was partly reduced in live monthly replay, but the quality trade-off is now visible and must be handled in the next pass.

- Main findings:
  - Root fix 1: triggerable sweep selection in `Avandra`
    - Cause: on real windows such as `2026-02-11 18:00 UTC` and `2026-02-19 14:15 UTC`, `Avandra` could choose a fresh same-side sweep that had no valid displacement even though an older same-side sweep in the same window did have a confirmed trigger.
    - Fix: `core/avandra_v9/engine.py` now scans same-side sweep candidates and prefers the most recent one that yields a valid displacement under the active thresholds.
  - Root fix 2: structural override for conflicting pullback labels in `ITEE`
    - Cause: some pullback windows produced a label-side that disagreed with the underlying structure fallback; this fed the wrong hint downstream.
    - Fix: `core/itee/engine.py` now replaces pullback-side labels with the resolved structure side when the two conflict.
  - Methodology finding:
    - Very short focused backtests without enough historical pre-roll can misclassify the same timestamp compared with the anchored monthly replay.
    - For example, `2026-02-17 11:00 UTC` looked like `CHOPPY_WAIT/D1_RANGE` in the short replay, but on the anchored monthly raw data `ITEE` resolved it as `Bearish_Trend_Probe` with `SELL`.
    - This means future window audits must be anchored to a long enough historical start, or driven directly from the monthly raw data, not from a tiny exact-window replay.

- Validation result:
  - Tests:
    - `python -m pytest tests\\test_avandra_scoring.py tests\\test_avandra_sweep_displacement_delta.py tests\\test_avandra_golden_fixture.py tests\\test_itee_mtf_bias.py tests\\test_strategy_blueprint_v2_fusion.py -q` -> `48 passed`
    - `python -m pytest tests\\test_avandra_golden_fixture.py tests\\test_itee_mtf_bias.py -q` -> `17 passed`
    - `python -m py_compile core\\avandra_v9\\engine.py core\\itee\\engine.py tests\\test_avandra_golden_fixture.py tests\\test_itee_mtf_bias.py` -> passed
  - Focused replays:
    - `backtest/output/task0265b_v2_active_smoke_feb19_triggerfix/backtest_report.json`
      - `1` trade, `+28.96`, `100%` win rate
    - `backtest/output/task0265d_v2_active_smoke_feb23_d1rangefix/backtest_report.json`
      - `1` trade, `+0.24`, `100%` win rate
    - `backtest/output/task0265a_v2_active_smoke_feb11_triggerfix/backtest_report.json`
      - `0` trades
    - `backtest/output/task0265c_v2_active_smoke_feb17_d1rangefix/backtest_report.json`
      - `0` trades
    - Important caution:
      - the two zero-trade focused replays were later proven to be lookback-starved and should not be treated as the final truth.
  - Anchored module checks on monthly raw data:
    - `2026-02-11 18:00 UTC`
      - `ITEE`: `Range_Bearish_Probe`, side `SELL`, allowed
      - `Avandra`: a valid `SELL` sweep candidate exists (`index 586 -> trigger 1084`)
    - `2026-02-17 11:00 UTC`
      - `ITEE`: `Bearish_Trend_Probe`, side `SELL`
      - `Avandra`: a valid `SELL` sweep candidate exists (`index 1334 -> trigger 1373`)
  - One-month fast replay:
    - baseline TASK-0263:
      - `backtest/output/task0263b_v2_active_fast_prewar_1m_walllocalfix/backtest_report.json`
      - `36` trades, `+252.99`, `PF 2.1362`
    - current:
      - `backtest/output/task0265_v2_active_fast_prewar_1m_triggerfix/backtest_report.json`
      - `42` trades, `+204.94`, `PF 1.7075`
    - Interpretation:
      - throughput improved (`36 -> 42`)
      - but quality degraded (`PF 2.1362 -> 1.7075`)
      - current change removed one class of missed triggers, but also opened more low-quality setups
  - Side breakdown on monthly replay:
    - baseline TASK-0263:
      - `BUY`: `31` trades, `+150.65`
      - `SELL`: `5` trades, `+102.35`
    - current:
      - `BUY`: `35` trades, `+153.31`
      - `SELL`: `7` trades, `+51.63`
    - This shows the extra flow mostly came from additional buys and weaker sells.

- Changed files:
  - `core/avandra_v9/engine.py`
  - `core/itee/engine.py`
  - `tests/test_avandra_golden_fixture.py`
  - `tests/test_itee_mtf_bias.py`
  - `task_manager/index.md`
  - `task_manager/done/TASK-0265-fix-avandra-no-trigger-and-d1-range-residual-bottlenecks-2026-03-29_15-30-00.md`

- Follow-up or blocker:
  - The next root bottleneck is no longer simple `NO_TRIGGER`; it is quality dilution after trigger recovery.
  - The next pass should focus on:
    - anchored raw-window replay instead of short lookback-starved replays
    - filtering the newly opened low-quality setups, especially the extra buy burst on `2026-02-19`
    - checking why recovered sell-side triggers do not translate into enough strong-path sell trades in the full-month run
