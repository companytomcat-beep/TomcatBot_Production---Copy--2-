# Task Record

- ID: TASK-0235
- Title: Audit four-module opportunity visibility and coordinator misses
- Status: done
- Priority: critical
- Dependencies: [TASK-0232]
- Created At: 2026-03-27 15:25:10
- Updated At: 2026-06-03 18:30:00

## Summary
- Deeply audit real opportunity clusters on the fixed one-month `USDJPY` window, verify what each of the four modules actually saw, and identify where the coordinator failed to turn a valid cluster into a correct timed trade.

## Context
- The user explicitly wants root-cause repair: all four modules should see real opportunity clusters and the coordinator should execute at the right time.
- TASK-0232 proved that a large zero-win buy cluster came from a coordinator bug, not genuine four-module confirmation.
- The next step is to map real clusters to per-module visibility and exact coordinator miss reasons.

## Scope
- In scope:
- Identify the main real-data opportunity clusters in the fixed one-month window.
- For each cluster, extract `ITEE`, `Avandra`, `Ghost`, and `Wall Hunter` outputs.
- Classify misses as:
- module failed to see cluster
- module saw cluster but emitted incompatible geometry
- coordinator ignored confirmation
- coordinator executed at the wrong time
- Apply one narrow fix only if the next miss signature is concrete and testable.
- Out of scope:
- Multi-symbol work
- Broad redesign of all four modules in one pass

## Constraints
- No blind loosening of filters.
- Fixes must be tied to observed cluster-level evidence.
- Preserve the current fast iteration profile for reruns.

## Assumptions
- The fixed one-month `USDJPY` window remains the reference until the next major bug is removed.
- Opportunity clusters can be approximated from accepted rows plus actual loss clusters already observed in prior audits.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Read current one-month reports, trade logs, and relevant candle-audit rows.
- If a code fix is applied, rerun the one-month fast active window and targeted tests.
- Before/after comparison required: yes
- If yes, compare:
- per-cluster module visibility
- coordinator decision reasons
- trade count / edge change after any fix

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- Possible narrow coordinator/module files if a concrete bug is confirmed.
- Files expected to be created:
- Optional focused audit output or rerun folders.
- Files that must remain unchanged:
- Unrelated symbols, profiles, and legacy paths.

## Risks / Regression Watch
- Possible failure modes:
- Treating a legitimate no-trade cluster as a missed opportunity.
- Overfitting one cluster type while harming another.
- Sensitive logic that needs extra review:
- `D1_RANGE` override semantics
- `Wall Hunter` H4 continuation versus `Avandra` trap timing
- `Ghost` side-valid stop availability on reversal entries

## Handoff Notes
- This task is registered for direct execution in the current chat.

## Progress Notes
- Real-cluster replay on `2026-02-06`, `2026-02-09`, and `2026-02-25` exposed a root execution bug: `ITEE` and `Wall Hunter` were receiving still-open higher-timeframe candles in runtime, even though their own module contracts expect closed candles.
- The runtime bug was fixed in both active paths:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint_v2/runtime.py`
- `Wall Hunter` also had a confirmed structural bug: the same broken pivot could emit repeated BOS/CHoCH events across many later candles. That duplicate-event path was fixed in:
- `core/wall_hunter/structure.py`
- Targeted regression coverage was added in:
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `tests/test_strategy_blueprint_v2_runtime_shadow.py`
- `tests/test_wall_hunter_structure.py`

## Current Findings
- After removing open higher-timeframe candles, the `2026-02-06 06:45 UTC` sell cluster no longer shows `ITEE=D1_RANGE/Choppy_Wait`; it now resolves to `D1=DOWN, H4=RANGE, H1=RANGE`, `combined_bias=Conflict`, `entry_reason=WAIT_H4_RANGE`.
- After the same fix, the `2026-02-09 08:00 UTC` cluster flips to a materially different `ITEE` reading: `D1=UP, H4=UP, H1=RANGE`, `combined_bias=Bullish_Trend`, `entry_ready=True`. This proves the old runtime path was materially distorting module visibility.
- `Wall Hunter` duplicate structure spam was removed, but its projected direction is still often sourced from a very old last confirmed bearish break. On sampled clusters it remained bearish while `ITEE` and/or `Avandra` had already shifted.

## Validation Results
- `python -m pytest tests/test_wall_hunter_structure.py tests/test_strategy_blueprint_v2_runtime_shadow.py tests/test_strategy_blueprint_runtime_bridge.py -q`
- Result: `48 passed`
- `py_compile` passed for:
- `core/strategy_blueprint_v2/runtime.py`
- `core/strategy_blueprint/runtime_bridge.py`
- `core/wall_hunter/structure.py`

## Next Focus
- Audit and fix `Wall Hunter` projected-path staleness:
- prove how old the last confirmed structural break is on real clusters
- decide whether stale confirmed direction should degrade to neutral/fallback instead of emitting a strong opposite-side path
- rerun the fast one-month `USDJPY` window after that fix and compare cluster visibility again


## Closure (2026-06-03)
- Status changed to **done** during TASK-0277 housekeeping on branch cursor.
- Reason: work superseded or already delivered in later tasks; kept for project history only.
- Do not reopen unless new evidence contradicts the successor tasks listed below.
- Successors: Successor: TASK-0254, TASK-0251 through TASK-0266.
