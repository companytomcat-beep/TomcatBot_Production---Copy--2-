# TASK-0195

- ID: TASK-0195
- Title: Rerun USDJPY month after stable blueprint rearm key
- Status: done
- Priority: high
- Dependencies: [TASK-0165, TASK-0194]
- Created At: 2026-03-21 22:02:59
- Updated At: 2026-03-21 22:10:10

## Summary
- Measure the end-to-end one-month USDJPY impact of the stable blueprint rearm identity added in TASK-0194.

## Context
- TASK-0194 proved on the focused `2026-02-09 12:15..15:45 UTC` burst that stable structural identity collapses repeated blueprint re-arming.
- The remaining unknown is whether that local suppression improves the full corrected one-month `USDJPY` calibration run in trade quality, drawdown, and loss-cluster structure.
- The automation rules require continuing unfinished prior work before starting unrelated slices.

## Scope
- In scope:
- rerun the corrected one-month `USDJPY` calibration with the current stable rearm changes
- compare the result against the prior corrected month run from `TASK-0191`
- generate the smallest useful follow-up audit only if the rerun exposes a new dominant blocker
- update task tracking and handoff notes
- Out of scope:
- threshold tuning
- changing risk limits or time-management rules
- broad refactors outside the stable rearm validation path

## Constraints
- Do not change live-facing strategy thresholds just to improve the report.
- Keep the slice limited to validation, evidence capture, and the smallest safe follow-up if a clear bug is exposed.
- Do not overwrite shared report artifacts outside the run directory.

## Assumptions
- `config/profiles/usdjpy_single_symbol_calibration.yaml` remains the correct isolated profile for this measurement.
- The relevant baseline for comparison is `backtest/output/task0191_prewar_1m_20260321_181114`.

## Done Criteria
- [x] The one-month rerun completed or the exact blocker was recorded.
- [x] Before/after metrics versus `TASK-0191` were recorded.
- [x] Any additional audit artifact created in this slice was justified by the rerun result.
- [x] Task tracking and follow-up notes were updated.

## Validation
- Required checks:
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-01-20 --end 2026-02-20 --window-id TASK0195_PREWAR_1M --label TASK0195_PREWAR_1M --run-id task0195_prewar_1m_20260321_220259 --skip-post-backtest --log-level INFO`
- inspect `backtest_report.json`
- inspect `signal_fill_contract_summary.md`
- run `tools/blueprint_rearm_audit.py` on the new run if duplicate suppression impact needs explicit confirmation
- Before/after comparison required: yes
- If yes, compare:
- trades
- profit factor
- net profit
- max drawdown
- duplicate and same-family blocks
- loss-cluster or burst structure if materially changed
- Tests or commands to run:
- targeted rerun command above
- optional focused audit command if needed
- Behavior that must remain unchanged:
- no new contract change beyond the already dirty TASK-0194 wiring

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/in_progress/TASK-0195-rerun-usdjpy-month-after-stable-rearm-2026-03-21_22-02-56.md`
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- Files expected to be created:
- `backtest/output/task0195_prewar_1m_20260321_220259/*`
- Files that must remain unchanged:
- live trading config outside the isolated calibration profile

## Risks / Regression Watch
- Possible failure modes:
- the full rerun may still be dominated by upstream setup quality, hiding any local duplicate-control improvement
- large output artifacts may take time to inspect and summarize
- Sensitive logic that needs extra review:
- blueprint dedup precedence
- same-family gate behavior under repeated range setups
- Rollback or containment note:
- no new code change should be made unless the rerun exposes a specific, bounded bug

## Execution Notes
- Suggested implementation path:
- rerun the one-month isolated calibration
- compare to `TASK-0191`
- inspect duplicate-control evidence
- record the next blocker only if supported by the run artifacts
- Code areas to inspect first:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/signal_dedup.py`
- `backtest/run_backtest.py`
- Important references:
- `task_manager/done/TASK-0194-stabilize-blueprint-rearm-identity-2026-03-21_21-04-45.md`
- `backtest/output/task0191_prewar_1m_20260321_181114`

## Handoff Notes
- If the rerun fails or reveals no measurable change, record the exact evidence and stop without broadening the slice.

## Result
- The full one-month isolated `USDJPY` rerun completed at:
- `backtest/output/task0195_prewar_1m_20260321_220259`
- The stable blueprint rearm identity materially changed throughput and drawdown:
- trades: `69 -> 22`
- generated signals: `80 -> 24`
- scheduled signals: `69 -> 22`
- dedup cooldown blocks: `0 -> 50`
- max-open blocks: `10 -> 0`
- max open positions observed: `10 -> 6`
- net profit: `-1064.34 -> -338.91`
- max drawdown: `32.02% -> 10.75%`
- win rate: `13.04% -> 13.64%`
- Profit factor remains poor:
- `0.011634349030477805 -> 0.0073574043077613005`
- so the duplicate-control fix clearly improved containment, but did not recover strategy quality.

## Validation Result
- Targeted regression tests on the committed path:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py tests/test_signal_dedup.py tests/test_backtest_same_side_family_gate.py -q`
- Result: `35 passed`
- Full rerun:
- `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-01-20 --end 2026-02-20 --window-id TASK0195_PREWAR_1M --label TASK0195_PREWAR_1M --run-id task0195_prewar_1m_20260321_220259 --skip-post-backtest --log-level INFO`
- Result:
- `22` trades
- `-338.9141834395733` net profit
- `0.0073574043077613005` profit factor
- `10.748984749141853%` max drawdown
- Run-local execution audit:
- `backtest/output/task0195_prewar_1m_20260321_220259/trade_execution_audit_summary.md`
- Fill mismatch still exists on market execution:
- `fill_price_open != signal_entry`: `90.91%`
- but this is no longer the dominant throughput issue in this slice.
- Loss-cluster audit:
- `python tools/loss_cluster_time_audit.py --run-dir backtest/output/task0195_prewar_1m_20260321_220259`
- Artifact:
- `backtest/output/task0195_prewar_1m_20260321_220259/loss_cluster_time_mgmt_audit.md`
- New dominant loss days:
- `2026-02-09`: `9` trades, `-136.66`
- `2026-02-18`: `8` trades, `-107.47`
- Dominant bursts after dedup suppression:
- `2026-02-09 12:15..13:00 UTC`: `3` BUY stop-loss trades, `-76.22`
- `2026-02-18 08:00..09:30 UTC`: `5` SELL stop-loss trades, `-70.33`
- Both bursts show:
- `0` protected trades
- `0` time-management closes
- `0` protect updates

## Risks / Limitations
- `tools/blueprint_rearm_audit.py` still reconstructs pre-dedup blueprint acceptance from candle-audit rows, so it is not the primary proof source for post-dedup collapse.
- For this slice, `management_events.csv` and `runtime_flow_stats.duplicate_signal_blocks_dedup = 50` are the reliable evidence that stable rearm identity is now actively blocking repeated signals.
- The next blocker is no longer uncontrolled re-arming.
- The remaining issue is poor setup quality inside smaller buy/sell bursts after duplicate suppression.
