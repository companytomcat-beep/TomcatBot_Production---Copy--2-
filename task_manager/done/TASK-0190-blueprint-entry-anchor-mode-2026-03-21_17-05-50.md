# TASK-0190

- ID: TASK-0190
- Title: Add explicit blueprint entry-anchor mode
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0189]
- Created At: 2026-03-21 17:05:50
- Updated At: 2026-03-21 17:09:08

## Summary
- Add a config-controlled blueprint entry-anchor contract so calibration can switch from setup-level entry coordinates to signal-bar close for scheduled market execution.

## Context
- `TASK-0189` proved the active USDJPY calibration run has a systemic mismatch between blueprint-emitted entry coordinates and next-bar market fills.
- Existing project documentation still states market orders only and signal-candle-close entry semantics, so the next safe step is to make that contract explicit instead of silently relying on setup-zone midpoints.
- This slice must stay narrow and avoid a risky global behavior flip.

## Scope
- In scope:
- add an explicit blueprint entry-anchor config key
- wire the runtime bridge so signal-bar close can become the emitted entry anchor
- enable the new contract only on the isolated USDJPY calibration profile
- add targeted regression coverage and update task tracking
- Out of scope:
- changing live/global default config
- broad backtest reruns that would overwrite shared audit artifacts
- threshold tuning or trade-management changes

## Constraints
- Keep legacy behavior unchanged unless the new config is explicitly enabled.
- Do not touch unrelated strategy logic or the live default profile.
- Avoid validations that would overwrite user-modified shared report files.

## Assumptions
- `documentation/STRATEGY_GUIDE.md` and `documentation/BOT_ARCHITECTURE.md` remain valid references for the intended market-order contract.
- Targeted regression tests are sufficient for this slice because a new backtest run would overwrite the dirty shared audit summary file.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted pytest around runtime bridge entry anchoring
- syntax check for touched Python files
- Before/after comparison required: yes
- If yes, compare:
- legacy default blueprint entry behavior versus opt-in `signal_bar_close` behavior
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider -q tests/test_strategy_blueprint_runtime_bridge.py -k "entry_anchor or executable_signal or candle_audit"`
- `python -m py_compile core/config_loader.py core/strategy_blueprint/runtime_bridge.py core/strategy_blueprint/telemetry.py tests/test_strategy_blueprint_runtime_bridge.py`
- Behavior that must remain unchanged:
- default blueprint entry behavior when `entry_anchor_mode` is not set

## Expected Output / Changed Files
- Files expected to change:
- `core/config_loader.py`
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint/telemetry.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `config/profiles/usdjpy_single_symbol_calibration.yaml`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- `task_manager/index.md`
- Files expected to be created:
- this task file
- Files that must remain unchanged:
- live execution code
- global default profile

## Risks / Regression Watch
- Possible failure modes:
- signal-bar close anchoring could lower RR and suppress setups if enabled on the wrong profile
- new config could be silently ignored if validation coverage is too narrow
- Sensitive logic that needs extra review:
- ghost SL bundle entry wiring
- emitted-signal telemetry fields used by existing audit tooling
- Rollback or containment note:
- remove the new config key from the calibration profile and keep default `SETUP_ENTRY`

## Execution Notes
- Suggested implementation path:
- add config key with a conservative legacy default
- resolve signal-bar close from the configured entry timeframe only when explicitly enabled
- surface the chosen anchor mode in emitted telemetry for future audits
- Code areas to inspect first:
- `core/config_loader.py`
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint/orchestrator.py`
- `core/strategy_blueprint/telemetry.py`
- Important references:
- `task_manager/done/TASK-0189-quantify-blueprint-entry-fill-contract-mismatch-2026-03-21_16-04-01.md`
- `documentation/STRATEGY_GUIDE.md`
- `documentation/BOT_ARCHITECTURE.md`

## Handoff Notes
- This task continues the open `TASK-0165` execution-contract audit with a narrow opt-in implementation slice.
- If validation shows default behavior changed unexpectedly, stop and record the regression instead of widening the rollout.

## Result
- Added `strategy_blueprint.entry_anchor_mode` with explicit modes:
- `SETUP_ENTRY` for legacy setup-level behavior
- `SIGNAL_BAR_CLOSE` for market-order-aligned emitted entries
- Wired the runtime bridge to resolve the last closed entry-timeframe candle close when `SIGNAL_BAR_CLOSE` is enabled.
- Surfaced the chosen anchor mode in emitted telemetry and candle-audit rows.
- Enabled `signal_bar_close` only in `config/profiles/usdjpy_single_symbol_calibration.yaml`.
- Legacy default behavior remains unchanged when the key is absent.

## Validation Result
- `python -m pytest -p no:cacheprovider -q tests/test_strategy_blueprint_runtime_bridge.py -k "entry_anchor or executable_signal or candle_audit"`
- Result: `3 passed`
- `python -m py_compile core/config_loader.py core/strategy_blueprint/runtime_bridge.py core/strategy_blueprint/telemetry.py tests/test_strategy_blueprint_runtime_bridge.py`
- Result: passed
- `python - <<'PY' ... ConfigLoader().load('config/profiles/usdjpy_single_symbol_calibration.yaml') ...`
- Result: profile loads and resolves `entry_anchor_mode = signal_bar_close`

## Risks / Limitations
- No new backtest was run in this slice because `docs/trade_execution_audit_summary.md` was already dirty in the worktree and a backtest would overwrite that shared artifact.
- The new contract is only enabled on the isolated USDJPY calibration profile until a rerun proves the quality/mismatch impact.

## Follow-up
- Next safe slice: make execution-audit summary output non-destructive or isolate it per run, then rerun the USDJPY calibration month with `signal_bar_close` and compare:
- mismatch counts from `signal_fill_contract_summary.md`
- trade count / profit factor / drawdown versus `TASK-0183` baseline
