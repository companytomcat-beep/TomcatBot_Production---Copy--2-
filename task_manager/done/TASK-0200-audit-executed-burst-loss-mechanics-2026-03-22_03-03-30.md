- ID: TASK-0200
- Title: Audit executed burst loss mechanics for surviving USDJPY keys
- Status: done
- Priority: high
- Dependencies: [TASK-0195, TASK-0199]
- Created At: 2026-03-22 03:03:32
- Updated At: 2026-03-22 03:06:26

## Summary
- Extend the focused blueprint rearm audit so it also classifies the executed trades inside the surviving USDJPY loss bursts.

## Context
- TASK-0198 and TASK-0199 closed the accepted-row to downstream-block linkage on both the 2026-02-18 sell burst and the 2026-02-09 buy burst.
- The remaining gap is no longer observability for non-executed rows.
- The next safe slice is to explain the loss mechanics of the executed rows themselves before touching any threshold, cooldown, or management rule.

## Scope
- In scope:
- extend `tools/blueprint_rearm_audit.py` with executed-trade outcome coverage using existing backtest artifacts
- add focused regression coverage for the new report section
- regenerate the focused buy/sell burst reports on the current explicit-telemetry run
- Out of scope:
- changing runtime trading logic
- changing thresholds, cooldowns, or risk configuration

## Constraints
- Use only existing run artifacts under `backtest/output/task0197_prewar_1m_20260322_000239`.
- Do not modify runtime, orchestrator, or portfolio-risk behavior in this slice.
- Keep the report conservative and data-backed.

## Assumptions
- `backtest_trades.csv` and `management_events.csv` already contain enough data to classify executed-burst outcomes.
- The current explicit-telemetry run remains the reference baseline for this audit slice.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- `python -m pytest -p no:cacheprovider tests/test_blueprint_rearm_audit_tool.py -q`
- `python -m py_compile tools/blueprint_rearm_audit.py tests/test_blueprint_rearm_audit_tool.py`
- regenerate focused buy/sell burst reports on `task0197_prewar_1m_20260322_000239`
- Before/after comparison required: yes
- If yes, compare:
- whether the report now explains executed rows in addition to linked non-executed rows
- Tests or commands to run:
- `python tools/blueprint_rearm_audit.py ...`
- Behavior that must remain unchanged:
- accepted-row direct-link classification must stay exact and unchanged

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
- executed-row matching could accidentally over-assume cross-file linkage
- report changes could hide the existing exact block-link evidence
- Sensitive logic that needs extra review:
- signal-time to trade matching and per-ticket event counting
- Rollback or containment note:
- keep the new section read-only and derived from existing CSVs

## Execution Notes
- Suggested implementation path:
- join accepted rows to linked trades by `signal_time`
- summarize per-trade outcome, initial risk, realized RR, excursion, and management-event counts
- regenerate the focused buy/sell reports and compare their executed-loss signatures
- Code areas to inspect first:
- `tools/blueprint_rearm_audit.py`
- `backtest/output/task0197_prewar_1m_20260322_000239/backtest_trades.csv`
- `backtest/output/task0197_prewar_1m_20260322_000239/management_events.csv`
- Important references:
- TASK-0195
- TASK-0199

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Result
- `tools/blueprint_rearm_audit.py` now reports executed-trade outcomes alongside the existing accepted-row and direct-block sections.
- The new report joins each accepted row to its linked trade and surfaces:
- setup RR versus realized RR
- excursion before exit in `R`
- stop-loss movement and protection-update counts
- exit-time clustering per executed key
- Regenerated focused reports on `backtest/output/task0197_prewar_1m_20260322_000239` now show that both surviving bursts share the same executed-loss signature:
- `2026-02-18` sell burst:
- executed keys `5 / 5`
- stop-loss exits `5 / 5`
- protect updates `0 / 5`
- stop-loss movement `0 / 5`
- all exits collapsed to `2026-02-18T10:30:00+00:00`
- median setup RR `1.311`, median realized RR `-0.913`
- median favorable excursion `0.168R`, median adverse excursion `1.026R`
- `2026-02-09` buy burst:
- executed keys `2 / 2`
- stop-loss exits `2 / 2`
- protect updates `0 / 2`
- stop-loss movement `0 / 2`
- both exits collapsed to `2026-02-09T15:00:00+00:00`
- median setup RR `1.343`, median realized RR `-0.948`
- median favorable excursion `0.081R`, median adverse excursion `1.120R`
- This narrows the blocker further:
- the surviving executed rows are already distinct accepted identities
- they still fail as clustered stop-loss trades before time-management engages
- the next slice should inspect upstream setup quality and shared market-structure context, not dedup or management plumbing

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_blueprint_rearm_audit_tool.py -q`
- Result: passed, `3 passed`
- `python -m py_compile tools/blueprint_rearm_audit.py tests/test_blueprint_rearm_audit_tool.py`
- Result: passed
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0197_prewar_1m_20260322_000239 --symbol USDJPY --timeframe M15 --start 2026-02-18T07:00:00+00:00 --end 2026-02-18T10:00:00+00:00 --direction SELL --output backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_sell_burst_2026-02-18.md`
- Result: passed, sell-burst report regenerated with executed-trade outcome section
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0197_prewar_1m_20260322_000239 --symbol USDJPY --timeframe M15 --start 2026-02-09T12:15:00+00:00 --end 2026-02-09T13:00:00+00:00 --direction BUY --output backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_buy_burst_2026-02-09.md`
- Result: passed, buy-burst report regenerated with executed-trade outcome section

## Risks / Limitations
- This slice is still audit-only and does not change live or backtest behavior.
- The report proves clustered loss mechanics from existing artifacts, but it does not yet explain why those accepted setups were good enough to pass upstream filters.
