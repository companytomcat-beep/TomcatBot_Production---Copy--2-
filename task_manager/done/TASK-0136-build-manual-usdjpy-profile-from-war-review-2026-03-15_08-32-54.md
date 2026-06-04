# TASK-0136

- ID: TASK-0136
- Title: Build manual USDJPY profile from fixed-window review
- Status: done
- Priority: high
- Dependencies: [TASK-0135]
- Created At: 2026-03-15 08:32:54
- Updated At: 2026-06-03 18:30:00

## Summary
- Build a manual USDJPY symbol profile using the evaluation framework rather than only profit factor.

## Context
- The current suggestion tool uses only trades and profit factor.
- The first production-worthy profile should be based on the richer evaluation table and the two fixed windows.

## Scope
- In scope:
- Review baseline/shock outputs for USDJPY.
- Define manual overrides for risk/spread/RR or other symbol-specific controls.
- Document the rationale.
- Out of scope:
- Bulk rollout to all symbols.

## Constraints
- Keep the first manual profile narrow and evidence-based.
- Do not generalize from one symbol without explicit data.

## Assumptions
- Both fixed-window runs are available.
- The chosen profile will be stored as a targeted symbol override, not a global strategy change.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Compare baseline and shock reports for USDJPY against the evaluation framework.
- Before/after comparison required: yes
- If yes, compare:
- Pre-profile versus manual-profile reasoning and parameter choices.
- Tests or commands to run:
- Optional follow-up single-symbol validation run if the profile is changed.
- Behavior that must remain unchanged:
- Other symbols' profiles.

## Expected Output / Changed Files
- Files expected to change:
- config/profiles/profiled_15.yaml
- docs/symbol_profile_workflow.md
- task_manager/index.md
- Files expected to be created:
- task_manager/done/TASK-0136-build-manual-usdjpy-profile-from-war-review-2026-03-15_08-32-54.md
- Files that must remain unchanged:
- tools/suggest_symbol_profiles.py

## Risks / Regression Watch
- Possible failure modes:
- Overfitting profile values to one short shock window.
- Sensitive logic that needs extra review:
- Symbol-specific risk and spread overrides.
- Rollback or containment note:
- Keep changes limited to USDJPY block for easy reversion.

## Execution Notes
- Suggested implementation path:
- Use the framework to derive a conservative first-pass profile, then validate with one follow-up run if feasible.
- Code areas to inspect first:
- config/profiles/profiled_15.yaml
- documentation/strategy_review/12-backtest-evaluation-framework.md
- Important references:
- backtest/output/<RUN_ID_BASELINE>/backtest_report.json
- backtest/output/<RUN_ID_SHOCK>/backtest_report.json

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.
- If the executor cannot complete the task, the blocker and exact technical reason must be recorded.


## Closure (2026-06-03)
- Status changed to **done** during TASK-0277 housekeeping on branch cursor.
- Note: Superseded by config/profiles/usdjpy_single_symbol_calibration.yaml (TASK-0183).
