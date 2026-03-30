- ID: TASK-0263
- Title: Resolve remaining wait no-trigger and Asia bottlenecks on USDJPY
- Status: done
- Priority: critical
- Dependencies: [TASK-0253, TASK-0260, TASK-0261, TASK-0262]
- Created At: 2026-03-29 13:20:00
- Updated At: 2026-03-29 14:45:00

## Summary
- Root-fix the next four USDJPY opportunity bottlenecks after TASK-0262:
  - `WAIT_H1_BEARISH_FLIP`
  - residual `ITEE_UNCERTAIN`
  - `NO_TRIGGER`
  - `ASIA_WINDOW_INSUFFICIENT_CANDLES`

## Context
- After TASK-0262, monthly USDJPY replay improved materially, but the user asked to continue in the same root-cause-first style.
- The remaining missed logical windows are now concentrated in ITEE conditional waits, Avandra trigger formation, and Asia-window availability.
- The goal is to validate any fix directly against the 20 raw logical windows, not only against headline monthly metrics.

## Scope
- In scope:
  - inspect missed windows candle-by-candle
  - identify code-level root causes for the four remaining bottlenecks
  - implement only narrow root fixes backed by replay evidence
  - rerun focused windows, the one-month fast replay, and the 20-window raw replay
- Out of scope:
  - portfolio-risk changes
  - trade-management tuning
  - unrelated cleanup

## Constraints
- No blind threshold loosening.
- Keep the direction-ownership redesign from TASK-0259 intact.
- Keep Ghost stop contract and Wall target semantics intact unless a replay proves direct involvement.

## Assumptions
- The 20 logical USDJPY windows from TASK-0253 remain the evaluation set.
- The one-month prewar USDJPY window remains the primary comparison baseline.

## Done Criteria
- [x] Root cause for each remaining bottleneck is identified in code.
- [x] Focused replays confirm the fixes on at least the main missed windows.
- [x] One-month fast replay is rerun and compared with TASK-0262.
- [x] 20-window raw replay is regenerated and recorded.
- [x] Final report is written in this file and task_manager/index.md is updated.

## Validation
- Required checks:
  - targeted pytest for changed ITEE / Avandra / v2 files
  - py_compile for changed files
  - focused replays on the main missed windows
  - one-month fast replay
  - 20-window raw replay after fixes
- Before/after comparison required: yes
- If yes, compare:
  - monthly trades, net profit, profit factor
  - 20-window correct_ready and correct_trigger counts
  - focused window execution outcomes

## Expected Output / Changed Files
- Files expected to change:
  - `core/itee/*`
  - `core/avandra_v9/*`
  - `core/strategy_blueprint_v2/*`
  - targeted tests
  - `task_manager/index.md`
  - this task file
- Files expected to be created:
  - new replay outputs under `backtest/output/`

## Risks / Regression Watch
- Possible failure modes:
  - trade count rises while quality collapses
  - conditional ITEE paths over-open low-quality setups
  - Asia-window relaxation introduces off-session triggers
- Sensitive logic that needs extra review:
  - Avandra trigger selection
  - ITEE uncertain/conditional permission semantics
  - range-probe contract in v2 fusion

## Execution Notes
- Suggested implementation path:
  - inspect missed windows 4, 5, 6, 7, 9, 15, 16, 20 first
  - split fixes between ITEE conditional semantics and Avandra trigger/Asia path
  - replay after each narrow change
- Important references:
  - TASK-0253
  - TASK-0260
  - TASK-0261
  - TASK-0262

## Final Report
- Outcome summary:
  - The remaining USDJPY bottlenecks were reduced with three root fixes:
    - ITEE pullback gating was made flow-aware instead of D1-dominant.
    - ITEE no longer hides specific wait states behind the generic `ITEE_UNCERTAIN`.
    - Avandra Asia core now falls back to the last completed Asia window instead of going blind early in the Tehran day.
    - Fusion no longer hard-blocks local pullback/range-probe setups when Wall has valid same-side liquidity pools even if its higher-structure projected path is opposite.
  - Monthly USDJPY replay improved from TASK-0262 `22` trades / `+146.85` / `PF 2.4389` to `36` trades / `+252.99` / `PF 2.1362`.

- Main findings:
  - Root fix 1: ITEE pullback semantics
    - Cause: `build_mtf_bias` treated pullbacks as if H1 had to flip back to the D1 side, which made windows like `2026-02-02` and `2026-02-03` wait for the wrong direction.
    - Fix: in `core/itee/mtf.py`, pullback entry now follows the active H4 flow.
  - Root fix 2: specific wait states were being masked by `ITEE_UNCERTAIN`
    - Cause: adapter precedence replaced `WAIT_H1_*` and `D1_RANGE` with a generic uncertain block.
    - Fix: in `core/strategy_blueprint_v2/adapters.py`, specific directional waits now survive and reach fusion as-is.
  - Root fix 3: Asia blindness
    - Cause: `compute_asia_liquidity_core` only used the current Tehran day; early-session windows had no usable Asia core.
    - Fix: in `core/avandra_v9/asia_core.py`, the module now falls back to the most recent completed Tehran-day Asia window.
  - Root fix 4: Wall/Fusion semantic mismatch
    - Cause: Fusion used the higher-structure Wall projected path as an absolute veto even when Wall already had valid same-side liquidity pools for the local setup.
    - Fix: in `core/strategy_blueprint_v2/fusion.py`, local pullback/range-probe setups can override that conflict when same-side Wall pools exist and the stack is otherwise strong.

- Validation result:
  - Tests:
    - `python -m pytest tests\\test_itee_mtf_bias.py tests\\test_avandra_sessions_asia_core.py tests\\test_strategy_blueprint_v2_fusion.py -q` -> `35 passed`
    - `python -m py_compile core\\itee\\mtf.py core\\strategy_blueprint_v2\\adapters.py core\\avandra_v9\\asia_core.py core\\strategy_blueprint_v2\\fusion.py tests\\test_itee_mtf_bias.py tests\\test_avandra_sessions_asia_core.py tests\\test_strategy_blueprint_v2_fusion.py` -> passed
  - Focused replays:
    - `2026-02-02` to `2026-02-03`:
      - `backtest/output/task0263b_v2_active_smoke_feb02_feb03_walllocalfix/backtest_report.json`
      - `5` trades, `+37.49` net, `60%` win rate
    - `2026-02-18 20:00` to `2026-02-19 09:00`:
      - `backtest/output/task0263b_v2_active_smoke_feb18_feb19_walllocalfix/backtest_report.json`
      - `2` trades, `+48.35` net, `100%` win rate
  - One-month fast replay:
    - baseline TASK-0262:
      - `backtest/output/task0262_v2_active_fast_prewar_1m_waitwallfix/backtest_report.json`
      - `22` trades, `+146.85`, `PF 2.4389`
    - intermediate after flow/Asia:
      - `backtest/output/task0263_v2_active_fast_prewar_1m_flow_asiafix/backtest_report.json`
      - `22` trades, `+149.64`, `PF 2.5074`
    - final after Wall local-pool contract:
      - `backtest/output/task0263b_v2_active_fast_prewar_1m_walllocalfix/backtest_report.json`
      - `36` trades, `+252.99`, `PF 2.1362`
  - 20-window raw replay:
    - baseline TASK-0262:
      - `backtest/output/task0262_raw_window_replay_after_waitwallfix/raw_window_replay.json`
      - `correct_ready = 8/20`
      - `correct_trigger = 5/20`
    - final:
      - `backtest/output/task0263b_raw_window_replay_after_walllocalfix/raw_window_replay.json`
      - `correct_ready = 15/20`
      - `correct_trigger = 10/20`
  - Key recovered windows:
    - window 4 -> `BUY` ready/trigger true
    - window 5 -> `BUY` ready/trigger true
    - window 15 -> `BUY` ready/trigger true
    - window 16 -> `BUY` ready/trigger true

- Changed files:
  - `core/itee/mtf.py`
  - `core/strategy_blueprint_v2/adapters.py`
  - `core/avandra_v9/asia_core.py`
  - `core/strategy_blueprint_v2/fusion.py`
  - `tests/test_itee_mtf_bias.py`
  - `tests/test_avandra_sessions_asia_core.py`
  - `tests/test_strategy_blueprint_v2_fusion.py`
  - `task_manager/index.md`
  - `task_manager/done/TASK-0263-resolve-remaining-wait-no-trigger-and-asia-bottlenecks-on-usdjpy-2026-03-29_13-20-00.md`

- Follow-up or blocker:
  - Remaining missed windows are now concentrated in a much smaller set:
    - residual `NO_TRIGGER` windows such as window 9 and 20
    - one residual `ITEE_UNCERTAIN + NO_TRIGGER` cluster like window 7
    - wrong-side `D1_RANGE` window 17
    - window 8 where Wall conflict is fixed but `Ghost` and target fallback still prevent a clean executable setup
