- ID: TASK-0236
- Title: Explain session impact in current strategy
- Status: done
- Priority: low
- Dependencies: []
- Created At: 2026-03-27 15:52:36
- Updated At: 2026-03-27 15:55:38

## Summary
- Explain whether trading sessions matter in the current strategy and how different times of day affect trade generation and execution.

## Context
- The user asked whether the strategy gives importance to trading sessions and what their practical effect is on trades.
- The answer should distinguish between session-aware strategy logic and runtime time filters.

## Scope
- In scope:
- Inspect session-aware strategy code and runtime time-filter code.
- Give a concise Persian explanation based on current code.
- Out of scope:
- Any code or config changes outside task-manager bookkeeping.

## Constraints
- Keep the answer grounded in the current runtime path.
- Do not change production logic.

## Assumptions
- The current default runtime path is the blueprint-based path.

## Done Criteria
- [x] Session impact is explained accurately.
- [x] No unrelated code or config is changed.
- [x] Validation sources are recorded.
- [x] This task is closed with a final report.

## Validation
- Required checks:
- Read `config/config.yaml`, `signal_layers/time_filters.py`, `core/avandra_v9/sessions.py`, `core/avandra_v9/asia_core.py`, `core/avandra_v9/engine.py`, and `core/strategy_blueprint/runtime_bridge.py`.
- Before/after comparison required: no
- If yes, compare:
- Tests or commands to run:
- Read-only inspection commands only.
- Behavior that must remain unchanged:
- Runtime, strategy, and config behavior.

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0236-explain-session-impact-in-current-strategy-2026-03-27_15-52-36.md`
- Files expected to be created:
- This task file.
- Files that must remain unchanged:
- All production code and config files.

## Risks / Regression Watch
- Possible failure modes:
- Confusing the dormant time-filter layer with the active blueprint decision layer.
- Sensitive logic that needs extra review:
- Session-aware conditions in `AVANDRA` and `runtime_bridge`.
- Rollback or containment note:
- Only task-manager files are changed.

## Execution Notes
- Suggested implementation path:
- Read config flags, then trace the runtime session filter, then trace session-aware strategy scoring and hard gates.
- Code areas to inspect first:
- `signal_layers/time_filters.py`
- `core/avandra_v9/engine.py`
- `core/strategy_blueprint/runtime_bridge.py`
- Important references:
- `config/config.yaml`

## Final Report
- Outcome summary:
- The strategy is session-aware, but mainly through `AVANDRA` and some blueprint contracts, not through a clearly active global runtime time filter.
- Main findings:
- `config/config.yaml` enables `london` and disables `new_york` and `asia`, with `ignore_time_filters: false`.
- A generic runtime time-filter exists in `signal_layers/time_filters.py`, but the current runtime-path scan did not show an active call site in the blueprint execution path.
- `AVANDRA` materially uses sessions:
- It builds an `Asia` liquidity core from Tehran-local `03:30` to `09:00`.
- If Asia-window data is not available, the setup stays non-executable.
- It classifies the trigger into `ASIA`, `LONDON`, `PRE_NY`, `NY`, or `NONE`.
- `PRE_NY` gets an explicit score bonus of `15` points.
- In blueprint runtime, some contracts are session-hard-gated; for example, `WAIT_H4_RANGE` acceptance requires `ASIA`, otherwise it is rejected as `WAIT_H4_RANGE_NON_ASIA_KILLZONE`.
- Validation result:
- Reviewed `config/config.yaml`, `signal_layers/time_filters.py`, `core/avandra_v9/sessions.py`, `core/avandra_v9/asia_core.py`, `core/avandra_v9/engine.py`, and `core/strategy_blueprint/runtime_bridge.py`.
- Changed files:
- `task_manager/index.md`
- `task_manager/done/TASK-0236-explain-session-impact-in-current-strategy-2026-03-27_15-52-36.md`
- Follow-up or blocker:
- If you want, the next step is tracing the exact live call path to confirm whether the generic session filter is truly dormant or just wired indirectly through another layer.
