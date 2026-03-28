# Task Record

- ID: TASK-0227
- Title: Diagnose backtest runtime bottleneck versus hardware limit
- Status: done
- Priority: high
- Dependencies: [TASK-0226]
- Created At: 2026-03-27 13:36:20
- Updated At: 2026-03-27 13:43:10

## Summary
- Determine whether the current backtest slowdown is mainly caused by hardware limits or by software architecture, then recommend the next workstream.

## Context
- The latest one-month `USDJPY` `v2_shadow` run took about `521` seconds.
- The user asked whether to continue strategy-gap analysis first, or to prioritize backtest speed, and whether a backtest-engine rewrite is necessary.

## Scope
- In scope:
- Read recent runtime evidence from current reports and run outputs.
- Read local hardware basics.
- Produce a direct technical recommendation.
- Out of scope:
- Any code change to the backtest engine.
- Long profiling or benchmark campaign.

## Constraints
- Keep the answer evidence-based and tied to current project data.
- No speculative rewrite recommendation without showing the dominant cause first.

## Assumptions
- Recent `v2_shadow` and earlier optimized runs are representative enough for a first decision.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Read the latest `v2_shadow` run result and at least one earlier run for comparison.
- Read local CPU and memory summary.
- Before/after comparison required: no
- Tests or commands to run:
- `Get-CimInstance Win32_Processor`
- `Get-CimInstance Win32_ComputerSystem`

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- Files expected to be created:
- None
- Files that must remain unchanged:
- Source code and config files

## Risks / Regression Watch
- Possible failure modes:
- Over-attributing the slowdown to hardware because `v2_shadow` runs both engines.
- Sensitive logic that needs extra review:
- Interpreting `v2_shadow` speed as live-path speed.

## Handoff Notes
- This task is registered for direct execution in the current chat.

## Result
- Local hardware is constrained in this session:
- Reported CPU exposure: `2` logical processors
- Reported RAM: about `4.29 GB`
- Hardware is therefore a real factor.
- But the slowdown is not explained by hardware alone:
- Earlier one-month `USDJPY` run in TASK-0159 took `170.46s` on the same general environment.
- The latest one-month `v2_shadow` run took about `521.2s`.
- That is roughly a `3.06x` increase, while the processed-bar count is still only `2208`.
- The code path itself confirms extra architectural overhead:
- `v2_shadow` is selected from config.
- `runtime_bridge.py` runs the `v2_shadow` path and builds `shadow_diff`.
- The latest run still serializes `2208` candle-audit rows with heavy per-row snapshots.

## Recommendation
- Priority should shift to runtime work before deeper strategy-gap work, because iteration time is now too expensive.
- Do **not** rewrite the full backtest engine first.
- First targets should be:
- stop using `v2_shadow` for every iteration and reserve it for narrow audits
- build a fast calibration profile on `v2_active`
- cache module outputs per timeframe bar instead of redoing full work on every `M15` bar
- avoid full JSON-heavy shadow telemetry unless explicitly enabled
- Only if these focused changes fail should the main backtest loop be redesigned more deeply.

## Validation Result
- Read local hardware via `Get-CimInstance`.
- Read `TASK-0159` for historical one-month runtime baseline.
- Read latest one-month `v2_shadow` report and runtime stats from:
- `backtest/output/task0226_v2_shadow_prewar_1m_phaseguard/backtest_report.json`
