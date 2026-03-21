# TASK-0185

- ID: TASK-0185
- Title: Build loss-cluster and time-management audit for isolated USDJPY run
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0183]
- Created At: 2026-03-21 12:03:27
- Updated At: 2026-03-21 12:19:30

## Summary
- Build a repeatable audit tool that summarizes clustered losses and time-management behavior from a single backtest run directory.

## Context
- `TASK-0165` is still the active critical thread.
- The latest validated isolated USDJPY calibration run from `TASK-0183` removed portfolio-risk blocks but still produced poor quality under higher concurrency.
- Manual inspection shows heavy loss clustering on `2026-02-06`, `2026-02-09`, `2026-02-18`, and `2026-02-25`, while time-management events are spread across separate CSV artifacts.
- The next safe slice is better observability, not threshold tuning.

## Scope
- In scope:
- add a small tool that reads `backtest_trades.csv` and `management_events.csv`
- summarize loss clusters by day, hour, side, and exit reason
- summarize time-management closes, protected-invalid events, and protective SL updates
- generate a markdown artifact for the audited run
- Out of scope:
- changing trade-selection logic
- changing time-management thresholds or live config

## Constraints
- Keep production strategy behavior unchanged.
- Reuse existing report artifacts; do not require new backtest fields.
- Keep the tool tolerant of missing optional columns.

## Assumptions
- `backtest_trades.csv` and `management_events.csv` exist for the targeted run.
- A deterministic markdown summary is enough for the next debugging slice.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- run targeted pytest coverage for the new tool
- run the tool against `backtest/output/task0183_prewar_1m_20260321_102941`
- Before/after comparison required: no
- Tests or commands to run:
- `python -m pytest -q tests/test_loss_cluster_time_audit_tool.py`
- `python tools/loss_cluster_time_audit.py --run-dir backtest/output/task0183_prewar_1m_20260321_102941`
- Behavior that must remain unchanged:
- core runtime, backtest execution, and existing reports

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- Files expected to be created:
- `tools/loss_cluster_time_audit.py`
- `tests/test_loss_cluster_time_audit_tool.py`
- `backtest/output/task0183_prewar_1m_20260321_102941/loss_cluster_time_mgmt_audit.md`
- Files that must remain unchanged:
- `core/`
- `execution_layer/`
- `backtest/run_backtest.py`

## Risks / Regression Watch
- Possible failure modes:
- ticket identifiers may differ in type between artifacts and break joins
- older run directories may miss one of the expected CSV files
- Sensitive logic that needs extra review:
- event normalization for `ticket`, `time`, and `reason_code`
- Rollback or containment note:
- this slice is tool-only and can be reverted without touching strategy behavior

## Execution Notes
- Suggested implementation path:
- normalize ticket ids and timestamps
- build compact aggregate tables plus a small per-ticket time-management view
- write markdown beside the target run
- Code areas to inspect first:
- `backtest/output/task0183_prewar_1m_20260321_102941/backtest_trades.csv`
- `backtest/output/task0183_prewar_1m_20260321_102941/management_events.csv`
- `tools/build_execution_audit_digest.py`
- Important references:
- `TASK-0183`
- `TASK-0184`
- `docs/phaseTM_time_management_confirmation.md`

## Handoff Notes
- This task is registered by the hourly automation for the next smallest safe audit slice.
- If execution cannot finish, record the exact artifact or normalization blocker.

## Result
- Added `tools/loss_cluster_time_audit.py`.
- Added targeted coverage in `tests/test_loss_cluster_time_audit_tool.py`.
- Generated the audit artifact:
- `backtest/output/task0183_prewar_1m_20260321_102941/loss_cluster_time_mgmt_audit.md`
- Main findings from the isolated `TASK-0183` run:
- losses are concentrated in a few windows, led by `2026-02-09`
- the worst burst is a pure buy-side collapse (`15` trades, all `stop_loss`, no time-management protection)
- time-management does reduce damage when it engages, but it only touched a minority of trades
- stop-loss trades with moved SL averaged `-6.72`, versus `-21.67` when SL never moved

## Validation Result
- `python -m pytest -p no:cacheprovider -q tests/test_loss_cluster_time_audit_tool.py`
- Result: `1 passed`
- `python -m py_compile tools/loss_cluster_time_audit.py tests/test_loss_cluster_time_audit_tool.py`
- Result: passed
- `python tools/loss_cluster_time_audit.py --run-dir backtest/output/task0183_prewar_1m_20260321_102941`
- Result: markdown audit generated successfully
