# Task Template

- ID: TASK-0131
- Title: Complete remaining cleanup for TASK-0125
- Status: done
- Priority: high
- Dependencies: [TASK-0125]
- Created At: 2026-03-15 08:07:58
- Updated At: 2026-03-15 08:13:49

## Summary
- Finish the remaining cleanup required to close `TASK-0125` by removing residual legacy scoring and `ai` configuration references from active project files.

## Context
- `TASK-0125` was mostly completed but still had residual `adaptive_strictness_*`, `score_threshold_runtime_override`, and `MIN_AI_SCORE` references.
- The user asked to fully complete `TASK-0125`.

## Scope
- In scope:
- Remove residual legacy scoring keys from active config and profile files.
- Remove residual `MIN_AI_SCORE` references from active config/env-loading surfaces.
- Clean up active documentation references if they still describe removed active paths.
- Validate that no active code paths still reference the removed legacy scoring / `ai` surface.

- Out of scope:
- Historical/archive documents may remain if they are only preserved records.
- No broader config simplification beyond `TASK-0125`.

## Constraints
- Preserve current blueprint-driven runtime behavior.
- Keep edits limited to necessary cleanup.

## Assumptions
- Historical reports under `docs/` may not need deletion if they are archival and not part of active runtime/config surfaces.

## Done Criteria
- [x] Residual legacy scoring keys are removed from active config/profile files.
- [x] Residual `MIN_AI_SCORE` references are removed from active config/env-loading surfaces.
- [x] No active runtime/config code still depends on removed legacy scoring / `ai` surfaces.
- [x] `TASK-0125` can be moved to `done` with evidence recorded.

## Validation
- Required checks:
- Search for `adaptive_strictness`, `score_threshold_runtime_override`, and `MIN_AI_SCORE`
- Confirm active runtime path still uses `core/strategy_blueprint/runtime_bridge.py`
- Before/after comparison required: no
- Tests or commands to run:
- targeted search and config-load validation
- Results:
- active-surface grep returned no matches for removed legacy scoring / `ai` keys
- `python` config load smoke passed
- `pytest tests/test_strategy_blueprint_runtime_bridge.py -q` passed (`12 passed`)
- Behavior that must remain unchanged:
- blueprint runtime behavior

## Expected Output / Changed Files
- Files expected to change:
- `config/config.yaml`
- `core/config_loader.py`
- relevant files under `config/profiles/`
- `.env.example`
- `documentation/BOT_ARCHITECTURE.md`
- `documentation/PROJECT_CLEANUP.md`
- `documentation/strategy_review/14-project-diagrams.md`
- `task_manager/index.md`
- `task_manager/done/TASK-0125-remove-legacy-scoring-and-ai-config-path-2026-03-14_01-09-58.md`
- `task_manager/done/TASK-0131-complete-task-0125-cleanup-2026-03-15_08-08-00.md`

- Files expected to be created:
- `task_manager/done/TASK-0131-complete-task-0125-cleanup-2026-03-15_08-08-00.md`

- Files that must remain unchanged:
- unrelated runtime logic files

## Risks / Regression Watch
- Possible failure modes:
- removing a legacy key that some helper still reads indirectly
- Sensitive logic that needs extra review:
- config loading and profile merge behavior
- Rollback or containment note:
- keep cleanup isolated and search-verified

## Execution Notes
- Suggested implementation path:
- clean active config and env surfaces first, then profile files, then re-scan
- Code areas to inspect first:
- `config/config.yaml`
- `core/config_loader.py`
- `config/profiles/*.yaml`
- Important references:
- `task_manager/todo/TASK-0125-remove-legacy-scoring-and-ai-config-path-2026-03-14_01-09-58.md`

## Handoff Notes
- This task exists to finish and close `TASK-0125`.
