# TASK-0277

- ID: TASK-0277
- Title: Close stale in_progress and obsolete todo tasks
- Status: done
- Priority: medium
- Dependencies: [TASK-0276]
- Created At: 2026-06-03 18:35:00
- Updated At: 2026-06-03 18:35:00

## Summary
- Housekeeping: move superseded tasks to `done`; keep only actionable open work in `todo`.

## Final Report
- Outcome summary: 13 tasks closed to `done`; 3 tasks remain in `todo` (0243, 0270, 0271); `in_progress` is empty.
- Closed from in_progress: TASK-0165, 0235, 0237, 0239, 0240, 0241.
- Closed from todo: TASK-0127, 0136, 0137, 0147, 0153, 0157, 0225.
- Kept open: TASK-0243 (documentation walkthrough), TASK-0270, TASK-0271.
- Changed files: task_manager only; no strategy code executed.
