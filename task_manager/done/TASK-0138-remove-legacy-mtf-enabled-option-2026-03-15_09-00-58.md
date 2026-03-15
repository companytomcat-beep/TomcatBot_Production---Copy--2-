# TASK-0138

- ID: TASK-0138
- Title: Remove legacy mtf_enabled option from config contract
- Status: done
- Priority: critical
- Dependencies: [TASK-0137]
- Created At: 2026-03-15 09:00:56
- Updated At: 2026-03-15 09:12:08

## Summary
- Remove the unused `strategy.mtf_enabled` option from the project config contract and stop exposing it in profiles/tests.

## Context
- The user explicitly requested root removal of the option, not just making it ineffective.
- Blueprint mode is the active strategy path and already has an inherent fixed multi-timeframe contract.
- Leaving the key in configs keeps misleading operators and reviewers.

## Scope
- In scope:
- Remove `mtf_enabled` from config model/tests/profiles/docs where it is part of the active config contract.
- Keep effective blueprint timeframe resolution intact after removal.
- Out of scope:
- Historical output artifacts under `backtest/output`.

## Constraints
- Do not break current blueprint runtime.
- Keep runtime/backtest callers working when old configs omit the key.

## Assumptions
- Blueprint fixed contract remains H4/H1/M15 on top of D1 context.
- Legacy single-timeframe mode is not the active project path.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Targeted tests for config contracts, defaults, and management timeframe behavior.
- Before/after comparison required: yes
- If yes, compare:
- Config resolution before and after removing `mtf_enabled`.
- Tests or commands to run:
- `python -m pytest tests/test_config_contracts.py tests/test_management_timeframe.py tests/test_mtf_config_defaults.py tests/test_mtf_data_fetch_smoke.py tests/test_mtf_required_bars.py tests/test_mtf_trend_state.py tests/test_signal_dedup.py tests/test_unified_timeframe_prefetch.py`
- `python backtest/run_backtest.py --help`
- `python backtest/run_backtest.py --days 2 --symbols USDJPY --run-id mtf_option_removal_smoke --output-dir backtest/output --config-path config/config.yaml`
- Behavior that must remain unchanged:
- Effective blueprint timeframe contract and management timeframe.

## Validation Results
- `python -m pytest ...` passed: 31 tests passed.
- `python backtest/run_backtest.py --help` passed and kept exact-range arguments.
- `python backtest/run_backtest.py --days 2 --symbols USDJPY ...` passed.
- Smoke report confirmed `run_metadata.timeframe=M15`, `entry_tf=M15`, `trend_tf=H4`, `confirm_tf=H1`, and no `mtf_enabled` field.

## Expected Output / Changed Files
- Files expected to change:
- core/config_loader.py
- core/mtf_utils.py
- core/signal_dedup.py
- main.py
- backtest/run_backtest.py
- tools/render_baseline_commands.py
- docs/config_contracts_matrix.md
- docs/feature_catalog_detailed.md
- tests/test_config_contracts.py
- tests/test_management_timeframe.py
- tests/test_mtf_config_defaults.py
- tests/test_mtf_data_fetch_smoke.py
- tests/test_mtf_required_bars.py
- tests/test_mtf_trend_state.py
- tests/test_signal_dedup.py
- tests/test_unified_timeframe_prefetch.py
- config/config.yaml
- config/profiles/*.yaml
- config/profiles/*/*.yaml
- task_manager/index.md
- Files expected to be created:
- task_manager/done/TASK-0138-remove-legacy-mtf-enabled-option-2026-03-15_09-00-58.md
- Files that must remain unchanged:
- core/strategy_blueprint/runtime_bridge.py

## Risks / Regression Watch
- Possible failure modes:
- Historical docs still mention `mtf_enabled` as part of old rollout notes.
- Sensitive logic that needs extra review:
- Any external script outside the tested Python/runtime paths that still parses old report/config keys.
- Rollback or containment note:
- Reintroduce compatibility shim only if a hidden caller still depends on the removed key.

## Execution Notes
- Suggested implementation path:
- Remove the key from the config model and active profiles, then update tests to reflect the new contract.
- Code areas to inspect first:
- core/config_loader.py
- config/profiles/
- tests/test_config_contracts.py
- Important references:
- task_manager/in_progress/TASK-0137-fix-blueprint-timeframe-contract-2026-03-15_08-59-34.md

## Handoff Notes
- Legacy single-timeframe fallback was removed from effective runtime/backtest contract.
- Active profiles no longer carry `mtf_enabled` or `local_structure_gate_skip_when_mtf_enabled`.
