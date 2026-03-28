- ID: TASK-0238
- Title: Explain Asia liquidity core
- Status: done
- Priority: low
- Dependencies: []
- Created At: 2026-03-27 16:10:49
- Updated At: 2026-03-27 16:12:02

## Summary
- Explain the meaning of Asia liquidity core in the current strategy and how it is used by the setup engine.

## Context
- The user asked what Asia liquidity core means.
- The answer should be based on the current AVANDRA implementation.

## Scope
- In scope:
- Read the Asia-core builder and the AVANDRA usage points.
- Explain the concept in concise Persian.
- Out of scope:
- Any production code or config change.

## Constraints
- Keep the answer short and technical.
- Do not change runtime logic.

## Assumptions
- The active meaning of Asia liquidity core is the one implemented in `core/avandra_v9/asia_core.py`.

## Done Criteria
- [x] The concept is explained accurately.
- [x] No unrelated code or config is changed.
- [x] Validation sources are recorded.
- [x] This task is closed with a final report.

## Validation
- Required checks:
- Read `core/avandra_v9/asia_core.py` and relevant usage lines in `core/avandra_v9/engine.py`.
- Before/after comparison required: no
- If yes, compare:
- Tests or commands to run:
- Read-only inspection commands only.
- Behavior that must remain unchanged:
- Runtime and strategy behavior.

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0238-explain-asia-liquidity-core-2026-03-27_16-10-49.md`
- Files expected to be created:
- This task file.
- Files that must remain unchanged:
- All production code and config files.

## Risks / Regression Watch
- Possible failure modes:
- Confusing Asia core with the whole Asia session range.
- Sensitive logic that needs extra review:
- How `core_high/core_low` are later used for sweep detection and target selection.
- Rollback or containment note:
- Only task-manager files are changed.

## Execution Notes
- Suggested implementation path:
- Explain the time window, calculation method, and where the result is used in AVANDRA.
- Code areas to inspect first:
- `core/avandra_v9/asia_core.py`
- `core/avandra_v9/engine.py`
- Important references:
- `core/avandra_v9/engine.py`

## Final Report
- Outcome summary:
- Asia liquidity core was explained from the current implementation.
- Main findings:
- It is a compact statistical core of the Asia-session M15 closes for the current Tehran day.
- The time window is Tehran `03:30` to `09:00`.
- It computes `core_low` from percentile `15`, `core_high` from percentile `85`, and `core_mid` as their midpoint.
- It also keeps the full Asia-session extremes as `asia_high` and `asia_low`.
- AVANDRA uses these values as a reference box for sweep detection and as near targets.
- Validation result:
- Reviewed `core/avandra_v9/asia_core.py` and the usage lines in `core/avandra_v9/engine.py`.
- Changed files:
- `task_manager/index.md`
- `task_manager/done/TASK-0238-explain-asia-liquidity-core-2026-03-27_16-10-49.md`
- Follow-up or blocker:
- If needed, the next explanation can cover the difference between `asia_core` and the full `asia_high/asia_low` range in one concrete chart example.
