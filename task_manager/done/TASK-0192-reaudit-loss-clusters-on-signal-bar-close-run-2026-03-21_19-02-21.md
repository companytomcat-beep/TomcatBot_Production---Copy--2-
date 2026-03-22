# TASK-0192

- ID: TASK-0192
- Title: Re-audit loss clusters on signal-bar-close USDJPY run
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0185, TASK-0186, TASK-0191]
- Created At: 2026-03-21 19:02:21
- Updated At: 2026-03-21 19:05:56

## Summary
- Re-run the loss-cluster and time-management audits on the corrected `signal_bar_close` USDJPY month to localize the remaining quality failure after the entry-anchor fix.

## Context
- `TASK-0191` proved the signal-to-fill geometry mismatch is no longer the dominant blocker on the isolated USDJPY month.
- The active critical thread is still `TASK-0165`, and its next safe slice is to inspect whether the corrected month still collapses in the same loss windows or shifted into a new failure pattern.
- Existing audit tools from `TASK-0185` and `TASK-0186` already cover the needed observability, so this slice should stay diagnostic-first unless the rerun exposes a trivial proven defect.

## Scope
- In scope:
- run `tools/loss_cluster_time_audit.py` on `backtest/output/task0191_prewar_1m_20260321_181114`
- identify the worst loss burst(s), dominant side(s), and time-management engagement pattern
- run `tools/time_mgmt_burst_audit.py` on the worst corrected-run burst
- compare the corrected-run findings against the earlier isolated baseline where useful
- record the next smallest safe root-cause slice for `TASK-0165`
- Out of scope:
- changing signal-generation thresholds
- changing time-management logic without a direct proven bug
- broad multi-symbol reruns

## Constraints
- Keep the slice diagnostic-only unless a small, fully proven defect is found.
- Do not modify live runtime behavior or shared dirty docs artifacts.
- Reuse the existing run outputs; do not rerun the month unless analysis proves missing data.

## Assumptions
- `backtest/output/task0191_prewar_1m_20260321_181114` contains the full trade and management artifacts needed for both audits.
- The corrected anchor path is already validated, so this slice can focus on strategy quality rather than execution geometry.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- run the two existing audit tools on the corrected `task0191` run
- inspect the generated markdown artifacts for the dominant burst and time-management explanation
- Before/after comparison required: yes
- If yes, compare:
- corrected `task0191` findings against the earlier isolated `task0183` loss-cluster and burst conclusions
- Tests or commands to run:
- `python tools/loss_cluster_time_audit.py --run-dir backtest/output/task0191_prewar_1m_20260321_181114`
- `python tools/time_mgmt_burst_audit.py --run-dir backtest/output/task0191_prewar_1m_20260321_181114 --symbol USDJPY --timeframe M15 --start <burst-start> --end <burst-end> --grace-bars 12 --protection-bars 24 --hard-bars 48 --min-progress-r 0.2 --output backtest/output/task0191_prewar_1m_20260321_181114/time_mgmt_burst_audit.md`
- Behavior that must remain unchanged:
- runtime, backtest execution semantics, and production profiles

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- `task_manager/index.md`
- Files expected to be created:
- `backtest/output/task0191_prewar_1m_20260321_181114/loss_cluster_time_mgmt_audit.md`
- `backtest/output/task0191_prewar_1m_20260321_181114/time_mgmt_burst_audit.md`
- this task file
- Files that must remain unchanged:
- strategy modules
- live configs
- `docs/trade_execution_audit_summary.md`

## Risks / Regression Watch
- Possible failure modes:
- the worst burst may shift relative to `TASK-0183`, so hard-coded comparator tickets may no longer apply
- management-event linkage may be sparse even when protection logic is functioning contractually
- Sensitive logic that needs extra review:
- burst-window selection from the corrected-run loss summary
- Rollback or containment note:
- this slice should stay artifact-only unless a clear runtime defect is proven

## Execution Notes
- Suggested implementation path:
- generate the corrected-run loss-cluster summary first
- select the largest new burst from that summary
- run the burst tracer on the selected window and compare with `TASK-0186`
- Code areas to inspect first:
- `backtest/output/task0191_prewar_1m_20260321_181114/backtest_trades.csv`
- `backtest/output/task0191_prewar_1m_20260321_181114/management_events.csv`
- `tools/loss_cluster_time_audit.py`
- `tools/time_mgmt_burst_audit.py`
- Important references:
- `task_manager/done/TASK-0185-build-loss-cluster-time-management-audit-2026-03-21_12-03-27.md`
- `task_manager/done/TASK-0186-trace-time-mgmt-non-engagement-on-2026-02-09-burst-2026-03-21_13-04-47.md`
- `task_manager/done/TASK-0191-isolate-backtest-audit-summary-output-2026-03-21_18-03-06.md`

## Handoff Notes
- This task continues the critical `TASK-0165` investigation with one measurement-only slice.
- If execution cannot finish, record the blocker and the exact missing artifact or ambiguity.

## Result
- Generated the corrected-run loss summary:
- `backtest/output/task0191_prewar_1m_20260321_181114/loss_cluster_time_mgmt_audit.md`
- Generated the corrected-run burst trace:
- `backtest/output/task0191_prewar_1m_20260321_181114/time_mgmt_burst_audit.md`
- Main findings versus the earlier isolated baseline from `TASK-0183`:
- `2026-02-09` remains the worst loss day, but its net loss improved from `-592.47` to `-466.69`.
- the worst buy-side burst shrank from `15` trades / `-427.06` to `10` trades / `-279.72`
- all `10` trades in the corrected worst burst still ended at `stop_loss`
- none of those `10` trades moved beyond the `12`-bar grace window, so time-management never had contractual permission to tighten
- same-run comparator tickets `14` and `15` prove protect updates still work after the anchor change, so the burst does not indicate a hidden time-management regression
- Stronger upstream pattern on the corrected run:
- `blueprint_candle_audit.csv` shows `15` consecutive accepted `BUY` signals from `2026-02-09 12:15` through `15:45` with the same signature:
- `EXECUTE_READY + BUY + D1_RANGE + Choppy_Wait + SET-READY + DISCOUNT`
- reconstructed open-position counts show only `10` of those `15` acceptances executed because the book was already at the `10`-position cap from `13:00` through `14:00`
- This shifts the next blocker further upstream:
- the remaining problem is repeated same-regime buy acceptance and re-arming under `D1_RANGE`, not time-management or signal/fill geometry

## Validation Result
- `python tools/loss_cluster_time_audit.py --run-dir backtest/output/task0191_prewar_1m_20260321_181114`
- Result: markdown audit generated successfully
- `python tools/time_mgmt_burst_audit.py --run-dir backtest/output/task0191_prewar_1m_20260321_181114 --symbol USDJPY --timeframe M15 --start 2026-02-09T12:15:00+00:00 --end 2026-02-09T15:45:00+00:00 --grace-bars 12 --protection-bars 24 --hard-bars 48 --min-progress-r 0.2 --compare-ticket 14 15 --output backtest/output/task0191_prewar_1m_20260321_181114/time_mgmt_burst_audit.md`
- Result: markdown burst audit generated successfully
- Additional inspection:
- reconstructed open-position counts for the `15` accepted buy signals in the burst window show `5` acceptances landed while `10` positions were already open, which strongly implies max-open saturation was the active scheduler brake on those rows

## Risks / Limitations
- The `max_open` interpretation is a strong inference from reconstructed open-position counts, not a direct skip-reason field tied to each accepted signal.
- This slice stayed diagnostic-only; it does not yet prove whether the repeated acceptances come from family-key granularity, state-machine re-arming, or another upstream contract.

## Follow-up
- Next safe slice: audit why the blueprint kept accepting consecutive `BUY + D1_RANGE + Choppy_Wait + SET-READY` signals on `2026-02-09 12:15..15:45`, and why setup-level duplication controls allowed the burst to keep re-arming until the global max-open cap became the only brake.
