- ID: TASK-0179
- Title: Fix setup-family key granularity for same-side gate
- Status: done
- Priority: critical
- Dependencies: [TASK-0165, TASK-0172]
- Created At: 2026-03-21 10:00:43
- Updated At: 2026-03-21 10:11:08

## Summary
- Replace the overly coarse setup-family key with a price-bucket-based family key so distinct same-side setups stop collapsing into one family.

## Context
- `TASK-0172` completed the family-aware same-side gate wiring, but the active family key still collapses to the serialized signal key.
- In the active blueprint flow, that key is too coarse for throughput analysis because many distinct entries share the same bucket identity.
- The result is that `OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT` remains high and trade throughput does not improve.

## Scope
- In scope:
- use the dedicated family-key builder on scheduled signals
- preserve existing duplicate protection inside the same real setup family
- add regression coverage for the finer family-key behavior
- rerun the one-month USDJPY pre-war backtest
- Out of scope:
- changing risk sizing
- weakening quality gates
- changing live execution logic outside shared backtest contracts

## Constraints
- No blind increase of same-side limits.
- No unrelated strategy tuning.

## Assumptions
- Distinct same-side entries separated by meaningful price distance should map to different setup families.
- Same-family retries should still remain capped.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted unit tests for family-key generation and persistence
- one-month USDJPY rerun
- Before/after comparison required: yes
- If yes, compare:
- executed trades
- `OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT`
- accepted signals
- profit factor
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider tests/test_backtest_same_side_family_gate.py tests/test_strategy_blueprint_runtime_bridge.py -q`
- `python -m py_compile backtest/run_backtest.py tests/test_backtest_same_side_family_gate.py`
- `python backtest/run_backtest.py --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label task0179_family_key_granularity --symbols USDJPY --output-dir backtest/output --run-id task0179_prewar_1m_20260321_100043 --log-level WARNING --skip-post-backtest`
- Behavior that must remain unchanged:
- same-family duplicate protection must stay active

## Expected Output / Changed Files
- Files expected to change:
- `backtest/run_backtest.py`
- `tests/test_backtest_same_side_family_gate.py`
- `task_manager/index.md`
- this task file
- Files expected to be created:
- none
- Files that must remain unchanged:
- `core/itee/*`
- `core/avandra_v9/*`
- `core/sl_finder_ghost/*`

## Risks / Regression Watch
- Possible failure modes:
- price buckets becoming too fine and allowing unsafe overstacking
- fallback matching becoming inconsistent with persisted position metadata
- Sensitive logic that needs extra review:
- signal scheduling loop
- pending-order execution loop
- open-position metadata persistence
- Rollback or containment note:
- keep signal-key fallback intact if family key is absent

## Execution Notes
- Suggested implementation path:
- wire `_make_setup_family_key` into the scheduled-signal path
- keep persisted metadata and matching helpers aligned
- rerun the one-month benchmark window and compare block reasons
- Code areas to inspect first:
- `backtest/run_backtest.py`
- `tests/test_backtest_same_side_family_gate.py`
- Important references:
- `TASK-0172`
- `TASK-0165`

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Result
- The active backtest path now uses `_make_setup_family_key(...)` instead of reusing the coarse serialized signal key as the family identity.
- Family matching and persisted open-position metadata stay aligned with the same fallback chain:
- `setup_family_key`
- then `signal_key`
- then `setup_type + setup_level_bucket`
- A regression test was added to prove distinct entry-price buckets produce distinct setup-family keys.

## Validation Result
- Targeted tests:
- `python -m pytest -p no:cacheprovider tests/test_backtest_same_side_family_gate.py tests/test_strategy_blueprint_runtime_bridge.py -q`
- Result: `27 passed`
- Syntax check:
- `python -m py_compile backtest/run_backtest.py tests/test_backtest_same_side_family_gate.py`
- Result: passed
- One-month USDJPY pre-war rerun:
- `python backtest/run_backtest.py --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label task0179_family_key_granularity --symbols USDJPY --output-dir backtest/output --run-id task0179_prewar_1m_20260321_100043 --log-level WARNING --skip-post-backtest`
- Output:
- `backtest/output/task0179_prewar_1m_20260321_100043/backtest_report.json`
- Before/after versus `task0172_prewar_1m_20260321_automation`:
- trades: `15 -> 15`
- accepted signals: `80 -> 80`
- `OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT`: `58 -> 0`
- `duplicate_signal_blocks`: `58 -> 0`
- `orders_skipped_portfolio_risk`: `0 -> 58`
- profit factor: unchanged at `0.004107153803734467`

## Risks / Follow-up
- Throughput did not increase because the dominant blocker shifted immediately to portfolio-risk enforcement.
- The next safe slice should audit:
- `PORTFOLIO_CORRELATION_GROUP_LIMIT`
- `PORTFOLIO_SYMBOL_RISK_LIMIT`
- No evidence remains that same-side family locking is the current bottleneck on this window.

## Revalidation Note
- The hourly automation reran the same one-month USDJPY window on `2026-03-21 10:11:08`.
- The rerun reproduced the same validated outcome:
- trades `15`
- `OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT = 0`
- `orders_skipped_portfolio_risk = 58`
- This reconfirms that closing `TASK-0179` is correct and the next root-cause slice must target portfolio-risk enforcement.

## Changed Files
- `backtest/run_backtest.py`
- `tests/test_backtest_same_side_family_gate.py`
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- this task file
