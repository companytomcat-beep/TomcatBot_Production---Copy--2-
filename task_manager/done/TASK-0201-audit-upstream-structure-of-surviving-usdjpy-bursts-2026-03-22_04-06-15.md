- ID: TASK-0201
- Title: Audit upstream structure of surviving USDJPY burst losses
- Status: done
- Priority: high
- Dependencies: [TASK-0197, TASK-0200]
- Created At: 2026-03-22 04:06:15
- Updated At: 2026-03-22 04:09:40

## Summary
- Extend the focused burst audit so it explains the shared upstream setup structure and common exit-candle context of the remaining executed USDJPY loss bursts.

## Context
- TASK-0200 proved that the remaining executed rows are distinct accepted identities, but they still collapse into clustered stop-loss exits before trade management can engage.
- The next safe slice is not another dedup or management change.
- We need a report-level explanation of the upstream structure that those executed rows share:
- `ASIA` killzone
- `D1_RANGE` entry reason
- `Choppy_Wait` bias
- `H4` zone side
- entry-zone bounds and the price path into the shared stop-out candle

## Scope
- In scope:
- extend `tools/blueprint_rearm_audit.py` with executed-row setup-context reporting using existing artifacts only
- add focused regression coverage for the new report section
- regenerate the buy/sell burst markdown reports on `backtest/output/task0197_prewar_1m_20260322_000239`
- Out of scope:
- changing runtime trade logic
- changing risk, cooldown, or threshold configuration
- rerunning the full one-month backtest

## Constraints
- Use only the existing explicit-telemetry run artifacts under `backtest/output/task0197_prewar_1m_20260322_000239`.
- Keep the slice read-only with respect to live/backtest behavior.
- Avoid any overwrite of unrelated dirty documentation files.

## Assumptions
- `blueprint_candle_audit.csv`, `backtest_trades.csv`, and raw timeframe CSVs contain enough context to reconstruct zone bounds and the common stop-out candle.
- The current run directory remains the baseline reference for this slice.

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
- whether the report now explains setup tags, zone bounds, TP reach, and the common exit candle for executed rows
- Tests or commands to run:
- `python tools/blueprint_rearm_audit.py ...`
- Behavior that must remain unchanged:
- accepted-row direct-block linkage and executed-loss mechanics from TASK-0200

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
- zone extraction could silently fall back to incomplete JSON fields
- price-path summary could overstate certainty if raw candle context is missing
- Sensitive logic that needs extra review:
- mapping executed rows to raw-price windows and dominant exit candle
- Rollback or containment note:
- keep the new section derived-only and avoid any coupling to runtime code

## Execution Notes
- Suggested implementation path:
- extract executed-row setup tags and entry-zone bounds from existing audit JSON payloads
- derive TP reach and common stop-out candle context from raw timeframe candles
- regenerate the focused reports and compare sell vs buy burst structure
- Code areas to inspect first:
- `tools/blueprint_rearm_audit.py`
- `tests/test_blueprint_rearm_audit_tool.py`
- `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_candle_audit.csv`
- `backtest/output/task0197_prewar_1m_20260322_000239/backtest_trades.csv`
- `backtest/output/task0197_prewar_1m_20260322_000239/raw_data/USDJPY_M15.csv`
- Important references:
- TASK-0197
- TASK-0200

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Result
- `tools/blueprint_rearm_audit.py` now reports the upstream setup contract of executed burst trades in addition to direct block linkage and executed-loss mechanics.
- The new read-only section exposes, per executed row:
- shared setup tags (`killzone`, `H4` zone, `ITEE` entry reason, blueprint bias)
- exact entry-zone bounds (`tf`, `kind`, `bottom`, `top`)
- whether the emitted entry was already outside the zone in trade direction
- whether raw price action reached `TP1` before exit
- the dominant shared exit candle and whether it swept the full executed `SL` band
- Regenerated focused reports on `backtest/output/task0197_prewar_1m_20260322_000239` show:
- `2026-02-18` sell burst:
- shared tags stay fully aligned: `ASIA`, `D1_RANGE`, `Choppy_Wait`, `PREMIUM`
- `SOFT_UNCERTAIN_REGIME = 5 / 5`
- directional outside-zone entries `3 / 5`
- `TP1` reached before exit `0 / 5`
- dominant exit candle `2026-02-18T10:30:00+00:00` swept the full `153.765 .. 153.769` stop band
- `2026-02-09` buy burst:
- shared tags stay fully aligned: `ASIA`, `D1_RANGE`, `Choppy_Wait`, `DISCOUNT`
- `SOFT_UNCERTAIN_REGIME = 0 / 2`
- directional outside-zone entries `2 / 2`
- `TP1` reached before exit `0 / 2`
- dominant exit candle `2026-02-09T15:00:00+00:00` swept the full `156.174 .. 156.175` stop band
- This narrows the next blocker again:
- both bursts are still accepted under the same upstream `D1_RANGE + Choppy_Wait + ASIA` regime
- neither burst shows any real follow-through to `TP1`
- the main remaining contrast is the sell-side `SOFT_UNCERTAIN_REGIME` path, not dedup, max-open, or time-management plumbing

## Validation Result
- `python -m pytest -p no:cacheprovider tests/test_blueprint_rearm_audit_tool.py -q`
- Result: passed, `3 passed`
- `python -m py_compile tools/blueprint_rearm_audit.py tests/test_blueprint_rearm_audit_tool.py`
- Result: passed
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0197_prewar_1m_20260322_000239 --symbol USDJPY --timeframe M15 --start 2026-02-18T07:00:00+00:00 --end 2026-02-18T10:00:00+00:00 --direction SELL --output backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_sell_burst_2026-02-18.md`
- Result: passed, sell-burst report regenerated with setup-structure and exit-candle sections
- `python tools/blueprint_rearm_audit.py --run-dir backtest/output/task0197_prewar_1m_20260322_000239 --symbol USDJPY --timeframe M15 --start 2026-02-09T12:15:00+00:00 --end 2026-02-09T13:00:00+00:00 --direction BUY --output backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_buy_burst_2026-02-09.md`
- Result: passed, buy-burst report regenerated with setup-structure and exit-candle sections

## Risks / Limitations
- This slice is still audit-only and does not change live or backtest behavior.
- The report now explains shared structure and stop-out context, but it does not yet prove whether `D1_RANGE + Choppy_Wait` should be downgraded, filtered, or semantically split.
