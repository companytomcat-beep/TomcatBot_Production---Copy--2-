# TASK-0198

- ID: TASK-0198
- Title: Link blueprint accepted rows to downstream block reasons
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0197]
- Created At: 2026-03-22 01:03:15
- Updated At: 2026-03-22 01:07:01

## Summary
- Extend the focused blueprint rearm audit so each accepted-yet-unexecuted row is linked directly to a downstream management block reason when the real run artifacts carry enough evidence.

## Context
- TASK-0197 proved the remaining 2026-02-18 sell burst is dominated by repeated explicit `rearm_key` identities and downstream dedup events, but the report still leaves each unexecuted accepted row as `UNRESOLVED_NO_TRADE_LINK`.
- The next safe step is observability only: connect accepted rows to already-recorded `management_events.csv` evidence without changing runtime behavior.

## Scope
- In scope:
- load and parse `management_events.csv` in `tools/blueprint_rearm_audit.py`
- link accepted rows to same-time downstream block events using exact structural keys when possible
- surface the matched block reason in the markdown report
- add regression coverage and rerun the report on the real TASK-0197 sell burst
- Out of scope:
- runtime logic changes
- backtest reruns
- threshold tuning

## Constraints
- No change is allowed in signal generation, scheduling, risk, or management behavior.
- Linkage must stay conservative: unresolved rows must remain unresolved if the artifact evidence is ambiguous.
- Existing dirty files unrelated to this slice must remain untouched.

## Assumptions
- `management_events.csv` is the authoritative downstream evidence source for dedup and other post-acceptance block reasons.
- Exact same-time and same-key matches are sufficient to classify the target sell burst without unsafe inference.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- `python -m pytest -p no:cacheprovider tests/test_blueprint_rearm_audit_tool.py -q`
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0197_prewar_1m_20260322_000239 --symbol USDJPY --timeframe M15 --start 2026-02-18T07:00:00+00:00 --end 2026-02-18T10:00:00+00:00 --direction SELL --output backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_sell_burst_2026-02-18.md`
- Before/after comparison required: yes
- If yes, compare:
- the sell-burst report before and after the linkage change on direct block classification counts and row-level explanations
- Tests or commands to run:
- report generation and focused unit regression
- Behavior that must remain unchanged:
- trade counts and any runtime/backtest outputs outside the regenerated markdown report

## Expected Output / Changed Files
- Files expected to change:
- `tools/blueprint_rearm_audit.py`
- `tests/test_blueprint_rearm_audit_tool.py`
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- this task file
- Files expected to be created:
- none
- Files that must remain unchanged:
- runtime logic files under `core/` and `backtest/run_backtest.py`

## Risks / Regression Watch
- Possible failure modes:
- matching logic could over-attribute ambiguous same-time events
- old run directories without management events or explicit keys could produce misleading output if fallback handling is weak
- Sensitive logic that needs extra review:
- exact key matching against `management_events.csv`
- conservative fallback ordering for unresolved rows
- Rollback or containment note:
- keep unresolved classification as the default whenever direct evidence is missing

## Execution Notes
- Suggested implementation path:
- add a loader for `management_events.csv`
- match same-time dedup or signal-block events to accepted rows using explicit `rearm_key` or fallback `signal_key`
- summarize matched downstream reasons in the report
- regenerate the real sell-burst markdown and record the result
- Code areas to inspect first:
- `tools/blueprint_rearm_audit.py`
- `backtest/run_backtest.py`
- `tests/test_blueprint_rearm_audit_tool.py`
- Important references:
- `task_manager/done/TASK-0197-rerun-usdjpy-month-with-explicit-rearm-telemetry-2026-03-22_00-02-39.md`

## Handoff Notes
- If direct linkage remains ambiguous for some rows after the safe matching rules, leave those rows unresolved and record the limitation instead of widening the inference rules.

## Result
- `tools/blueprint_rearm_audit.py` now loads `management_events.csv` and links an accepted-yet-unexecuted row only when one of these safe proofs exists:
- exact same-time `event.key == effective_dedup_key`
- exact same-time `detail.signal_key == fallback_dedup_key`
- The report now exposes:
- a dedicated `Downstream Block Linkage` section
- direct block counts by reason
- row-level downstream block text, link basis, and final inference
- Real-run regeneration on `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_sell_burst_2026-02-18.md` fully closed the sell-burst observability gap:
- accepted-yet-unexecuted rows with direct block links: `8 / 8`
- unresolved after direct matching: `0`
- linked reason: `SIGNAL_DEDUP_BLOCK / COOLDOWN_ACTIVE = 8`
- Row-level linkage is now explicit for the previously unresolved sell rows at:
- `07:00`
- `07:15`
- `07:30`
- `08:30`
- `09:00`
- `09:30`
- `09:45`
- `10:00`

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_blueprint_rearm_audit_tool.py -q`
- Result: passed, `2 passed`
- `python -m py_compile tools/blueprint_rearm_audit.py tests/test_blueprint_rearm_audit_tool.py`
- Result: passed
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0197_prewar_1m_20260322_000239 --symbol USDJPY --timeframe M15 --start 2026-02-18T07:00:00+00:00 --end 2026-02-18T10:00:00+00:00 --direction SELL --output backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_sell_burst_2026-02-18.md`
- Result: passed, regenerated report now shows `8 / 8` direct links and `0` unresolved rows

## Risks / Limitations
- The new linkage is intentionally conservative and currently only resolves blocks that leave a per-signal key trail in `management_events.csv`.
- Rows blocked only by silent paths such as `max_open` without a management event still fall back to the previous inference logic.
- This slice improves observability only; it does not change trade quality, throughput, or runtime behavior.
