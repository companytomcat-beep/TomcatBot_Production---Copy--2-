# TASK-0118

- ID: TASK-0118
- Title: Unify config contracts and feature-flag clarity
- Status: done
- Priority: medium
- Dependencies: [TASK-0112]
- Created At: 2026-03-12 10:44:29
- Updated At: 2026-03-13 06:47:36

## Summary
- Multiple flag namespaces can cause operator confusion and unintended runtime modes.
- Goal: define and enforce clear config contracts for strategy/module activation.

## Done Criteria
- [x] Publish a matrix of activation keys and precedence rules.
- [x] Startup summary logs all critical mode flags in one concise line block.
- [x] Add config-loading tests for conflicting combinations.
- [x] Provide operator cheatsheet for safe runtime switching.

## Progress Notes
- Added centralized config-contract resolver:
  - `core/config_loader.py`
  - functions: `resolve_config_contracts` + `render_config_contract_summary`
- Wired startup contract summary block into runtime startup:
  - `main.py`
  - log prefix: `[CONFIG-CONTRACT] ...`
- Added documentation + operator switching cheatsheet:
  - `docs/config_contracts_matrix.md`
- Added conflict/precedence tests:
  - `tests/test_config_contracts.py`
- Verified tests:
  - `python -m pytest -q tests/test_config_contracts.py`
  - `python -m pytest -q tests/test_config_contracts.py tests/test_validation_pack_tool.py tests/test_execution_cost_model.py`

## Output / Changed Files
- core/config_loader.py
- main.py
- docs/config_contracts_matrix.md
- tests/test_config_contracts.py

## Execution Notes
- No strategy logic change; operator safety and clarity only.
