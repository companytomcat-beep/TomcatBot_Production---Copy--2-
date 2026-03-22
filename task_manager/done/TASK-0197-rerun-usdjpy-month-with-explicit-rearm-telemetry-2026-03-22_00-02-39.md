# TASK-0197

- ID: TASK-0197
- Title: Rerun USDJPY month with explicit rearm telemetry
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0196]
- Created At: 2026-03-22 00:02:39
- Updated At: 2026-03-22 00:07:47

## Summary
- Rerun the isolated one-month USDJPY calibration after TASK-0196 so real output files carry explicit `rearm_key` and `setup_family_key`, then compare the remaining 2026-02-18 sell burst against the 2026-02-09 buy burst on those explicit identities.

## Context
- TASK-0195 narrowed the remaining blocker to two surviving loss bursts after stable rearm suppression.
- TASK-0196 exposed explicit accepted-signal identity fields in `blueprint_candle_audit.csv`, but older historical outputs still predate those fields.
- The next smallest safe step is to rerun the same isolated month, confirm behavior stayed stable, and replace fallback reconstruction with explicit accepted-row identity.

## Scope
- In scope:
- rerun the isolated USDJPY month with `config/profiles/usdjpy_single_symbol_calibration.yaml`
- generate focused rearm-audit reports for:
  - `2026-02-18 07:00..10:00 UTC` SELL
  - `2026-02-09 12:15..13:00 UTC` BUY
- compare explicit identity coverage and unresolved accepted-but-unexecuted rows against TASK-0195
- Out of scope:
- changing runtime logic
- tuning thresholds
- touching unrelated dirty files

## Constraints
- No behavior change is allowed in signal generation, duplicate control, risk, or execution.
- Validation must rely on real historical data, not synthetic fixtures.
- Shared dirty artifacts outside the new run directory must remain untouched.

## Assumptions
- The isolated USDJPY calibration profile remains the correct measurement harness for this slice.
- The rerun should be behaviorally comparable to TASK-0195 apart from the new observability fields.

## Done Criteria
- [x] Rerun completed and produced a fresh output directory.
- [x] Fresh `blueprint_candle_audit.csv` contains explicit accepted `rearm_key` and `setup_family_key` fields on the targeted bursts.
- [x] Focused comparison reports were generated for the remaining sell and buy bursts.
- [x] Behavioral parity versus TASK-0195 was checked and recorded.

## Validation
- Required checks:
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-01-20 --end 2026-02-20 --window-id TASK0197_PREWAR_1M --label TASK0197_PREWAR_1M --run-id <new-run-id> --skip-post-backtest --log-level INFO`
- `python tools/blueprint_rearm_audit.py --run-dir <new-run-dir> --symbol USDJPY --timeframe M15 --start 2026-02-18T07:00:00+00:00 --end 2026-02-18T10:00:00+00:00 --direction SELL --output <new-run-dir>/blueprint_rearm_sell_burst_2026-02-18.md`
- `python tools/blueprint_rearm_audit.py --run-dir <new-run-dir> --symbol USDJPY --timeframe M15 --start 2026-02-09T12:15:00+00:00 --end 2026-02-09T13:00:00+00:00 --direction BUY --output <new-run-dir>/blueprint_rearm_buy_burst_2026-02-09.md`
- Before/after comparison required: yes
- If yes, compare:
- TASK-0197 month rerun versus TASK-0195 month rerun on trade count, profit factor, drawdown, and explicit identity coverage in the two remaining bursts

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0197-rerun-usdjpy-month-with-explicit-rearm-telemetry-2026-03-22_00-02-39.md`
- Files expected to be created:
- `backtest/output/task0197_prewar_1m_20260322_000239/*`
- Files that must remain unchanged:
- runtime logic files
- unrelated dirty files already present in git status

## Risks / Regression Watch
- Possible failure modes:
- the rerun could drift from TASK-0195 and reveal an unintended behavior change from observability wiring
- explicit fields could still be blank if accepted-signal snapshots are not persisted end to end
- Sensitive logic that needs extra review:
- accepted-signal snapshot persistence into telemetry rows
- trade linkage by `signal_time`

## Execution Notes
- Suggested implementation path:
- run the same isolated month as TASK-0195 with a new run id
- generate the two focused rearm reports on the fresh output
- compare the new run metrics and burst identity coverage against TASK-0195 artifacts
- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint/telemetry.py`
- `tools/blueprint_rearm_audit.py`
- Important references:
- `task_manager/done/TASK-0195-rerun-usdjpy-month-after-stable-rearm-2026-03-21_22-02-56.md`
- `task_manager/done/TASK-0196-expose-rearm-identity-in-candle-audit-2026-03-21_23-05-16.md`

## Handoff Notes
- If the rerun fails or drifts unexpectedly, record the exact artifact or metric drift and stop without broadening into strategy changes.

## Result
- Fresh isolated month rerun completed at:
- `backtest/output/task0197_prewar_1m_20260322_000239`
- The run preserved full behavioral parity with TASK-0195:
- total trades: `22`
- net profit: `-338.9141834395733`
- max drawdown: `10.75%`
- profit factor: `0.0073574043077613005`
- win rate: `13.636363636363635%`
- Focused comparison reports were generated on the fresh telemetry-bearing output:
- `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_sell_burst_2026-02-18.md`
- `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_buy_burst_2026-02-09.md`
- Explicit identity coverage is now complete on the targeted accepted rows:
- sell burst `2026-02-18 07:00..10:00 UTC`: explicit `rearm_key` rows `0 -> 13`, explicit `setup_family_key` rows `0 -> 13`
- buy burst `2026-02-09 12:15..13:00 UTC`: explicit `rearm_key` rows `0 -> 4`, explicit `setup_family_key` rows `0 -> 4`
- The fresh explicit keys compress the surviving bursts into repeated structural identities instead of timestamp-unique `signal_id` rows:
- sell burst: `13` accepted rows collapse into `6` explicit rearm/setup-family keys
- buy burst: `4` accepted rows collapse into `3` explicit rearm/setup-family keys
- The previously unresolved no-trade rows are now much better explained:
- sell key `153.381000..153.395000` already executed once at `2026-02-18T06:00:00+00:00`; the later `07:00..07:30` rows are repeated acceptances of the same structural key with matching downstream `SIGNAL_DEDUP_BLOCK` events
- buy key `156.455000..156.455000` already executed once at `2026-02-09T10:00:00+00:00`; the later `12:15` row is a repeated acceptance with a downstream dedup event showing cooldown remaining `3`
- Within the target windows themselves, management events show:
- sell burst: `SIGNAL_DEDUP_BLOCK = 8`
- buy burst: `SIGNAL_DEDUP_BLOCK = 2`
- This means the fresh telemetry does not point to a new hidden max-open or identity-leak bug.
- The next narrow blocker is observability linkage:
- map each accepted-yet-unexecuted burst row directly to its downstream dedup or scheduling-block reason in a single focused report, especially for the sell-side repeated cluster.

## Validation Result
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-01-20 --end 2026-02-20 --window-id TASK0197_PREWAR_1M --label TASK0197_PREWAR_1M --run-id task0197_prewar_1m_20260322_000239 --skip-post-backtest --log-level INFO`
- Result: passed, fresh isolated month output created with the same summary metrics as TASK-0195
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0197_prewar_1m_20260322_000239 --symbol USDJPY --timeframe M15 --start 2026-02-18T07:00:00+00:00 --end 2026-02-18T10:00:00+00:00 --direction SELL --output backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_sell_burst_2026-02-18.md`
- Result: passed
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0197_prewar_1m_20260322_000239 --symbol USDJPY --timeframe M15 --start 2026-02-09T12:15:00+00:00 --end 2026-02-09T13:00:00+00:00 --direction BUY --output backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_buy_burst_2026-02-09.md`
- Result: passed

## Risks / Limitations
- `blueprint_rearm_audit.py` still links accepted rows to executions only by `signal_time`, so the exact downstream block reason is inferred from correlated management events rather than reported row by row.
- The sell burst still contains a repeated accepted cluster that never links to a trade inside the target window, even though the same explicit key executed earlier at `2026-02-18T06:00:00+00:00`.
