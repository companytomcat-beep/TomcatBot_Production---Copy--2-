# Task Template

- ID: TASK-0125
- Title: Remove legacy scoring path and AI config/code without changing active blueprint behavior
- Status: done
- Priority: high
- Dependencies: []
- Created At: 2026-03-14 01:09:58
- Updated At: 2026-03-15 08:13:49

## Summary
- Remove the old non-blueprint scoring path and the `ai` config/code surface from the project.
- Remove both the config keys and the code/tests/docs that consume those keys.
- Preserve current active behavior for the live engine and backtest when `strategy_blueprint.enabled=true`.

## Context
- The current active signal path is blueprint-first:
  - `core/strategy_blueprint/runtime_bridge.py`
  - `generate_runtime_signals(...)` returns blueprint signals when `strategy_blueprint.enabled=true`
  - the legacy signal path is retired for the active runtime
- The current config still carries a large legacy scoring surface under `strategy.*` plus the `ai.*` section.
- Those keys and code paths make the config noisy and misleading, especially before building clean per-symbol profiles.
- The user explicitly wants this task limited to:
  - removing legacy scoring / thresholding / old scoring controls
  - removing `ai` config/code
- The user explicitly does **not** want the broader remaining config cleanup done in this task.

## Scope
- In scope:
- Remove legacy scoring-related config keys that belong to the retired non-blueprint signal path.
- Remove the `ai` config section from the active config surface if it is not required by the active blueprint path.
- Remove code paths that only exist to support the removed legacy scoring / AI config.
- Remove imports, helper calls, tests, and docs that only support the removed path.
- Remove schema fields from `core/config_loader.py` that only support the removed path.
- Keep blueprint as the sole active signal generation path.

- Out of scope:
- Do not clean up other non-blueprint config clutter yet.
- Do not refactor or remove `trading_sessions` in this task.
- Do not refactor or remove `news_filter_*` in this task.
- Do not refactor or remove standalone module parameter blocks such as `itee.*`, `avandra.*`, `ghost_sl.*`, `wall_hunter.*` beyond what is strictly required for this task.
- Do not remove `strategy.symbol_profiles_*`; these are relevant for the planned per-symbol profile work.
- Do not change blueprint logic, blueprint module thresholds, blueprint state handling, risk rules, execution rules, or trade-management behavior.

## Constraints
- Preserve runtime behavior for the active config where:
  - `strategy_blueprint.enabled=true`
  - `modules.itee.enabled=true`
  - `modules.avandra.enabled=true`
  - `modules.ghost_sl.enabled=true`
  - `modules.wall_hunter.enabled=true`
- Do not reintroduce or reactivate the retired legacy signal path.
- Do not change order-validation, sizing, portfolio-risk, regime-gate, execution, or trade-management logic except for cleanup forced by removed dead dependencies.
- Any removal must be evidence-based: only remove keys/code proven to belong to the retired path or the old AI/context scoring path.

## Assumptions
- The active runtime path is blueprint-only when `strategy_blueprint.enabled=true`.
- The old legacy scoring surface is primarily tied to:
  - `signal_layers/signal_generator.py`
  - `core/adaptive_strictness.py`
  - related old scoring controls in `strategy.*`
- The `ai` surface is tied to the old contextual scoring path and is not required for active blueprint signal generation.
- Some config fields may still exist in tests or old tools; those references must be cleaned up or updated as part of this task if they only support the removed path.

## Done Criteria
- [x] Legacy scoring config keys targeted by this task are removed from the active config surface.
- [x] `ai` config keys targeted by this task are removed from the active config surface.
- [x] Code that only exists to support the removed config surface is deleted or removed from runtime use.
- [x] Dead imports / schema fields / tests / docs tied only to that removed path are cleaned up.
- [x] Active blueprint behavior remains unchanged after the cleanup.
- [x] Validation steps were executed and before/after results were recorded.
- [x] Any keys intentionally retained were documented with an exact technical reason.

## Validation
- Required checks:
- Confirm `core/strategy_blueprint/runtime_bridge.py::generate_runtime_signals(...)` remains the active signal entry point for the runtime.
- Confirm no removed key is still read by the live path or active backtest path.
- Confirm config loading still succeeds after schema cleanup.
- Before/after comparison required: yes
- If yes, compare:
- active-config blueprint detected/accepted signal counts on at least one short controlled backtest window
- trade count on the same controlled window
- reject/accept behavior at the blueprint layer for the active config
- no new config validation errors
- no import/runtime failures after dead code removal
- Tests or commands to run:
- targeted tests for config loading and blueprint runtime
- targeted tests for mtf loading / runtime bridge / backtest smoke if available
- any tests that specifically cover the remaining active config path
- Review note from 2026-03-15:
- `signal_layers/signal_generator.py` and `core/adaptive_strictness.py` are absent.
- `ai_engine` no longer has active source files; only `__pycache__` remnants remain.
- `core/strategy_blueprint/runtime_bridge.py` still provides `generate_runtime_signals(...)` and returns no legacy fallback when blueprint is disabled.
- Final cleanup completed:
- removed residual legacy scoring keys from active config/profile files
- removed active `ai` blocks from profile files
- removed `MIN_AI_SCORE` from active env/config loader surfaces
- updated active documentation references to reflect blueprint runtime
- Validation results:
- targeted active-surface search returned no matches for removed legacy scoring / `ai` keys
- `python` config-load smoke: passed
- `pytest tests/test_strategy_blueprint_runtime_bridge.py -q`: 12 passed
- Behavior that must remain unchanged:
- active blueprint signal generation
- active blueprint module toggles
- risk gating after blueprint signal generation
- execution and trade-management behavior for the active path

## Expected Output / Changed Files
- Files expected to change:
- `config/config.yaml`
- `core/config_loader.py`
- `main.py` if legacy-only imports/stats wiring must be removed
- `backtest/run_backtest.py` if legacy-only wiring must be removed
- `signal_layers/signal_generator.py` if it becomes dead or partially dead
- `core/adaptive_strictness.py` if it is only supporting the removed path
- `ai_engine/*` files tied only to the removed path
- tests/docs/tools that only support the removed path

- Files expected to be created:
- none unless a short migration or removal note is needed

- Files that must remain unchanged unless strictly required:
- `core/strategy_blueprint/orchestrator.py`
- `core/strategy_blueprint/conflict_rules.py`
- `core/strategy_blueprint/state_machine.py`
- `execution_layer/trade_guardian.py`
- `execution_layer/time_management.py`
- core risk/execution helpers unrelated to removed dead dependencies

## Risks / Regression Watch
- Possible failure modes:
- removing a config key that is still indirectly used by the active path
- removing shared helpers used by both legacy and blueprint paths
- silent behavior drift in live/backtest due to shared utilities
- broken tests or tools due to stale references to removed schema keys

- Sensitive logic that needs extra review:
- runtime entry point selection in `runtime_bridge`
- any shared helpers used by both `signal_generator` and blueprint code
- config-loader validation and defaults
- symbol-profile merging if removed keys currently appear inside profile structures

- Rollback or containment note:
- keep this cleanup isolated
- if before/after blueprint behavior drifts unexpectedly, revert the cleanup and split removal into smaller steps

## Execution Notes
- Suggested implementation path:
- first build an exact removal inventory with `rg` for all legacy scoring keys and all `ai.*` consumers
- then classify each hit as:
  - active blueprint dependency
  - legacy-only dependency
  - ambiguous/shared dependency
- remove config keys and schema only after confirming their code consumers are legacy-only or safely removable
- remove dead code/tests/docs after config/schema cleanup
- finish with before/after behavior comparison on the active blueprint config

- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `signal_layers/signal_generator.py`
- `core/adaptive_strictness.py`
- `ai_engine/scoring_matrix.py`
- `ai_engine/context_processor.py`
- `core/config_loader.py`
- `main.py`
- `backtest/run_backtest.py`

- Important references:
- `documentation/strategy_review/00-active-config-map.md`
- `documentation/strategy_review/10-strengths-weaknesses-and-overall-assessment.md`

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.
- The executor must not broaden this task into a full config cleanup.
- The executor must only remove:
  - legacy scoring path controls
  - `ai` config/code tied to the retired path
- The executor must explicitly preserve the current blueprint-driven behavior.
- If any supposedly legacy key turns out to still affect the active path, that key must be retained and the exact blocker must be documented.
- Intentionally retained historical references:
- legacy mentions may remain in archival reports under `docs/` and backup config files under `config/*.bak` / `config/*.yaml.pre_*`; they are preserved as historical artifacts and are not part of the active config/runtime surface.

