- ID: TASK-0169
- Title: Instrument and classify ITEE-Avandra semantic mismatch
- Status: done
- Priority: critical
- Dependencies: [TASK-0165, TASK-0167, TASK-0168]
- Created At: 2026-03-17 00:47:01
- Updated At: 2026-03-17 01:05:22

## Summary
- Add the missing audit fields needed to classify the semantic mismatch between ITEE directional probes and AVANDRA side generation, then rerun the active clean USDJPY month and map the conflict families.

## Context
- After TASK-0168, the one-month active clean run dropped to `0` accepted signals and surfaced `301` direction-conflict rows.
- The remaining blocker is no longer hidden leakage; it is a semantic disagreement between module outputs.
- Current candle audit rows do not expose enough AVANDRA internals to classify the conflict source precisely.

## Scope
- In scope:
- enrich AVANDRA audit snapshots with H4 zone, bias, and trap type
- flatten those fields into candle audit rows
- rerun the active clean one-month USDJPY window
- classify conflict families and identify the next smallest safe fix
- Out of scope:
- blind threshold tuning
- large strategy redesign

## Constraints
- No blind tuning.
- Keep behavior unchanged unless a direct technical defect is proven by the enriched audit.

## Assumptions
- Missing internal audit fields are the main blocker to determining whether ITEE probe semantics or AVANDRA side-generation is at fault.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- targeted telemetry/runtime tests
- one-month USDJPY rerun with enriched candle audit
- Before/after comparison required: yes
- If yes, compare:
- conflict rows by AVANDRA H4 zone / bias / trap type

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint/telemetry.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `task_manager/index.md`
- Files expected to be created:
- this task file

## Risks / Regression Watch
- Possible failure modes:
- audit file growth may increase run size
- the conflict may still require another deeper instrumentation layer

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Result
- AVANDRA audit snapshots were enriched with:
- H4 zone
- AVANDRA bias
- trap type
- candle audit rows now flatten those fields directly
- The active one-month USDJPY window was rerun with enriched telemetry and then rerun again after scoping the direction guard so it no longer hard-blocks range probes.

## Validation Result
- Targeted tests:
- `python -m pytest tests/test_strategy_blueprint_runtime_bridge.py`
- Result: `20 passed`
- After guard scoping:
- `python -m pytest tests/test_strategy_blueprint_runtime_bridge.py`
- Result: `21 passed`
- Syntax validation:
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py core/strategy_blueprint/telemetry.py tests/test_strategy_blueprint_runtime_bridge.py`
- Enriched audit run:
- `backtest/output/task0169_prewar_1m_mismatch_20260317_0052/backtest_report.json`
- Scoped-guard run:
- `backtest/output/task0169_prewar_1m_scopefix_20260317_0101/backtest_report.json`

## Key Findings
- The original hard direction guard was too strict for range probes.
- After scoping it to truly directional ITEE states only:
- trades: `0 -> 2`
- accepted signals: `0 -> 3`
- remaining hard direction conflicts: `301 -> 89`
- Remaining hard conflicts are no longer range-probe conflicts.
- They are all trend-state conflicts:
- `Bearish_Trend + DISCOUNT + BUY = 50`
- `Bullish_Trend + PREMIUM + SELL = 34`
- `Bullish_Trend + EQUILIBRIUM + SELL = 5`
- All `89` remaining hard conflicts are AVANDRA `OBSERVATION`, not executable throughput.
- The bigger live bottleneck is back at `D1_RANGE`:
- `928` total `D1_RANGE` rows
- among them `77` AVANDRA `SET-READY`
- and `10` AVANDRA `CONDITIONAL`
- dominant blocked families:
- `Choppy_Wait + PREMIUM + SELL + SET-READY = 43`
- `Choppy_Wait + DISCOUNT + BUY + SET-READY = 34`

## Interpretation
- The semantic mismatch was not just one thing.
- Part one was my own over-hard interpretation of range probes; that is now corrected.
- Part two is the real open blocker:
- on D1 range days, ITEE still vetoes a large cluster of technically ready AVANDRA premium/discount traps.
- This points to a contract bug around `D1_RANGE`, not just a performance problem or random bad luck.

## Next Smallest Safe Fix
- Replace the old hidden soft-bypass idea with an explicit range-regime contract:
- when ITEE says `D1_RANGE/Choppy_Wait`, let truly ready AVANDRA premium/discount traps be judged by the orchestrator instead of being vetoed upstream solely because H4/H1 are mixed or flat.

## Changed Files
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint/telemetry.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `task_manager/index.md`
- `task_manager/done/TASK-0169-instrument-and-classify-itee-avandra-semantic-mismatch-2026-03-17_00-47-01.md`
