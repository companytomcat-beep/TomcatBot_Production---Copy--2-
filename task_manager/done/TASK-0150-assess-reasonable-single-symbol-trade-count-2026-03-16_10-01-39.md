# TASK-0150

- ID: TASK-0150
- Title: Assess reasonable single-symbol trade count for the current bot
- Status: done
- Priority: medium
- Dependencies: []
- Created At: 2026-03-16 10:01:40
- Updated At: 2026-03-16 10:01:57

## Summary
- Determine what trade count is minimally acceptable and reasonably interpretable for one symbol in this project.

## Context
- The user asked how many trades are reasonable when evaluating one symbol.
- The repository already defines trade-count thresholds in release, out-of-sample, and promotion gates.
- Recent tasks also note when expectations like 80 trades are incompatible with current one-symbol shock-window structure.

## Scope
- In scope:
- Review in-repo thresholds and recent single-symbol notes.
- Provide a direct answer tailored to this bot.
- Out of scope:
- Any logic, config, or threshold changes.

## Constraints
- Keep the answer short, direct, and in Persian.
- Do not modify strategy or risk behavior.

## Assumptions
- The question refers to judging backtest quality on a single symbol, not basket-level deployment.

## Done Criteria
- [x] Trade-count thresholds in repo were reviewed.
- [x] A direct single-symbol answer was prepared.
- [x] Task manager was updated.
- [x] No unrelated files were changed.

## Validation
- Required checks:
- Verify release, OOS, and promotion trade-count thresholds.
- Verify recent task notes about the 16-day single-symbol shock window.
- Before/after comparison required: no
- If yes, compare:
- Tests or commands to run:
- Read-only inspection of docs and config.
- Behavior that must remain unchanged:
- All code and config behavior.

## Expected Output / Changed Files
- Files expected to change:
- task_manager/index.md
- task_manager/in_progress/TASK-0150-assess-reasonable-single-symbol-trade-count-2026-03-16_10-01-39.md
- Files expected to be created:
- None
- Files that must remain unchanged:
- Strategy, execution, and risk files.

## Risks / Regression Watch
- Possible failure modes:
- Giving a basket-level threshold as if it were valid for one symbol.
- Sensitive logic that needs extra review:
- None, this is analysis only.
- Rollback or containment note:
- Revert task-manager metadata only if needed.

## Execution Notes
- Important references:
- config/profiles/release_gate.yaml
- config/profiles/oos_gate.yaml
- docs/institutional_upgrade_taskboard.md
- task_manager/done/TASK-0141-review-usdjpy-shock-window-stat-realism-2026-03-15_11-46-18.md
- task_manager/done/TASK-0143-find-shock-window-trade-throughput-bottleneck-2026-03-15_12-10-03.md

## Result
- For this project, `10` trades is only a very weak out-of-sample minimum.
- `20` trades is the current release-gate floor, so it is the minimum acceptable count for a basic single-symbol judgment.
- A more reasonable single-symbol count is about `30` to `50` trades; below that, PF and expectancy can swing too easily.
- `50` to `80` trades is a good confidence band for one symbol.
- `80+` trades is appropriate for stronger promotion-style decisions, but expecting `80` trades from a strict one-symbol 16-day shock window is structurally unrealistic in the current bot.
