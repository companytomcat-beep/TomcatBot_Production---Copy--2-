# TASK-0278

- ID: TASK-0278
- Title: Level 2 repo structure cleanup
- Status: done
- Priority: medium
- Dependencies: [TASK-0277]
- Created At: 2026-06-04 05:40:00
- Updated At: 2026-06-04 05:40:00

## Summary
- Flatten config archive paths, archive old docs, clean runtime scratch, remove empty ai_engine, simplify .env.example, add PROJECT_MAP and docs README.

## Final Report
- Outcome summary: Level 2 complete on branch `cursor`; no strategy code changed.
- Main findings: ~50 docs moved to `docs/archive/`; 13 operational docs remain in `docs/`; nested `tuning/tuning` and `institutional/institutional` flattened.
- Validation result: No pytest run (structure-only); open tasks unchanged (0243, 0270, 0271).
- Changed files: config/archive paths, docs/, docs/archive/, runtime scratch removals, .env.example, PROJECT_MAP.md, task_manager.
- Follow-up: Level 3 only if refactoring away from signal_layers/analytic_layers; or execute open tasks 0243/0270/0271.
