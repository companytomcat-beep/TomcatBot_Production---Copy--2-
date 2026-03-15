# TASK-0139

- ID: TASK-0139
- Title: Resume USDJPY war-window backtests after timeframe cleanup
- Status: done
- Priority: critical
- Dependencies: [TASK-0135, TASK-0138]
- Created At: 2026-03-15 10:10:33
- Updated At: 2026-03-15 10:32:44

## Summary
- Run the two fixed-window USDJPY backtests now that the legacy timeframe toggle has been removed.

## Context
- The user approved moving from timeframe cleanup to backtest execution.
- TASK-0135 defined the original execution scope but was paused until the timeframe contract was fixed.
- TASK-0138 removed the misleading option and re-aligned the effective backtest timeframe with `entry_tf`.

## Scope
- In scope:
- Run exact-window USDJPY backtests for `PRE_WAR_2M` and `SHOCK_16D`.
- Capture artifact paths and a short comparison summary.
- Update task tracking for the resumed execution.
- Out of scope:
- Manual profile tuning and threshold changes.

## Constraints
- Use one fixed config for both runs.
- Only the date window may change between the two runs.
- Keep run ids and labels explicit and traceable.

## Assumptions
- `config/config.yaml` is the approved first-pass config for the first execution pair.
- MT5 connectivity and data access remain available in this environment.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Confirm both runs finish and write report artifacts.
- Before/after comparison required: yes
- If yes, compare:
- Pre-war versus shock summary metrics for USDJPY.
- Tests or commands to run:
- Two exact-window `python backtest/run_backtest.py ...` commands.
- Behavior that must remain unchanged:
- Same config, symbol, and initial balance across both runs.

## Validation Results
- Pre-war run completed: `backtest/output/usdjpy_pre_war_2m_20260315_1011`
- Shock run completed: `backtest/output/usdjpy_shock_16d_20260315_1026`
- Both runs used `config/config.yaml`, `USDJPY`, initial balance `10000`, and exact window ids/labels.
- Comparison:
- Pre-war: 0 closed trades, 10 generated SELL signals, 6 scheduled SELL signals, 4 RR-quality skips, 6 spread rejections.
- Shock: 0 closed trades, 20 generated signals, 14 scheduled signals, 6 RR-quality skips, 14 spread rejections.
- Runtime contract stayed aligned with the cleaned timeframe model: `M15/H1/H4` effective path, no legacy toggle.

## Expected Output / Changed Files
- Files expected to change:
- task_manager/index.md
- Files expected to be created:
- backtest/output/usdjpy_pre_war_2m_20260315_1011/*
- backtest/output/usdjpy_shock_16d_20260315_1026/*
- task_manager/done/TASK-0139-resume-usdjpy-war-window-backtests-2026-03-15_10-10-28.md
- Files that must remain unchanged:
- core/*
- config/*

## Risks / Regression Watch
- Possible failure modes:
- Empty-trade windows limit performance interpretation and push the next step toward rejection-path tuning.
- Sensitive logic that needs extra review:
- Pre-war exception volume in `generate_blueprint_signals` is materially higher than shock and should be reviewed before profile hardening.
- Rollback or containment note:
- If a run fails, record the exact blocker and keep the task traceable in task manager.

## Execution Notes
- Suggested implementation path:
- Run `PRE_WAR_2M` first, then `SHOCK_16D`, then compare the two reports.
- Code areas to inspect first:
- backtest/run_backtest.py
- config/profiles/war_window_pack.yaml
- Important references:
- task_manager/todo/TASK-0135-run-usdjpy-baseline-and-shock-backtests-2026-03-15_08-32-54.md
- task_manager/done/TASK-0138-remove-legacy-mtf-enabled-option-2026-03-15_09-00-58.md

## Handoff Notes
- This task exists to execute the previously paused USDJPY window runs under the corrected timeframe contract.
- TASK-0135 was completed with these results; TASK-0136 is now unblocked.
