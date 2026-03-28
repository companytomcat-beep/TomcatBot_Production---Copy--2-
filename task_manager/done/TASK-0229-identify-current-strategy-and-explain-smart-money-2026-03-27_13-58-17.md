- ID: TASK-0229
- Title: Identify current bot strategy and explain smart money
- Status: done
- Priority: low
- Dependencies: []
- Created At: 2026-03-27 13:58:17
- Updated At: 2026-03-27 14:02:55

## Summary
- Find the active strategy name from the current repository state and explain the meaning of smart money briefly.

## Context
- The user asked what the bot's current strategy is and what smart money means.
- The answer should be based on the current code and config, not old documentation alone.

## Scope
- In scope:
- Read active config, runtime entrypoint logs, and current strategy docs.
- Give a short Persian answer.
- Out of scope:
- Any code or config behavior changes.

## Constraints
- Do not modify trading logic.
- Keep the answer short, direct, and technical.

## Assumptions
- The default runtime reads `config/config.yaml` unless a separate profile is applied explicitly.
- Existing `blueprint_v2` profiles are available but are not the default active config unless merged at runtime.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Inspect `main.py`, `core/strategy_blueprint/runtime_bridge.py`, `config/config.yaml`, and current strategy review docs.
- Before/after comparison required: no
- If yes, compare:
- Tests or commands to run:
- `Get-Content main.py`
- `Get-Content core/strategy_blueprint/runtime_bridge.py`
- `Get-Content config/config.yaml`
- `Get-Content documentation/strategy_review/01-overview-and-current-strategy.md`
- Behavior that must remain unchanged:
- Repository behavior and trading logic.

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0229-identify-current-strategy-and-explain-smart-money-2026-03-27_13-58-17.md`
- Files expected to be created:
- This task file.
- Files that must remain unchanged:
- Strategy, runtime, and config files.

## Risks / Regression Watch
- Possible failure modes:
- Confusing the default active config with optional profile files.
- Sensitive logic that needs extra review:
- `config/config.yaml` and startup summary in `main.py`.
- Rollback or containment note:
- Only task-manager files are changed.

## Execution Notes
- Suggested implementation path:
- Verify the startup strategy summary, then compare with the current config and strategy review doc.
- Code areas to inspect first:
- `main.py`
- `core/strategy_blueprint/runtime_bridge.py`
- `config/config.yaml`
- Important references:
- `documentation/strategy_review/01-overview-and-current-strategy.md`

## Handoff Notes
- This task was completed in the current chat.
- Answer basis:
- Default runtime strategy label is `BLUEPRINT_ONLY`.
- Default config keeps `strategy_blueprint.enabled: true` with `engine_version: v1`.
- A separate prepared profile exists for `engine_version: v2_active`, but it is not the default config yet.
- If a later executor finds a launch-time profile merge or override, they should update the answer accordingly.
