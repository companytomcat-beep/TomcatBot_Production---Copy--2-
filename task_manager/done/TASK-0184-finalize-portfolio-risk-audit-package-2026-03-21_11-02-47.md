# TASK-0184

- ID: TASK-0184
- Title: Finalize portfolio-risk audit package
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0180, TASK-0183]
- Created At: 2026-03-21 11:02:49
- Updated At: 2026-03-21 11:04:02

## Summary
- Close the validated but uncommitted portfolio-risk audit slice from the previous run without changing live behavior.

## Context
- The previous automation run completed `TASK-0180` and `TASK-0183` logically, but the related code, config, docs, and task records remained only as local changes.
- The active code path was still the `portfolio_risk` layer, specifically the correlation-group contract and the isolated single-symbol calibration profile used for `USDJPY`.
- Before starting any new upstream strategy work, this validated slice needed a light recheck and clean packaging.

## Scope
- In scope:
- rerun targeted validation for the portfolio-risk contract
- confirm the documented backtest artifacts still match the recorded findings
- update task-manager records for this packaging slice
- create one limited commit if checks pass
- Out of scope:
- new strategy logic changes
- changing live `config/config.yaml`
- new backtest tuning

## Constraints
- Do not change live portfolio-risk behavior beyond the already-audited `TASK-0180` fix.
- Do not include unrelated workspace changes in the commit.
- Keep this run to one small, reviewable slice.

## Assumptions
- The current local diff on `core/portfolio_risk.py`, `tests/test_portfolio_risk.py`, and the calibration profile came from the last validated automation run.
- Existing backtest output directories for `task0179`, `task0180`, and `task0183` were available for rechecking.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted `pytest` for portfolio-risk behavior
- syntax check for the touched Python files
- artifact sanity check against the recorded backtest reports
- Before/after comparison required: no
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider tests/test_portfolio_risk.py tests/test_backtest_same_side_family_gate.py tests/test_strategy_blueprint_runtime_bridge.py -q`
- `python -m py_compile core/portfolio_risk.py tests/test_portfolio_risk.py`
- Behavior that must remain unchanged:
- live `config/config.yaml`
- four-module signal-generation logic

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- this task file
- Files expected to be created:
- committed task records for `TASK-0180`, `TASK-0181`, `TASK-0182`, `TASK-0183`
- Files that must remain unchanged:
- `.obsidian/workspace.json`
- `config/config.yaml`

## Risks / Regression Watch
- Possible failure modes:
- staging unrelated local files by mistake
- recording stale validation after a local drift
- Sensitive logic that needs extra review:
- correlation-group projected occupancy
- calibration-profile isolation
- Rollback or containment note:
- if validation fails, do not commit; record the blocker and leave the task open

## Execution Notes
- Suggested implementation path:
- verify artifact consistency first
- rerun focused checks
- update task-manager records
- stage only the relevant files and commit
- Code areas to inspect first:
- `core/portfolio_risk.py`
- `tests/test_portfolio_risk.py`
- `config/profiles/usdjpy_single_symbol_calibration.yaml`
- Important references:
- `TASK-0165`
- `TASK-0180`
- `TASK-0183`

## Result
- The local package was confirmed to match the recorded `TASK-0180` and `TASK-0183` findings.
- No new runtime or config behavior was introduced in this run.
- The only code behavior inside the package remains:
- correlation-group occupancy now counts distinct symbols instead of repeated positions on the same symbol
- a dedicated calibration-only profile keeps the live config untouched while isolating single-symbol backtests from portfolio-risk gating

## Validation Result
- Targeted tests:
- `python -m pytest -p no:cacheprovider tests/test_portfolio_risk.py tests/test_backtest_same_side_family_gate.py tests/test_strategy_blueprint_runtime_bridge.py -q`
- Result: `33 passed`
- Syntax check:
- `python -m py_compile core/portfolio_risk.py tests/test_portfolio_risk.py`
- Result: passed
- Artifact sanity check:
- `task0179`: trades `15`, profit factor `0.004107153803734467`, portfolio-risk blocks `58`, max open `1`
- `task0180`: trades `20`, profit factor `0.0029668172897124993`, portfolio-risk blocks `49`, max open `2`
- `task0183`: trades `62`, profit factor `0.002046075704803714`, portfolio-risk blocks `0`, max open `10`
- This reconfirms the prior conclusion:
- removing portfolio-risk gating raises throughput sharply, but drawdown and quality get materially worse

## Risks / Follow-up
- The package is now safe to commit, but the strategy quality problem clearly remains upstream of the risk layer.
- The next best slice is to audit clustered losing entries and time-management behavior under higher concurrency in the isolated `USDJPY` calibration run.

## Changed Files
- `core/portfolio_risk.py`
- `tests/test_portfolio_risk.py`
- `config/profiles/usdjpy_single_symbol_calibration.yaml`
- `docs/trade_execution_audit_summary.md`
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- `task_manager/done/TASK-0180-fix-correlation-guard-to-count-distinct-symbols-2026-03-21_10-18-25.md`
- `task_manager/done/TASK-0181-add-project-scan-and-deep-layer-analysis-to-automation-2026-03-21_10-22-49.md`
- `task_manager/done/TASK-0182-finalize-condensed-hourly-automation-prompt-2026-03-21_10-26-12.md`
- `task_manager/done/TASK-0183-audit-symbol-risk-cap-and-isolate-calibration-profile-2026-03-21_10-29-41.md`
- this task file
