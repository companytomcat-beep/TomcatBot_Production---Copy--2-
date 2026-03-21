- ID: TASK-0186
- Title: Trace time-management non-engagement on 2026-02-09 USDJPY buy burst
- Status: done
- Priority: critical
- Dependencies: [TASK-0165, TASK-0185]
- Created At: 2026-03-21 13:04:49
- Updated At: 2026-03-21 13:10:41

## Summary
- Build a focused audit that reconstructs why the isolated USDJPY buy-loss burst on `2026-02-09` did not receive time-management protection in the active backtest path.

## Context
- `TASK-0185` proved the worst isolated loss burst is `2026-02-09 12:15..16:00 UTC`, with `15` buy trades, all ending at full stop-loss and no time-management protection.
- Manual inspection shows the open question is now narrower than strategy logic tuning: determine whether time-management never had permission to act, or whether it silently failed to engage.
- This slice continues the active `TASK-0165` root-cause audit without loosening any runtime gate.

## Scope
- In scope:
- add a repeatable audit tool for per-trade time-management path reconstruction
- generate one artifact for the isolated `task0183_prewar_1m_20260321_102941` run
- record the exact reason protection did or did not trigger on the burst tickets
- Out of scope:
- changing strategy thresholds
- modifying entry logic or stop-placement logic

## Constraints
- Keep the slice diagnostic-only unless a trivial and fully proven bug appears.
- Do not touch live profiles or the main strategy contract in this run.

## Assumptions
- The active backtest output plus raw M15 data is sufficient to reconstruct the relevant time-management decision path for the burst.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- `python -m pytest -p no:cacheprovider -q tests/test_time_mgmt_burst_audit_tool.py`
- `python -m py_compile tools/time_mgmt_burst_audit.py tests/test_time_mgmt_burst_audit_tool.py`
- one real run against `backtest/output/task0183_prewar_1m_20260321_102941`
- Before/after comparison required: no
- Tests or commands to run:
- see required checks
- Behavior that must remain unchanged:
- existing backtest and management logic must stay unchanged

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- Files expected to be created:
- `tools/time_mgmt_burst_audit.py`
- `tests/test_time_mgmt_burst_audit_tool.py`
- `backtest/output/task0183_prewar_1m_20260321_102941/time_mgmt_burst_audit.md`
- Files that must remain unchanged:
- strategy modules and runtime configuration

## Risks / Regression Watch
- Possible failure modes:
- reconstructed progress may diverge from runtime if the audit reads the wrong timeframe
- missing management-event linkage can hide partial behavior
- Sensitive logic that needs extra review:
- ticket normalization and entry-time alignment
- Rollback or containment note:
- keep all work in standalone tooling and task files

## Execution Notes
- Suggested implementation path:
- load trades, management events, and raw entry-timeframe candles
- reconstruct bar-by-bar age/progress for selected tickets
- render a concise report for the worst burst
- Code areas to inspect first:
- `execution_layer/time_management.py`
- `execution_layer/trade_guardian.py`
- `backtest/run_backtest.py`
- Important references:
- `backtest/output/task0183_prewar_1m_20260321_102941/loss_cluster_time_mgmt_audit.md`

## Handoff Notes
- If execution cannot finish, record the exact blocker and whether the missing piece is data shape, timeframe alignment, or event linkage.

## Result
- Added `tools/time_mgmt_burst_audit.py` to reconstruct per-ticket age, phase, progress in `R`, and management events inside a requested burst window.
- Added `tests/test_time_mgmt_burst_audit_tool.py` to lock the key contract:
- if a trade reaches protection while `abs(progress_r) < min_progress_r`, the report marks it as eligible to tighten
- if it reaches protection already outside that band, the report explains that no protect update was contractually allowed
- Generated artifact:
- `backtest/output/task0183_prewar_1m_20260321_102941/time_mgmt_burst_audit.md`
- Main finding for the isolated `2026-02-09 12:15..16:00 UTC` buy burst:
- only ticket `15` left grace
- ticket `15` entered protection at `2026-02-09T15:15:00+00:00` with progress `-0.735R`
- the active contract only tightens during protection when `abs(progress_r) < 0.2R`
- the other `14` burst trades never left grace at all
- comparator tickets `13` and `14` confirm protection does engage when a trade reaches the protection phase inside the tighten band
- Conclusion:
- the burst does not hide a silent time-management bug
- the next root-cause slice should move upstream to stop placement / initial-risk width and buy-side setup quality before the protection phase

## Validation Result
- `python -m pytest -p no:cacheprovider -q tests/test_time_mgmt_burst_audit_tool.py`
- Result: `1 passed`
- `python -m py_compile tools/time_mgmt_burst_audit.py tests/test_time_mgmt_burst_audit_tool.py`
- Result: passed
- `python tools/time_mgmt_burst_audit.py --run-dir backtest/output/task0183_prewar_1m_20260321_102941 --symbol USDJPY --timeframe M15 --start 2026-02-09T12:15:00+00:00 --end 2026-02-09T16:00:00+00:00 --grace-bars 12 --protection-bars 24 --hard-bars 48 --min-progress-r 0.2 --compare-ticket 13 14 --output backtest/output/task0183_prewar_1m_20260321_102941/time_mgmt_burst_audit.md`
- Result: passed
