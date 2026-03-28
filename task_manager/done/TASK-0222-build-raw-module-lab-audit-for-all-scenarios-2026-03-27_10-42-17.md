- ID: TASK-0222
- Title: Build raw module lab audit for all synthetic scenarios
- Status: done
- Priority: critical
- Dependencies: [TASK-0219, TASK-0220, TASK-0221]
- Created At: 2026-03-27 10:42:17
- Updated At: 2026-03-27 11:07:12

## Summary
- Build a raw-data laboratory harness that feeds synthetic candle data directly into the four real module engines and verifies expected outputs for all existing blueprint v2 scenarios.

## Context
- The current v2 lab proves fusion behavior given adapted module outputs, but it does not prove that the real engines themselves produce those outputs from raw data.
- The user explicitly requested raw synthetic scenarios to be fed directly into the modules so we can gain confidence in the internal behavior of ITEE, AVANDRA, Ghost SL, and Wall Hunter.
- This task extends the synthetic audit from contract-level validation to engine-level validation.

## Scope
- In scope:
  - Design raw synthetic fixtures for the existing scenario catalog.
  - Run the real public engine entrypoints of the four modules against those fixtures.
  - Compare actual engine outputs with scenario-level expectations.
  - Produce a machine-readable and human-readable audit report.
- Out of scope:
  - Historical backtests.
  - Rewriting module logic unless a clear bug is found during this audit.

## Constraints
- Keep production runtime behavior unchanged.
- Prefer new laboratory tooling and tests over invasive code changes.
- Reuse existing public engine entrypoints and avoid hidden internal shortcuts.

## Assumptions
- A deterministic subset of raw synthetic scenarios is sufficient to validate module behavior before further historical diagnosis.
- Some scenarios may need scenario-specific raw fixtures per module rather than one universal candle pack.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
  - Raw lab tool runs end-to-end.
  - Audit report is generated in JSON, CSV, and Markdown.
  - Tests cover scenario pack and report generation.
- Before/after comparison required: yes
- If yes, compare:
  - Expected engine outputs vs actual engine outputs for all scenarios.
- Tests or commands to run:
  - Targeted pytest for the raw lab tool and raw scenario pack.
- Behavior that must remain unchanged:
  - v1 and v2 active runtime behavior.

## Expected Output / Changed Files
- Files expected to change:
  - task_manager/index.md
- Files expected to be created:
  - core/strategy_blueprint_v2/raw_scenario_pack.py
  - tools/blueprint_v2_raw_module_lab_audit.py
  - tests/test_blueprint_v2_raw_module_lab_audit_tool.py
- Files that must remain unchanged:
  - config/config.yaml
  - main.py
  - backtest/run_backtest.py

## Risks / Regression Watch
- Possible failure modes:
  - Synthetic raw fixtures may not robustly hit the intended module state.
  - Some module engines may require additional deterministic scaffolding.
- Sensitive logic that needs extra review:
  - Time/session handling in AVANDRA.
  - Gap handling in Ghost.
  - Trend classification thresholds in ITEE.
- Rollback or containment note:
  - Keep all work isolated to new laboratory files unless a clear bug is proven.

## Execution Notes
- Suggested implementation path:
  - Inspect public engine entrypoints and existing golden fixtures.
  - Build a reusable raw scenario catalog.
  - Run module-by-module audits and persist findings.
- Code areas to inspect first:
  - core/itee/engine.py
  - core/avandra_v9/engine.py
  - core/sl_finder_ghost/protocol.py
  - core/wall_hunter/engine.py
- Important references:
  - TASK-0219
  - TASK-0220
  - TASK-0221

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.
- If the executor cannot complete the task, the blocker and exact technical reason must be recorded.

## Result
- Raw-data laboratory harness was implemented and executed against all 15 base blueprint v2 scenarios.
- Audit outputs were generated at:
  - `backtest/output/task0222_blueprint_v2_raw_module_lab_audit/blueprint_v2_raw_module_lab_audit.json`
  - `backtest/output/task0222_blueprint_v2_raw_module_lab_audit/blueprint_v2_raw_module_lab_audit.csv`
  - `backtest/output/task0222_blueprint_v2_raw_module_lab_audit/blueprint_v2_raw_module_lab_audit.md`
- Final audit summary:
  - `15` scenarios
  - `12` defensible
  - `3` non-defensible
- Confirmed gaps found by raw-engine audit:
  - `Ghost` fallback scenarios to `H1` and `H4` are not realized by the current protocol; real output still selects `M15`.
  - `Wall Hunter` bullish continuation scenario still falls back to `FALLBACK_TO_HIGHEST_SCORE_POOL` instead of emitting a strong bullish continuation path.
- Confirmed strengths found by raw-engine audit:
  - `ITEE` raw scenarios for bullish trend, bearish trend, bullish pullback, and range probe all matched the intended direction and entry reasons.
  - `AVANDRA` raw scenarios for healthy trend, no-trigger, equilibrium low-volume, equilibrium healthy-volume, and missing-delta all matched expected engine behavior.
  - `Ghost` raw scenarios for primary `M15` stop and explicit data-error guard matched expectations.
  - `Wall Hunter` raw multi-target bearish continuation scenario matched expectations.

## Changed Files
- `core/strategy_blueprint_v2/raw_scenario_pack.py`
- `tools/blueprint_v2_raw_module_lab_audit.py`
- `tests/test_blueprint_v2_raw_module_lab_audit_tool.py`
- `task_manager/index.md`
