# TASK-0135

- ID: TASK-0135
- Title: Run USDJPY baseline and shock backtests
- Status: done
- Priority: critical
- Dependencies: [TASK-0134]
- Created At: 2026-03-15 08:32:54
- Updated At: 2026-03-15 10:32:44

## Summary
- Execute two exact-window backtests for USDJPY on the baseline and shock windows.

## Context
- USDJPY was selected as the first calibration symbol.
- Exact-window support must be used to generate comparable outputs.

## Scope
- In scope:
- Run baseline and shock backtests.
- Capture run ids and output artifact paths.
- Out of scope:
- Profile tuning decisions.

## Constraints
- Use the same config and only vary the date window.
- Outputs must be traceable to fixed window ids.

## Assumptions
- MT5 connectivity and historical data are available at execution time.
- The active profile for first pass is the current profiled/balanced setup unless explicitly changed.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Confirm both runs finish and produce report/trade/symbol files.
- Before/after comparison required: yes
- If yes, compare:
- Baseline window summary versus shock window summary.
- Tests or commands to run:
- Exact-window backtest commands for USDJPY.
- Behavior that must remain unchanged:
- No config drift between the two runs.

## Validation Results
- `python backtest/run_backtest.py --symbols USDJPY --start 2025-12-28 --end 2026-02-27 --window-id PRE_WAR_2M --label pre_war_2m --initial-balance 10000 --config-path config/config.yaml --run-id usdjpy_pre_war_2m_20260315_1011 --output-dir backtest/output`
- `python backtest/run_backtest.py --symbols USDJPY --start 2026-02-28 --end 2026-03-15 --window-id SHOCK_16D --label war_shock_16d --initial-balance 10000 --config-path config/config.yaml --run-id usdjpy_shock_16d_20260315_1026 --output-dir backtest/output`
- Both runs completed and wrote report, trades, equity, management, and analytics artifacts.
- Both reports kept `timeframe=M15`, `trend_tf=H4`, `confirm_tf=H1`, `entry_tf=M15`.
- Pre-war summary: 0 trades, 10 SELL signals generated, 6 SELL signals scheduled, 4 RR-quality blocks, 6 invalid-level rejections with `SPREAD_TOO_HIGH`.
- Shock summary: 0 trades, 6 BUY + 14 SELL signals generated, 5 BUY + 9 SELL signals scheduled, 6 RR-quality blocks, 14 invalid-level rejections with `SPREAD_TOO_HIGH`.

## Expected Output / Changed Files
- Files expected to change:
- task_manager/index.md
- Files expected to be created:
- backtest/output/usdjpy_pre_war_2m_20260315_1011/*
- backtest/output/usdjpy_shock_16d_20260315_1026/*
- task_manager/done/TASK-0135-run-usdjpy-baseline-and-shock-backtests-2026-03-15_08-32-54.md
- Files that must remain unchanged:
- core/*

## Risks / Regression Watch
- Possible failure modes:
- Empty-trade outputs in both windows mean profile construction still needs rejection-path review, not only trade metrics.
- Sensitive logic that needs extra review:
- Pre-war run recorded `exceptions_caught_count=3468` in `core.strategy_blueprint.runtime_bridge.generate_blueprint_signals`, while shock run recorded 0.
- Rollback or containment note:
- If blocked, record exact broker/data blocker and move to todo.

## Execution Notes
- Suggested implementation path:
- Use one symbol, one profile, two exact windows, and keep output labels explicit.
- Code areas to inspect first:
- backtest/run_backtest.py
- config/profiles/profiled_15.yaml
- Important references:
- config/profiles/war_window_pack.yaml

## Handoff Notes
- Execution completed after timeframe cleanup under TASK-0139.
- TASK-0136 can now use these two run folders as the input for manual USDJPY profile review.
