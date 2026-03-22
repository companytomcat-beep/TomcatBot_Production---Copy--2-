- ID: TASK-0202
- Title: Expose accepted ITEE regime context in burst audit
- Status: done
- Priority: high
- Dependencies: [TASK-0201]
- Created At: 2026-03-22 05:05:56
- Updated At: 2026-03-22 05:08:28

## Summary
- Extend the focused burst audit so accepted rows expose the exact ITEE regime signature behind `SOFT_UNCERTAIN_REGIME` and related size-factor reductions.

## Context
- TASK-0201 narrowed the remaining sell-side asymmetry to `SOFT_UNCERTAIN_REGIME`, but the report still required manual JSON inspection to see the exact ITEE labels, `TES`, phase, and size-factor path on accepted rows.
- The next safe slice is still audit-only: surface that regime context directly in the focused markdown report for both the sell and buy comparison windows.

## Scope
- In scope:
- extend `tools/blueprint_rearm_audit.py` with accepted-row ITEE regime context using existing run artifacts only
- add regression coverage in `tests/test_blueprint_rearm_audit_tool.py`
- regenerate the focused buy/sell burst reports under `backtest/output/task0197_prewar_1m_20260322_000239`
- Out of scope:
- changing runtime trading logic
- changing thresholds, vetoes, or profile configuration
- rerunning the full one-month backtest

## Constraints
- Use only the existing explicit-telemetry run artifacts under `backtest/output/task0197_prewar_1m_20260322_000239`.
- Keep the slice read-only with respect to live/backtest behavior.
- Avoid overwriting unrelated dirty documentation files.

## Assumptions
- `itee_json` and `orchestrator_json` in `blueprint_candle_audit.csv` contain enough information to reconstruct the accepted ITEE regime path without changing runtime telemetry.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- `python -m pytest -p no:cacheprovider tests/test_blueprint_rearm_audit_tool.py -q`
- `python -m py_compile tools/blueprint_rearm_audit.py tests/test_blueprint_rearm_audit_tool.py`
- regenerate focused buy/sell burst reports on `task0197_prewar_1m_20260322_000239`
- Before/after comparison required: yes
- If yes, compare:
- whether the report now exposes accepted-row `TES`, phase, `D1/H4/H1` labels, uncertainty flag, size-factor, and reason signature directly
- Tests or commands to run:
- `python tools/blueprint_rearm_audit.py ...`
- Behavior that must remain unchanged:
- direct block linkage and executed-trade outcome sections from TASK-0201

## Expected Output / Changed Files
- Files expected to change:
- `tools/blueprint_rearm_audit.py`
- `tests/test_blueprint_rearm_audit_tool.py`
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- Files expected to be created:
- this task file
- regenerated focused burst markdown reports under `backtest/output/task0197_prewar_1m_20260322_000239`
- Files that must remain unchanged:
- runtime trading logic and configs

## Risks / Regression Watch
- Possible failure modes:
- report could overstate certainty if `itee_json` is missing or incomplete on some historical runs
- section could duplicate existing executed-row context without adding actionable contrast
- Sensitive logic that needs extra review:
- fallback handling when accepted rows lack parsed `itee_json`
- Rollback or containment note:
- keep the new section derived-only and avoid coupling to runtime code

## Execution Notes
- Suggested implementation path:
- derive accepted-row `TES`, phase, labels, uncertainty flag, size-factor, and reason signature from existing JSON columns
- summarize the dominant accepted regime and list row-level regime context in the report
- regenerate sell and buy burst reports and compare the exposed signatures
- Code areas to inspect first:
- `tools/blueprint_rearm_audit.py`
- `tests/test_blueprint_rearm_audit_tool.py`
- `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_candle_audit.csv`
- Important references:
- TASK-0201

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Result
- `tools/blueprint_rearm_audit.py` now exposes accepted-row ITEE regime context before the executed-trade sections, using only existing `itee_json` and `orchestrator_json` artifacts.
- The new report section makes the remaining sell/buy contrast explicit instead of forcing manual JSON inspection:
- dominant ITEE phase on accepted rows
- accepted-row `TES` span
- `D1/H4/H1` label signature
- ITEE uncertainty flag
- orchestrator size-factor span
- accepted reason signature
- row-level accepted ITEE context table
- Regenerated focused reports on `backtest/output/task0197_prewar_1m_20260322_000239` now show:
- sell burst `2026-02-18 07:00..10:00 UTC`:
- accepted rows `13 / 13` are `Near Exhaustion`
- accepted rows `13 / 13` carry ITEE uncertain regime and `SOFT_UNCERTAIN_REGIME`
- accepted label signature is fully concentrated on `RANGE / RANGE / UP`
- accepted `TES` stays in `51.260 .. 54.964`
- orchestrator size factor spans `0.250 .. 0.500`
- buy burst `2026-02-09 12:15..13:00 UTC`:
- accepted rows `4 / 4` are `Weakening`
- accepted rows `0 / 4` carry ITEE uncertain regime
- accepted label signature is fully concentrated on `RANGE / UP / DOWN`
- accepted `TES` stays at `36.719`
- This means the remaining sell-side path is now explicitly traceable to one narrow accepted regime signature:
- `D1_RANGE + Choppy_Wait + RANGE/RANGE/UP + TES 51..55 + SOFT_UNCERTAIN_REGIME`
- The next slice can decide whether that path should still be executable without doing another telemetry or JSON-forensics pass first.

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_blueprint_rearm_audit_tool.py -q`
- Result: passed, `3 passed`
- `python -m py_compile tools/blueprint_rearm_audit.py tests/test_blueprint_rearm_audit_tool.py`
- Result: passed
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0197_prewar_1m_20260322_000239 --symbol USDJPY --timeframe M15 --start 2026-02-18T07:00:00+00:00 --end 2026-02-18T10:00:00+00:00 --direction SELL --output backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_sell_burst_2026-02-18.md`
- Result: passed, sell-burst report regenerated with accepted ITEE regime context
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0197_prewar_1m_20260322_000239 --symbol USDJPY --timeframe M15 --start 2026-02-09T12:15:00+00:00 --end 2026-02-09T13:00:00+00:00 --direction BUY --output backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_buy_burst_2026-02-09.md`
- Result: passed, buy-burst report regenerated with accepted ITEE regime context

## Risks / Limitations
- This slice is still audit-only and does not change live or backtest behavior.
- The new section depends on `itee_json` and `orchestrator_json` being present in the candle-audit artifact; older runs with thinner telemetry will show reduced detail.
