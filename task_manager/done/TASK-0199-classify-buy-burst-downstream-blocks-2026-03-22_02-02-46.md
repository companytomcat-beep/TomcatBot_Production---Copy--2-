# TASK-0199

- ID: TASK-0199
- Title: Classify surviving buy-burst accepted rows with direct downstream links
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0198]
- Created At: 2026-03-22 02:02:48
- Updated At: 2026-03-22 02:03:56

## Summary
- Regenerate the focused `2026-02-09` USDJPY buy-burst report with the new conservative downstream-link logic so previously unresolved accepted-but-unexecuted rows are classified from exact management evidence.

## Context
- TASK-0198 closed the same observability gap for the surviving `2026-02-18` sell burst.
- The paired buy burst report in `task0197_prewar_1m_20260322_000239` still predates that linkage pass and leaves two accepted rows as unresolved.
- The next safe step is still audit-only: verify whether the buy-side no-trade rows already have exact same-time downstream block evidence.

## Scope
- In scope:
- rerun `tools/blueprint_rearm_audit.py` on the focused `2026-02-09 12:15..13:00 UTC` buy burst
- confirm whether exact direct block links now resolve the no-trade rows
- record the result in task tracking
- Out of scope:
- runtime changes
- backtest reruns
- threshold or trade-management tuning

## Constraints
- `core/`, `backtest/`, and runtime behavior must remain unchanged.
- Matching must stay conservative and depend only on existing `management_events.csv` evidence.
- Existing dirty files unrelated to this slice must remain untouched.

## Assumptions
- The `TASK-0197` run directory already contains the needed explicit `rearm_key` telemetry and management-event rows.
- The buy-side unresolved rows, if resolvable, can be proven by the same exact same-time key contract used in TASK-0198.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- `python -m pytest -p no:cacheprovider tests/test_blueprint_rearm_audit_tool.py -q`
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0197_prewar_1m_20260322_000239 --symbol USDJPY --timeframe M15 --start 2026-02-09T12:15:00+00:00 --end 2026-02-09T13:00:00+00:00 --direction BUY --output backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_buy_burst_2026-02-09.md`
- Before/after comparison required: yes
- If yes, compare:
- the buy-burst report before and after regeneration on direct block classification counts and row-level explanations
- Tests or commands to run:
- focused tool regression and real-run report regeneration
- Behavior that must remain unchanged:
- trade counts, backtest artifacts, and runtime outputs outside the regenerated markdown report

## Expected Output / Changed Files
- Files expected to change:
- `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_buy_burst_2026-02-09.md`
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- this task file
- Files expected to be created:
- none
- Files that must remain unchanged:
- runtime logic files under `core/`
- `backtest/run_backtest.py`

## Risks / Regression Watch
- Possible failure modes:
- the buy rows may still remain unresolved if no exact management-event evidence exists
- same-time matching could accidentally bind to the wrong event if side or key filters regress
- Sensitive logic that needs extra review:
- exact buy-side event-key matching in the existing audit tool
- Rollback or containment note:
- if no exact proof exists, keep the rows unresolved and record the limitation instead of widening the matching rules

## Execution Notes
- Suggested implementation path:
- inspect buy-side accepted rows and management events for the focused window
- regenerate the report with the existing linkage logic
- record whether unresolved rows collapse into explicit downstream reasons
- Code areas to inspect first:
- `tools/blueprint_rearm_audit.py`
- `backtest/output/task0197_prewar_1m_20260322_000239/management_events.csv`
- Important references:
- `task_manager/done/TASK-0198-link-blueprint-accepted-rows-to-downstream-block-reasons-2026-03-22_01-03-15.md`

## Handoff Notes
- If the buy-side report still leaves unresolved rows after regeneration, the next slice should move to executed-key loss mechanics instead of broadening inference rules.

## Result
- `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_buy_burst_2026-02-09.md` was regenerated with the direct-link section now active.
- The surviving buy burst is now fully classified:
- accepted-yet-unexecuted rows with direct block links: `2 / 2`
- unresolved after direct matching: `0`
- linked downstream reason: `SIGNAL_DEDUP_BLOCK / COOLDOWN_ACTIVE = 2`
- row-level direct links are now explicit for:
- `2026-02-09T12:15:00+00:00` with cooldown `3`
- `2026-02-09T13:00:00+00:00` with cooldown `11`
- Both links use the strict `EVENT_KEY_EXACT` basis against the emitted explicit `rearm_key`.
- This closes the paired buy-side observability gap without touching runtime behavior.

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_blueprint_rearm_audit_tool.py -q`
- Result: passed, `2 passed`
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0197_prewar_1m_20260322_000239 --symbol USDJPY --timeframe M15 --start 2026-02-09T12:15:00+00:00 --end 2026-02-09T13:00:00+00:00 --direction BUY --output backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_buy_burst_2026-02-09.md`
- Result: passed, regenerated report now shows `2 / 2` direct links and `0` unresolved rows

## Risks / Limitations
- This slice remains observability-only and does not improve trade quality, drawdown, or executed-key behavior.
- The next blocker is no longer accepted-but-unexecuted buy rows; it has shifted to the setup quality and loss mechanics of the sell-side keys that still execute.
