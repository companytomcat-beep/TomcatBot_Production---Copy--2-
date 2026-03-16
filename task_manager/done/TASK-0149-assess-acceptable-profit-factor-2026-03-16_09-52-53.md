# TASK-0149

- ID: TASK-0149
- Title: Assess acceptable profit factor for the current trading bot
- Status: done
- Priority: medium
- Dependencies: []
- Created At: 2026-03-16 09:52:53
- Updated At: 2026-03-16 09:54:14

## Summary
- Determine a technically acceptable profit-factor range for the current bot using the project's own gate thresholds and recent evaluation context.

## Context
- The user asked what profit factor is acceptable for this bot.
- The repository already contains release, out-of-sample, and promotion gates with explicit thresholds.
- Recent task history also discusses when profit factor is statistically unreliable because of low trade counts.

## Scope
- In scope:
- Read gate thresholds and recent project notes tied to profit factor interpretation.
- Prepare a direct answer tailored to this bot.
- Out of scope:
- Changing strategy logic, thresholds, or configuration.

## Constraints
- Do not modify trading logic or risk configuration.
- Keep the answer short, direct, and in Persian.

## Assumptions
- "Profit factor" refers to the standard backtest metric already produced by this project.
- The user wants a practical acceptance range, not a generic textbook definition.

## Done Criteria
- [x] Relevant in-repo thresholds were reviewed.
- [x] A direct answer tailored to this bot was prepared.
- [x] Task manager was updated.
- [x] No unrelated files were changed.

## Validation
- Required checks:
- Verify current release and OOS gate thresholds.
- Verify any stricter promotion criterion in project docs.
- Before/after comparison required: no
- If yes, compare:
- Tests or commands to run:
- Read config and documentation files only.
- Behavior that must remain unchanged:
- All code and config behavior.

## Expected Output / Changed Files
- Files expected to change:
- task_manager/index.md
- task_manager/in_progress/TASK-0149-assess-acceptable-profit-factor-2026-03-16_09-52-53.md
- Files expected to be created:
- None
- Files that must remain unchanged:
- Trading code and configuration files.

## Risks / Regression Watch
- Possible failure modes:
- Giving a generic PF target that conflicts with this repo's actual gate design.
- Sensitive logic that needs extra review:
- None, this is an analysis-only task.
- Rollback or containment note:
- Revert task-manager-only metadata if needed.

## Execution Notes
- Suggested implementation path:
- Read gate profiles, promotion criteria, and recent analysis tasks.
- Important references:
- config/profiles/release_gate.yaml
- config/profiles/oos_gate.yaml
- docs/institutional_upgrade_taskboard.md
- task_manager/done/TASK-0141-review-usdjpy-shock-window-stat-realism-2026-03-15_11-46-18.md

## Handoff Notes
- This task is being executed in the current chat and should be closed in the same turn if analysis is completed.

## Result
- Current project minimum for release is `profit_factor >= 1.20`.
- Current out-of-sample and walk-forward minimum is effectively `profit_factor >= 1.0`.
- Promotion to a more trusted real-account stage is documented at `profit_factor >= 1.30`.
- Practical interpretation for this bot:
- Below `1.0`: unacceptable.
- Around `1.0` to `1.2`: only borderline and not good enough for release confidence.
- Around `1.2` to `1.3`: minimally acceptable for internal release if drawdown, trade count, and expectancy also pass.
- Around `1.3` to `1.6`: acceptable and reasonably healthy for this project.
- Above `1.6`: good.
- Any PF derived from a very small sample should not be treated as reliable quality evidence.
