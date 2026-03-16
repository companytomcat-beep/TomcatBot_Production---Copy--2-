# TASK-0154

- ID: TASK-0154
- Title: Explain the meaning of opportunity cluster for USDJPY analysis
- Status: done
- Priority: low
- Dependencies: []
- Created At: 2026-03-16 10:29:23
- Updated At: 2026-03-16 10:29:40

## Summary
- Explain what "opportunity cluster" or "opportunity wave" means in the recent USDJPY monthly-frequency analysis.

## Context
- The user asked what was meant by cluster or opportunity wave.
- Recent analysis used clustered same-direction event sequences to avoid overstating monthly opportunity count.

## Scope
- In scope:
- Clarify the analysis term and how it differs from raw signals and executed trades.
- Out of scope:
- Any code or config change.

## Constraints
- Keep the answer short, direct, and in Persian.
- Do not change strategy behavior.

## Assumptions
- The user is asking about the analysis heuristic used in the previous reply for `USDJPY`.

## Done Criteria
- [x] The cluster definition was explained clearly.
- [x] The difference between raw event, cluster, and executed trade was explained.
- [x] Task manager was updated.
- [x] No unrelated files were changed.

## Validation
- Required checks:
- Ensure the explanation matches the recent USDJPY clustering heuristic.
- Before/after comparison required: no
- If yes, compare:
- Tests or commands to run:
- None; explanation only.
- Behavior that must remain unchanged:
- All code and config behavior.

## Expected Output / Changed Files
- Files expected to change:
- task_manager/index.md
- task_manager/in_progress/TASK-0154-explain-opportunity-cluster-meaning-2026-03-16_10-29-23.md
- Files expected to be created:
- None
- Files that must remain unchanged:
- Strategy and analytics code.

## Result
- In this analysis, an opportunity cluster/wave means one continuous same-direction market move that keeps producing repeated nearby events.
- For counting, repeated same-direction events within short 15-minute spacing were compressed into one wave, so one move was not counted many times.
- Therefore:
- raw event = every accepted signal or block event timestamp
- cluster/wave = one compressed same-direction sequence of nearby events
- executed trade = actual order that entered the market
- One wave can create zero, one, or several executed trades depending on re-entry and blocking rules.
