# TASK-0193

- ID: TASK-0193
- Title: Audit blueprint re-arm and dedup keys on corrected burst
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0191, TASK-0192]
- Created At: 2026-03-21 20:05:32
- Updated At: 2026-03-21 20:10:35

## Summary
- Build a focused audit that reconstructs duplicate-control keys on the corrected `2026-02-09` USDJPY buy burst and proves why repeated `BUY` signals kept re-arming.

## Context
- `TASK-0192` proved the remaining failure moved upstream from time-management into repeated same-regime buy acceptance on `2026-02-09 12:15..15:45 UTC`.
- The current outputs show `15` consecutive accepted `BUY` signals with the same high-level signature, but the exact behavior of:
  - signal dedup cooldown
  - setup-family gating
  - global `max_open_trades`
  still needs a reproducible code-backed audit instead of ad-hoc shell inspection.

## Scope
- In scope:
- add a small diagnostic tool that reads an existing run and reconstructs:
  - accepted vs executed signals in a target window
  - dedup-key behavior
  - setup-family key behavior
  - inferred `max_open` saturation on skipped entries
- run the tool on `task0191_prewar_1m_20260321_181114`
- record the exact next safe slice for `TASK-0165`
- Out of scope:
- changing runtime duplicate controls
- rerunning the full month unless the audit is blocked by missing data

## Constraints
- Keep this slice diagnostic-only.
- Do not change strategy thresholds, profile values, or live/backtest execution behavior.
- Reuse the existing corrected run outputs.

## Assumptions
- The current run artifacts plus raw M15 data are sufficient to reconstruct the duplicate-control path.
- A reusable report is more valuable than another one-off shell summary.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted test for the new audit tool
- run the audit tool on the corrected `task0191` burst window
- Before/after comparison required: no
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider tests/test_blueprint_rearm_audit_tool.py -q`
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0191_prewar_1m_20260321_181114 --symbol USDJPY --timeframe M15 --start 2026-02-09T12:15:00+00:00 --end 2026-02-09T15:45:00+00:00 --output backtest/output/task0191_prewar_1m_20260321_181114/blueprint_rearm_audit.md`
- Behavior that must remain unchanged:
- runtime and backtest trade behavior

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- `task_manager/index.md`
- Files expected to be created:
- `tools/blueprint_rearm_audit.py`
- `tests/test_blueprint_rearm_audit_tool.py`
- `backtest/output/task0191_prewar_1m_20260321_181114/blueprint_rearm_audit.md`
- this task file
- Files that must remain unchanged:
- strategy modules
- active configs

## Risks / Regression Watch
- Possible failure modes:
- inferring skipped entries from accepted signals may be ambiguous when multiple signals share one timestamp
- ATR/bucket reconstruction could drift if the tool does not mirror the causal runtime window
- Sensitive logic that needs extra review:
- reconstruction of family buckets and open-position counts
- Rollback or containment note:
- this slice should remain report-only

## Execution Notes
- Suggested implementation path:
- reuse the corrected `task0191` run
- reconstruct the relevant keys directly from current contracts
- prove whether dedup/family gates had stable or unstable identities during the burst
- Code areas to inspect first:
- `core/signal_dedup.py`
- `core/strategy_blueprint/runtime_bridge.py`
- `backtest/run_backtest.py`
- Important references:
- `task_manager/done/TASK-0191-isolate-backtest-audit-summary-output-2026-03-21_18-03-06.md`
- `task_manager/done/TASK-0192-reaudit-loss-clusters-on-signal-bar-close-run-2026-03-21_19-02-21.md`

## Handoff Notes
- This task continues the critical `TASK-0165` thread with one observability-first slice.
- If execution cannot finish, the blocker and exact missing artifact must be recorded.

## Result
- Added the reusable audit tool:
- `tools/blueprint_rearm_audit.py`
- Added targeted regression coverage:
- `tests/test_blueprint_rearm_audit_tool.py`
- Generated the corrected-run burst report:
- `backtest/output/task0191_prewar_1m_20260321_181114/blueprint_rearm_audit.md`
- Main findings on `2026-02-09 12:15..15:45 UTC`:
- accepted blueprint `BUY` signals: `15`
- executed trades linked by signal time: `10`
- accepted-without-trade rows: `5`
- inferred max-open saturation rows: `5`
- unique effective dedup keys: `15 / 15`
- unique fallback dedup keys without `signal_id`: `1 / 15`
- unique setup-family keys: `15 / 15`
- This proves the burst was not surviving because duplicate controls were absent.
- It survived because both active identities stayed unstable:
- cooldown identity stayed unique per bar through timestamp-based `signal_id`
- family identity stayed unique per bar through absolute entry-price ATR buckets
- As a result, the repeated `BUY + D1_RANGE + Choppy_Wait + SET-READY + DISCOUNT` sequence kept re-arming until the global `max_open_trades` cap became the only visible brake.

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_blueprint_rearm_audit_tool.py -q`
- Result: `1 passed`
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0191_prewar_1m_20260321_181114 --symbol USDJPY --timeframe M15 --start 2026-02-09T12:15:00+00:00 --end 2026-02-09T15:45:00+00:00 --direction BUY --output backtest/output/task0191_prewar_1m_20260321_181114/blueprint_rearm_audit.md`
- Result: report generated successfully

## Risks / Limitations
- The max-open attribution is still an inference from trade-link absence plus reconstructed open-position count; the runtime does not currently persist a direct skip row for this exact path.
- This slice stayed diagnostic-only and intentionally did not change duplicate-control semantics.

## Follow-up
- Next safe slice: define one stable blueprint re-arm identity for duplicate controls, then validate whether the `2026-02-09` burst collapses before the global max-open cap without suppressing materially distinct setups elsewhere.
