- ID: TASK-0165
- Title: Audit ITEE D1-range and Avandra trigger/conflict paths
- Status: done
- Priority: critical
- Dependencies: [TASK-0164]
- Created At: 2026-03-16 14:45:06
- Updated At: 2026-06-03 18:30:00

## Summary
- Audit the exact code paths that dominate the failed one-month pre-war USDJPY window: ITEE `D1_RANGE` gating and Avandra trigger/zone-conflict rejection paths.

## Context
- `2026-02-09` was volatile yet mostly died at `D1_RANGE`.
- `2026-02-11` was volatile yet mostly died at `STATE_NOT_EXECUTE_READY`, with Avandra reasons led by `SWEEP_DIRECTION_CONFLICT_WITH_H4_ZONE` and `NO_TRIGGER`.
- The user explicitly asked for technical root-cause work, not blind filter softening.

## Scope
- In scope:
- audit ITEE MTF bias construction around `D1_RANGE`
- audit Avandra side selection, sweep conflict, and displacement trigger requirements
- map suspicious reasons back to exact source locations
- identify the next smallest safe instrumentation or fix task
- Out of scope:
- changing thresholds without proof
- large refactors

## Constraints
- No blind tuning.
- Changes, if any, must be justified by the audited path behavior.

## Assumptions
- The dominant failure reasons seen in TASK-0164 are sufficient to localize the next technical root causes.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- source audit on `core/itee/*` and `core/avandra_v9/*`
- exact reason-to-source mapping for the dominant rejections
- Before/after comparison required: no

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- Files expected to be created:
- this task file

## Risks / Regression Watch
- Possible failure modes:
- dominant reason may still hide a deeper upstream data issue
- source code may need more instrumentation before a safe fix is possible

## Execution Notes
- Suggested implementation path:
- trace `D1_RANGE` generation in ITEE
- trace `NO_TRIGGER` and `SWEEP_DIRECTION_CONFLICT_WITH_H4_ZONE` in Avandra
- propose the next smallest fix or instrumentation step

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Interim Result
- Two real Avandra bugs were found and fixed:
- MTF conflict demotion was asymmetric and only handled `H4 bullish / H1 bearish`; the mirror case was missing.
- displacement trigger validation ignored trade direction completely.
- Regression coverage was added for both paths.
- Validation passed:
- `python -m pytest tests/test_avandra_sweep_displacement_delta.py tests/test_avandra_golden_fixture.py tests/test_strategy_blueprint_runtime_bridge.py tests/test_blueprint_orchestrator_stubbed.py`
- Result: `29 passed`
- Measured one-month pre-war reruns:
- after conflict-fix only:
- trades `20 -> 22`
- accepted signals on `2026-02-11`: `0 -> 8`
- profit factor `0.6077 -> 0.5755`
- wall time improved from about `150.5s` to `126.8s`
- after displacement-direction fix on top:
- trades `22 -> 13`
- scheduled signals `22 -> 13`
- RR blocks `19 -> 5`
- profit factor `0.5755 -> 0.1147`
- this strongly suggests many previous trades depended on technically invalid trigger direction, but the remaining valid path is still low-quality

## Current Finding
- The dominant unresolved bottleneck is still `ITEE/D1_RANGE`.
- The Avandra path is now technically cleaner, but strategy quality remains poor after invalid trigger removal.

## Latest Interim Finding
- TASK-0167 and TASK-0168 closed two more real leaks:
- AVANDRA was promoting `NO_TRIGGER` observations into `CONDITIONAL`
- active runtime was accepting direction-conflicted setups where ITEE bias and AVANDRA side disagreed
- After both fixes, the active one-month pre-war USDJPY run has:
- `0` trades
- `0` accepted signals
- `301` surfaced direction-conflict rows
- conflict split:
- bullish ITEE bias + AVANDRA `SELL`: `178`
- bearish ITEE bias + AVANDRA `BUY`: `123`
- This means the open blocker is no longer hidden leakage.
- The open blocker is now a semantic mismatch between:
- ITEE directional probe logic
- AVANDRA side-generation from H4 zone / sweep logic

## Next Slice
- Range-probe hard blocking was scoped down and is no longer the main issue.
- The open blocker is now narrower and stronger:
- `D1_RANGE` vetoes `87` AVANDRA-ready traps (`77` set-ready + `10` conditional) during the audited month.
- The next slice should implement and validate an explicit range-regime contract instead of hidden bypass knobs.

## Changed Files So Far
- `core/avandra_v9/engine.py`
- `core/avandra_v9/trap_engine.py`
- `tests/test_avandra_golden_fixture.py`
- `tests/test_avandra_sweep_displacement_delta.py`
- `task_manager/index.md`

## New Interim Finding
- `TASK-0170` implemented the explicit active-runtime `D1_RANGE` contract and released the blocked `SELL/PREMIUM` range setups.
- One-month pre-war USDJPY comparison:
- accepted signals `3 -> 46`
- trades `2 -> 9`
- `D1_RANGE` rows `928 -> 885`
- quality is still poor, but the contract leak was real and is now fixed.
- The remaining blocked `D1_RANGE + SET-READY` rows are now only:
- `34` rows of `BUY + DISCOUNT`
- These rows are not blocked by the new range contract anymore.
- They are already `NO_TRADE` before the entry gate because the orchestrator records:
- `reasons = ["VETO_DATA_ERROR"]`
- `vetoes.data_error = true`
- candle-audit `ghost_json` is empty on those rows
- This strongly points to the next root cause being in:
- Ghost runner execution preconditions, or
- Ghost data-error mapping for those buy-side range cases

## Latest Ghost Finding
- `TASK-0171` confirmed and fixed the Ghost-side root cause.
- The blocked `BUY + DISCOUNT + SET-READY` rows were failing Ghost `G1` with false `ERR_INCOMPLETE_DATA`.
- Raw data proved the rejected gaps were valid broker weekend closures:
- H4 `Friday 20:00 -> Monday 00:00`
- H1 `Friday 23:00 -> Monday 00:00`
- M15 `Friday 23:45 -> Monday 00:00`
- After the Ghost fix:
- blocked `BUY/DISCOUNT + SET-READY + D1_RANGE` rows: `34 -> 0`
- accepted signals: `46 -> 80`
- trades: `9 -> 15`
- generated buys: `1 -> 35`
- The next dominant bottleneck is no longer Ghost.
- It is now clearly throughput:
- `OPEN_POSITION_SAME_SIDE_LIMIT = 58`

## Latest Throughput Finding
- `TASK-0172` was revalidated and closed after restoring broken partial wiring in the family-aware same-side gate.
- The current one-month USDJPY rerun on `2026-03-21` exactly matches the prior validated `2026-03-17` family-aware run:
- generated signals: `80`
- scheduled signals: `15`
- executed trades: `15`
- duplicate family blocks: `58`
- profit factor: `0.004107153803734467`
- This means the open blocker is no longer incomplete gate implementation.
- The next root-cause slice should inspect:
- family-key granularity and distribution across blocked rows, or
- upstream concentration of same-side candidates before the gate.

## Latest Family-Key Finding
- `TASK-0179` replaced the coarse family key with the dedicated price-bucket family key in the active backtest path.
- Validation passed:
- `python -m pytest -p no:cacheprovider tests/test_backtest_same_side_family_gate.py tests/test_strategy_blueprint_runtime_bridge.py -q`
- `python -m py_compile backtest/run_backtest.py tests/test_backtest_same_side_family_gate.py`
- One-month pre-war USDJPY rerun:
- `backtest/output/task0179_prewar_1m_20260321_100043/backtest_report.json`
- Result:
- `OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT: 58 -> 0`
- `duplicate_signal_blocks: 58 -> 0`
- `orders_skipped_portfolio_risk: 0 -> 58`
- `portfolio_risk_reasons = { PORTFOLIO_CORRELATION_GROUP_LIMIT: 31, PORTFOLIO_SYMBOL_RISK_LIMIT: 27 }`
- trades stayed `15`
- profit factor stayed `0.004107153803734467`
- This proves the same-side family gate is no longer the active throughput blocker.
- The next dominant blocker is portfolio-risk enforcement, not duplicate-family locking.

## Latest Portfolio-Risk Finding
- `TASK-0180` fixed a real correlation-guard contract bug in `core/portfolio_risk.py`.
- The guard was counting repeated positions on the same symbol, but correlation groups are supposed to limit distinct correlated symbols.
- Validation passed:
- `python -m pytest -p no:cacheprovider tests/test_portfolio_risk.py tests/test_backtest_same_side_family_gate.py tests/test_strategy_blueprint_runtime_bridge.py -q`
- `python -m py_compile core/portfolio_risk.py tests/test_portfolio_risk.py`
- One-month pre-war USDJPY rerun:
- `backtest/output/task0180_prewar_1m_20260321_101825/backtest_report.json`
- Result:
- trades `15 -> 20`
- `PORTFOLIO_CORRELATION_GROUP_LIMIT: 31 -> 0`
- total portfolio-risk blocks `58 -> 49`
- remaining portfolio-risk reason: `PORTFOLIO_SYMBOL_RISK_LIMIT = 49`
- profit factor worsened slightly: `0.004107153803734467 -> 0.0029668172897124993`
- This means the duplicated cross-symbol guard is gone.
- The active throughput blocker is now only the explicit symbol-risk cap contract.

## Latest Symbol-Risk Audit
- `TASK-0183` audited the remaining symbol-risk cap without touching the live config.
- A dedicated calibration profile was created at:
- `config/profiles/usdjpy_single_symbol_calibration.yaml`
- The only change in that profile is:
- `risk.portfolio_risk_enabled: false`
- One-month pre-war USDJPY rerun:
- `backtest/output/task0183_prewar_1m_20260321_102941/backtest_report.json`
- Result versus the protected run from `TASK-0180`:
- trades `20 -> 62`
- portfolio-risk blocks `49 -> 0`
- profit factor `0.0029668172897124993 -> 0.002046075704803714`
- max drawdown `9.20% -> 31.27%`
- max open positions observed `4 -> 10`
- This means the symbol-risk cap is not just dead contamination.
- Removing the portfolio-risk layer unlocks throughput, but it clearly degrades capital protection and overall quality.
- The next blocker is therefore not a hidden risk-layer bug.
- It is upstream setup quality and trade-management behavior under higher concurrency.

## Latest Loss-Cluster Audit
- `TASK-0185` added a repeatable audit tool at `tools/loss_cluster_time_audit.py` and ran it on:
- `backtest/output/task0183_prewar_1m_20260321_102941`
- Generated artifact:
- `backtest/output/task0183_prewar_1m_20260321_102941/loss_cluster_time_mgmt_audit.md`
- The isolated run still clusters losses primarily on:
- `2026-02-09`: `23` trades, `-592.47`
- `2026-02-06`: `11` trades, `-151.51`
- `2026-02-25`: `8` trades, `-145.50`
- Worst burst:
- `2026-02-09 12:15..16:00 UTC`
- `15` buy trades
- all `stop_loss`
- net PnL `-427.06`
- no time-management protection or SL tightening on that burst
- Time-management is active but not the dominant root cause:
- `TIME_MGMT_EDGE_INVALID_PROTECTED = 29`
- `TIME_MGMT_PROTECT_UPDATE = 16`
- `TIME_MGMT_CLOSE_EDGE_INVALID = 2`
- Stop-loss trades with SL movement lost far less on average:
- unchanged SL: `43` trades, mean `-21.67`
- moved SL: `17` trades, mean `-6.72`
- This narrows the next slice:
- inspect why the dominant `2026-02-09` long burst never reached time-management protection and why buy-side entries there collapse directly to full stop-loss.

## Latest Time-Management Burst Finding
- `TASK-0186` added `tools/time_mgmt_burst_audit.py` and generated:
- `backtest/output/task0183_prewar_1m_20260321_102941/time_mgmt_burst_audit.md`
- The `2026-02-09 12:15..16:00 UTC` buy burst does not hide a silent time-management failure.
- Out of the `15` burst trades, only ticket `15` even left grace.
- Ticket `15` reached protection at `2026-02-09T15:15:00+00:00` with progress `-0.735R`, already outside the active tighten band of `+/-0.2R`, so no protect update was contractually allowed.
- The other `14` burst trades never left grace at all.
- Comparator tickets `13` and `14` prove the guardian does tighten when a trade reaches protection inside that band.
- This means the next blocker is upstream of time-management:
- abnormal initial-risk / stop width on the lead buy
- and buy-side setup quality degradation before protection begins

## Latest Diagnostic-Contract Finding
- `TASK-0187` fixed a telemetry blind spot in the active blueprint audit path.
- Candle-audit rows now record the final emitted signal levels separately from the raw orchestrator snapshot:
- `emitted_signal_entry`
- `emitted_signal_sl`
- `emitted_signal_tp1`
- `emitted_signal_rr`
- `emitted_signal_risk_scale_factor`
- `emitted_signal_id`
- Regression coverage proves `orchestrator_tp1` can differ from `emitted_signal_tp1` when the runtime TP selector skips the first target on the RR floor.
- This matters directly to the open `2026-02-09` burst investigation:
- the old audit row could mislead manual analysis into reading the wrong TP geometry
- the next slice can now trace the lead `2026-02-09 12:00 UTC` buy from true emitted levels instead of the raw orchestrator candidate list

## Latest Signal-Fill Bridge Finding
- `TASK-0188` added `tools/signal_fill_bridge_audit.py` and reproduced the lead-buy geometry on a focused USDJPY run:
- `backtest/output/task0188_usdjpy_signal_fill_20260321_150416`
- Report:
- `backtest/output/task0188_usdjpy_signal_fill_20260321_150416/signal_fill_bridge_audit.md`
- Ticket `15` confirms the wide-loss burst is not coming from a late execution-management mutation.
- The accepted setup at `2026-02-09 12:00 UTC` emitted:
- BUY entry `156.8885`
- SL `156.174545`
- TP1 `157.652`
- The emitted entry sat outside both:
- signal bar range `156.567 .. 156.663`
- next execution bar range `156.565 .. 156.643`
- The backtest still executed at next-bar open `156.618`, then post-fill re-anchored to:
- SL `155.904`
- TP `157.381`
- preserving the original risk/reward distances
- This isolates the next blocker away from time-management and toward a contract mismatch between:
- blueprint zone-style entry geometry
- next-bar scheduled market execution in backtest
- The next safe slice should audit intended execution semantics before any threshold or stop-width change.

## Latest Contract Summary Finding
- `TASK-0189` extended `tools/signal_fill_bridge_audit.py` with a multi-trade summary mode and ran it on:
- `backtest/output/task0183_prewar_1m_20260321_102941`
- Report:
- `backtest/output/task0183_prewar_1m_20260321_102941/signal_fill_contract_summary.md`
- The isolated one-month USDJPY run confirms the contract mismatch is systemic:
- fill differed from emitted entry: `62 / 62`
- post-fill re-anchor applied: `62 / 62`
- emitted entry outside signal bar: `48 / 62`
- emitted entry outside execution bar: `47 / 62`
- emitted entry outside both bars: `39 / 62`
- reward distance preserved after fill: only `20 / 62`
- Highest concentrations of outside-both cases:
- `2026-02-09`: `11`
- `2026-02-18`: `11`
- This upgrades the blocker from a single-ticket anomaly to a run-level contract failure.
- The next safe slice should define and enforce one explicit execution semantic:
- market-ready blueprint entries aligned to next-bar market fills
- or zone-touch entries that must wait for price interaction before scheduling

## Latest Entry-Anchor Contract Finding
- `TASK-0190` converted the execution semantic from an implicit assumption into an explicit, opt-in contract.
- Added `strategy_blueprint.entry_anchor_mode` with:
- `SETUP_ENTRY` as the legacy default
- `SIGNAL_BAR_CLOSE` as the market-order-aligned alternative
- Runtime bridge now resolves signal-bar close from the configured entry timeframe only when that opt-in mode is enabled.
- Emitted telemetry now records the chosen anchor mode so future candle-audit and signal-fill reports can distinguish runs cleanly.
- The isolated USDJPY calibration profile now enables:
- `strategy_blueprint.entry_anchor_mode: signal_bar_close`
- Targeted validation passed:
- `python -m pytest -p no:cacheprovider -q tests/test_strategy_blueprint_runtime_bridge.py -k "entry_anchor or executable_signal or candle_audit"`
- `3 passed`
- No backtest rerun was performed in this slice because `docs/trade_execution_audit_summary.md` was already dirty and the current backtest path would overwrite that shared artifact.
- This means the contract is now explicitly codified, but its run-level effect is still unmeasured.
- The next safe slice should isolate or redirect the shared audit-summary output, then rerun the one-month USDJPY calibration with `signal_bar_close` and compare:
- signal/fill mismatch frequency
- trade throughput
- PF and drawdown

## Latest Signal-Bar-Close Validation Finding
- `TASK-0191` isolated `trade_execution_audit_summary.md` to each run directory, so month reruns no longer overwrite the dirty shared `docs/trade_execution_audit_summary.md`.
- The rerun also exposed and fixed one real runtime bug in the new anchor path:
- `core/strategy_blueprint/runtime_bridge.py` used `math.isfinite` without importing `math`
- Targeted validation passed after the fix:
- `python -m pytest -p no:cacheprovider -q tests/test_backtest_trade_execution_summary.py`
- `python -m pytest -p no:cacheprovider -q tests/test_strategy_blueprint_runtime_bridge.py -k "entry_anchor or executable_signal or candle_audit"`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py backtest/run_backtest.py tests/test_backtest_trade_execution_summary.py tests/test_strategy_blueprint_runtime_bridge.py`
- Isolated rerun:
- `backtest/output/task0191_prewar_1m_20260321_181114/backtest_report.json`
- Fresh mismatch report:
- `backtest/output/task0191_prewar_1m_20260321_181114/signal_fill_contract_summary.md`
- Result versus the isolated baseline from `TASK-0183`:
- trades: `62 -> 69`
- profit factor: `0.002046075704803714 -> 0.011634349030477805`
- net profit: `-1044.49 -> -1064.34`
- max drawdown: `31.27% -> 32.02%`
- win rate: `8.06% -> 13.04%`
- RR quality blocks: `11 -> 0`
- fill differed from emitted entry: `62 / 62 -> 61 / 69`
- emitted entry outside signal bar: `48 / 62 -> 0 / 69`
- emitted entry outside execution bar: `47 / 62 -> 6 / 69`
- emitted entry outside both bars: `39 / 62 -> 0 / 69`
- reward distance preserved after fill: `20 / 62 -> 69 / 69`
- This means the signal-to-fill geometry mismatch is no longer the dominant unresolved blocker.
- The market-ready anchor contract materially cleaned execution geometry, but strategy quality is still far below acceptable and drawdown worsened slightly.
- The next best slice is to audit the remaining loss clusters and time-management behavior on the corrected `signal_bar_close` run instead of continuing to chase fill-contract mismatches.

## Latest Corrected-Run Loss-Cluster Finding
- `TASK-0192` reran the loss-cluster and burst-level time-management audits on:
- `backtest/output/task0191_prewar_1m_20260321_181114`
- Generated artifacts:
- `backtest/output/task0191_prewar_1m_20260321_181114/loss_cluster_time_mgmt_audit.md`
- `backtest/output/task0191_prewar_1m_20260321_181114/time_mgmt_burst_audit.md`
- Versus the earlier isolated baseline from `TASK-0183`:
- `2026-02-09` remains the worst loss day, but its net loss improved from `-592.47` to `-466.69`
- the dominant burst shrank from `15` buy stop-outs / `-427.06` to `10` buy stop-outs / `-279.72`
- the corrected burst no longer shows any trade leaving the `12`-bar grace window:
- all `10` trades had `max_age <= 12`
- `0` protect updates
- `0` eligible protection bars
- same-run comparator tickets `14` and `15` still received valid protect updates, so the burst does not indicate a hidden time-management regression
- The strongest new upstream pattern is repeated acceptance, not management failure:
- `blueprint_candle_audit.csv` shows `15` consecutive accepted `BUY` signals from `2026-02-09 12:15` through `15:45`
- all share the same signature:
- `EXECUTE_READY + BUY + D1_RANGE + Choppy_Wait + SET-READY + DISCOUNT`
- reconstructed open-position counts show only `10` of those `15` accepted signals executed because the book was already at the global `10`-position cap from `13:00` through `14:00`
- Strong inference now:
- the remaining blocker has moved upstream from time-management and fill geometry into repeated same-regime buy re-arming under the active blueprint contract
- The next safe slice should inspect:
- setup-family / duplicate gating behavior in that `2026-02-09 12:15..15:45` window
- and the exact blueprint re-acceptance path that kept producing new buys until `max_open` became the only brake

## Latest Rearm-Key Finding
- `TASK-0193` added a reusable diagnostic report at:
- `tools/blueprint_rearm_audit.py`
- Generated artifact:
- `backtest/output/task0191_prewar_1m_20260321_181114/blueprint_rearm_audit.md`
- The corrected `2026-02-09 12:15..15:45 UTC` burst now has a code-backed explanation:
- accepted blueprint `BUY` rows: `15`
- executed trades linked by signal time: `10`
- accepted rows inferred to hit the global `max_open_trades` ceiling: `5`
- unique effective dedup keys: `15 / 15`
- unique fallback dedup keys without `signal_id`: `1 / 15`
- unique setup-family keys: `15 / 15`
- This means the repeated burst is not primarily a missing gate toggle.
- It is a contract problem in the identity used by the gates:
- signal cooldown is bypassed by per-bar timestamp-based blueprint `signal_id`
- same-family gating is bypassed by per-bar absolute entry-price ATR buckets
- Therefore the current runtime treats every bar in that burst as a fresh setup until the global book cap becomes the only brake.
- The next safe slice is now narrower:
- define and validate a stable blueprint re-arm identity before any threshold tuning or trade-management change

## Latest Stable-Rearm Fix Finding
- `TASK-0194` implemented the stable rearm identity in the active blueprint path.
- The new runtime key is anchored to structural setup context instead of per-bar timestamps or emitted entry drift:
- `symbol + side + entry_zone(tf/kind/bounds) + AVANDRA h4_zone/killzone + ITEE entry_reason/combined_bias`
- Wiring changes:
- `core/strategy_blueprint/runtime_bridge.py` emits stable `rearm_key` and `setup_family_key`
- `core/signal_dedup.py` prefers `rearm_key` over `signal_id`
- `backtest/run_backtest.py` prefers explicit signal `setup_family_key` over the old ATR entry bucket
- Focused real-data validation on:
- `backtest/output/task0194_preburst_20260321_210445`
- burst window `2026-02-09 12:15..15:45 UTC` versus the prior corrected run from `TASK-0191`:
- `SIGNAL_DEDUP_BLOCK: 0 -> 11`
- BUY trades linked by signal time: `10 -> 3`
- the blocked burst collapsed into only two stable rearm identities:
- `156.455000..156.455000`
- `156.643000..156.646000`
- This means the repeated same-regime burst is no longer free to re-arm every bar through timestamp-only identity churn.
- The remaining open question is no longer the absence of a stable duplicate-control identity.
- The next best slice is to rerun the full corrected one-month USDJPY calibration and measure whether this local burst suppression improves:
- trade throughput quality
- profit factor
- drawdown
- remaining cluster structure

## Latest Full-Month Stable-Rearm Validation Finding
- `TASK-0195` reran the corrected one-month isolated `USDJPY` calibration on:
- `backtest/output/task0195_prewar_1m_20260321_220259`
- Versus the prior corrected month run from `TASK-0191`:
- generated signals: `80 -> 24`
- scheduled signals: `69 -> 22`
- executed trades: `69 -> 22`
- dedup cooldown blocks: `0 -> 50`
- max-open blocks: `10 -> 0`
- max open positions observed: `10 -> 6`
- net profit: `-1064.34 -> -338.91`
- max drawdown: `32.02% -> 10.75%`
- win rate: `13.04% -> 13.64%`
- profit factor worsened slightly but remains unusably low:
- `0.011634349030477805 -> 0.0073574043077613005`
- Management events on the original `2026-02-09 12:15..15:45 UTC` burst now show explicit `SIGNAL_DEDUP_BLOCK` rows keyed by stable `REARM|...` identities, while only one row hit `OPEN_POSITION_SAME_SETUP_FAMILY_LIMIT`.
- This means the stable rearm identity is no longer a local-only fix.
- It is materially suppressing repeated same-regime signals across the full month.
- `TASK-0195` also added a fresh loss-cluster audit:
- `backtest/output/task0195_prewar_1m_20260321_220259/loss_cluster_time_mgmt_audit.md`
- The dominant remaining loss concentrations are now:
- `2026-02-09`: `9` trades, `-136.66`
- `2026-02-18`: `8` trades, `-107.47`
- Worst remaining bursts:
- `2026-02-09 12:15..13:00 UTC`: `3` BUY stop-loss trades, `-76.22`
- `2026-02-18 08:00..09:30 UTC`: `5` SELL stop-loss trades, `-70.33`
- Both bursts show no meaningful time-management protection:
- `0` protected trades
- `0` time-management closes
- `0` protect updates
- This sharply narrows the next blocker.
- It is no longer uncontrolled burst re-arming or max-open saturation.
- The next safe slice should inspect the remaining `2026-02-18` SELL burst semantics and setup quality in the active blueprint path, then compare that sell-side failure mode against the smaller surviving `2026-02-09` BUY burst.

## Latest Observability Finding
- `TASK-0196` exposed explicit accepted-signal identity in the active telemetry path:
- `emitted_signal_rearm_key`
- `emitted_signal_setup_family_key`
- `emitted_signal_blueprint_killzone`
- `emitted_signal_blueprint_bias`
- Wiring changes:
- `core/strategy_blueprint/runtime_bridge.py` now persists those fields in the emitted signal snapshot
- `core/strategy_blueprint/telemetry.py` surfaces them into `blueprint_candle_audit.csv`
- `tools/blueprint_rearm_audit.py` now prefers explicit identity fields and falls back cleanly for older runs
- Validation passed:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py tests/test_blueprint_rearm_audit_tool.py -q`
- `27 passed`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py core/strategy_blueprint/telemetry.py tools/blueprint_rearm_audit.py tests/test_strategy_blueprint_runtime_bridge.py tests/test_blueprint_rearm_audit_tool.py`
- Backward-compatible comparison artifacts on the existing `TASK-0195` run:
- `backtest/output/task0195_prewar_1m_20260321_220259/blueprint_rearm_sell_burst_2026-02-18.md`
- `backtest/output/task0195_prewar_1m_20260321_220259/blueprint_rearm_buy_burst_2026-02-09.md`
- Fallback reconstruction on the historical run now shows:
- `2026-02-18` SELL burst: `13` accepted, `5` executed, `12` unique setup-family keys, `0` inferred max-open skips
- `2026-02-09` BUY burst: `4` accepted, `2` executed, `4` unique setup-family keys, `0` inferred max-open skips
- Important limitation:
- those counts still come from fallback reconstruction because the existing `TASK-0195` candle-audit file predates the new telemetry fields
- This means the current evidence no longer points to a simple remaining dedup leak or max-open saturation on those surviving bursts.
- The next safe slice should rerun a focused corrected burst window or the next isolated calibration with the new telemetry, then compare explicit accepted `rearm_key` clusters against:
- the `2026-02-18` SELL loss burst
- the `2026-02-09` BUY loss burst
- unresolved accepted-but-unexecuted rows

## Latest Explicit-Telemetry Rerun Finding
- `TASK-0197` reran the isolated one-month USDJPY calibration on:
- `backtest/output/task0197_prewar_1m_20260322_000239`
- Behavior stayed exactly aligned with `TASK-0195`:
- trades `22`
- net profit `-338.9141834395733`
- profit factor `0.0073574043077613005`
- win rate `13.636363636363635%`
- max drawdown unchanged at `10.75%`
- Fresh focused reports with explicit accepted identities:
- `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_sell_burst_2026-02-18.md`
- `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_buy_burst_2026-02-09.md`
- Explicit identity coverage on the targeted bursts is now complete:
- sell burst `2026-02-18 07:00..10:00 UTC`: explicit `rearm_key` rows `13 / 13`, explicit `setup_family_key` rows `13 / 13`
- buy burst `2026-02-09 12:15..13:00 UTC`: explicit `rearm_key` rows `4 / 4`, explicit `setup_family_key` rows `4 / 4`
- The surviving bursts compress into repeated structural identities:
- sell burst: `13` accepted rows collapse into `6` explicit rearm keys
- buy burst: `4` accepted rows collapse into `3` explicit rearm keys
- The formerly unresolved no-trade rows now have a narrower explanation:
- sell cluster `153.381000..153.395000` had already produced a linked trade at `2026-02-18T06:00:00+00:00`; later accepted rows at `07:00`, `07:15`, and `07:30` share the same explicit key and coincide with downstream `SIGNAL_DEDUP_BLOCK` events
- buy cluster `156.455000..156.455000` had already produced a linked trade at `2026-02-09T10:00:00+00:00`; the later `12:15` accepted row shares that key and coincides with a `SIGNAL_DEDUP_BLOCK` event showing cooldown remaining `3`
- Within the target windows:
- sell-side management events include `8` `SIGNAL_DEDUP_BLOCK` rows
- buy-side management events include `2` `SIGNAL_DEDUP_BLOCK` rows
- This means the fresh telemetry does not indicate a remaining identity leak or max-open saturation bug.
- The next blocker is now narrower:
- expose a direct accepted-row to downstream block-reason linkage so repeated accepted-but-unexecuted sell rows can be classified without manual event correlation.

## Latest Direct-Block Linkage Finding
- `TASK-0198` closed the remaining sell-side observability gap in the focused audit tool.
- `tools/blueprint_rearm_audit.py` now loads `management_events.csv` and upgrades an unexecuted accepted row only when it finds:
- an exact same-time `event.key == effective_dedup_key`, or
- an exact same-time `detail.signal_key == fallback_dedup_key`
- Targeted validation passed:
- `python -m pytest -p no:cacheprovider tests/test_blueprint_rearm_audit_tool.py -q`
- `python -m py_compile tools/blueprint_rearm_audit.py tests/test_blueprint_rearm_audit_tool.py`
- Regenerated focused real-data report:
- `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_sell_burst_2026-02-18.md`
- Result on the surviving sell burst `2026-02-18 07:00..10:00 UTC`:
- accepted-yet-unexecuted rows with direct block links: `8 / 8`
- unresolved after direct matching: `0`
- linked downstream reason: `SIGNAL_DEDUP_BLOCK / COOLDOWN_ACTIVE = 8`
- row-level link basis for all eight no-trade rows: `EVENT_KEY_EXACT`
- This means the remaining sell burst no longer has any accepted-but-unexecuted rows that require manual correlation or loose inference.
- The next safe slice should shift away from observability plumbing and toward the surviving executed keys:
- apply the same direct-link classification to the smaller `2026-02-09` buy burst for completeness
- then inspect the setup quality and loss mechanics of the sell-side keys that still do execute

## Latest Buy-Side Direct-Link Finding
- `TASK-0199` applied the same exact management-event linkage to the focused buy burst:
- `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_buy_burst_2026-02-09.md`
- Targeted validation passed:
- `python -m pytest -p no:cacheprovider tests/test_blueprint_rearm_audit_tool.py -q`
- Regenerated buy-burst result on `2026-02-09 12:15..13:00 UTC`:
- accepted-yet-unexecuted rows with direct block links: `2 / 2`
- unresolved after direct matching: `0`
- linked downstream reason: `SIGNAL_DEDUP_BLOCK / COOLDOWN_ACTIVE = 2`
- row-level link basis for both no-trade rows: `EVENT_KEY_EXACT`
- direct cooldown evidence:
- `12:15` row matched cooldown `3`
- `13:00` row matched cooldown `11`
- This means neither surviving burst now contains accepted-but-unexecuted rows that still rely on manual inference.
- The observability question is closed on both sides.
- The next safe slice should move to executed-key diagnosis:
- inspect the setup quality and loss mechanics of the surviving executed `SELL` keys on `2026-02-18`
- then compare that sell-side failure mode against the smaller executed `BUY` burst on `2026-02-09`

## Latest Executed-Burst Loss-Mechanics Finding
- `TASK-0200` extended `tools/blueprint_rearm_audit.py` so the focused burst report now classifies executed trades as well as accepted-but-unexecuted rows.
- Fresh regenerated reports on:
- `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_sell_burst_2026-02-18.md`
- `backtest/output/task0197_prewar_1m_20260322_000239/blueprint_rearm_buy_burst_2026-02-09.md`
- The surviving executed bursts now show a common failure signature:
- all executed rows exit via `stop_loss`
- no executed row receives a `TIME_MGMT_PROTECT_UPDATE`
- no executed row shows any stop-loss movement
- exits are tightly clustered onto one shared exit timestamp per burst
- `2026-02-18` sell burst:
- executed trades `5`
- distinct executed keys `5`
- dominant exit time `2026-02-18T10:30:00+00:00` for all `5`
- median setup RR `1.311`
- median realized RR `-0.913`
- median favorable excursion `0.168R`
- median adverse excursion `1.026R`
- `2026-02-09` buy burst:
- executed trades `2`
- distinct executed keys `2`
- dominant exit time `2026-02-09T15:00:00+00:00` for both `2`
- median setup RR `1.343`
- median realized RR `-0.948`
- median favorable excursion `0.081R`
- median adverse excursion `1.120R`
- This means the blocker has narrowed again:
- remaining burst losses are no longer explained by accepted-row linkage gaps
- and are no longer explained by duplicate-control leakage
- they are distinct accepted setups that still collapse together before management can engage
- The next safe slice should inspect the shared upstream structure of those executed keys:
- same `ASIA` killzone
- same `D1_RANGE` entry reason
- same `Choppy_Wait` blueprint bias
- plus the zone bounds and price-path context around the common exit timestamps

## Latest Upstream-Structure Finding
- `TASK-0201` extended `tools/blueprint_rearm_audit.py` with executed-row setup-context and dominant exit-candle reporting.
- The focused reports on `backtest/output/task0197_prewar_1m_20260322_000239` now prove that both surviving executed bursts still share the same upstream acceptance contract:
- `ASIA` killzone
- `D1_RANGE` entry reason
- `Choppy_Wait` blueprint bias
- zone-bounded `OB_FVG` entries on `M15`
- Both windows still show no follow-through to `TP1` before the shared stop-out candle:
- sell burst `2026-02-18`: `0 / 5`
- buy burst `2026-02-09`: `0 / 2`
- Both windows also end with one dominant `M15` stop-out candle that sweeps the full executed stop band:
- sell: `2026-02-18T10:30:00+00:00`, `SL band 153.765 .. 153.769`
- buy: `2026-02-09T15:00:00+00:00`, `SL band 156.174 .. 156.175`
- The strongest remaining asymmetry is now sell-side only:
- sell burst rows carrying `SOFT_UNCERTAIN_REGIME`: `5 / 5`
- buy burst rows carrying `SOFT_UNCERTAIN_REGIME`: `0 / 2`
- This shifts the next safe slice toward upstream semantic quality, especially:
- whether `D1_RANGE + Choppy_Wait + ASIA + SOFT_UNCERTAIN_REGIME` should still stay executable on the surviving sell path
- and whether the shared `D1_RANGE + Choppy_Wait` contract needs a sharper distinction between low-follow-through trap confirmations and valid continuation entries

## Latest Accepted-Regime Context Finding
- `TASK-0202` extended `tools/blueprint_rearm_audit.py` again, but still in read-only mode, so accepted rows now expose their direct ITEE regime signature instead of requiring manual JSON inspection.
- Fresh focused reports on `backtest/output/task0197_prewar_1m_20260322_000239` now make the sell vs buy asymmetry explicit at acceptance time:
- sell burst `2026-02-18 07:00..10:00 UTC`:
- accepted rows `13 / 13` are `Near Exhaustion`
- accepted rows `13 / 13` carry ITEE uncertain regime and `SOFT_UNCERTAIN_REGIME`
- accepted label signature is fully concentrated on `D1/H4/H1 = RANGE / RANGE / UP`
- accepted `TES` stays in `51.260 .. 54.964`
- orchestrator size factor spans `0.250 .. 0.500`
- buy burst `2026-02-09 12:15..13:00 UTC`:
- accepted rows `4 / 4` are `Weakening`
- accepted rows `0 / 4` carry ITEE uncertain regime
- accepted label signature is fully concentrated on `D1/H4/H1 = RANGE / UP / DOWN`
- accepted `TES` stays at `36.719`
- This means the remaining sell-side question is now much narrower and code-backed:
- the active runtime is still allowing one specific accepted regime path
- `D1_RANGE + Choppy_Wait + RANGE/RANGE/UP + TES 51..55 + SOFT_UNCERTAIN_REGIME`
- while the smaller buy comparator keeps the same `D1_RANGE + Choppy_Wait` umbrella but without the uncertainty band
- The next safe slice should stay under `TASK-0165` and decide, using this now-explicit contrast, whether that sell-side uncertain path should be hard-blocked or otherwise semantically separated from the non-uncertain comparator path.

## Latest Explicit Uncertain-Gate Finding
- `TASK-0203` tightened the explicit `D1_RANGE` bypass in `core/strategy_blueprint/runtime_bridge.py` so ITEE-uncertain rows can no longer promote through the range contract.
- The gate now surfaces a dedicated rejection reason:
- `D1_RANGE_UNCERTAIN_REGIME`
- Targeted validation passed:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- `4 passed`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- Fresh isolated month rerun:
- `backtest/output/task0203_prewar_1m_20260322_060502`
- Real-data impact versus `TASK-0197`:
- trades: `22 -> 13`
- blueprint accepted rows: `74 -> 44`
- accepted uncertain rows: `30 -> 0`
- explicit `D1_RANGE_UNCERTAIN_REGIME` rejects surfaced: `212`
- sell trades: `11 -> 3`
- net profit: `-338.91 -> -216.67`
- profit factor: `0.007357 -> 0.011461`
- max drawdown: `10.75% -> 7.13%`
- The uncertain sell-side leak is now closed.
- Remaining sell losses are only the older `2026-02-06` `Exhausted`-phase path:
- `D1_RANGE + Choppy_Wait + ASIA + PREMIUM`
- `TES 71.35 .. 73.57`
- `3` trades, all stop-loss
- The dominant remaining loss concentration has shifted back to the non-uncertain buy path:
- `2026-02-09`
- `9` buy trades
- `-136.66` net
- The next safe slice should inspect why the surviving `BUY + D1_RANGE + Choppy_Wait + Weakening + ASIA + DISCOUNT` path on `2026-02-09` still re-arms into repeated stop-losses even after the uncertain branch is gone.

## Latest Beyond-Zone Contract Finding
- `TASK-0204` tightened the same explicit `D1_RANGE` path again, but only for entries whose effective market price had already crossed the active setup zone in trade direction.
- The gate now surfaces that narrower contract failure explicitly as:
- `D1_RANGE_ENTRY_BEYOND_ZONE`
- Targeted validation passed:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- `6 passed`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- Fresh isolated month rerun:
- `backtest/output/task0204_prewar_1m_20260322_070803`
- Real-data impact versus `TASK-0203`:
- trades: `13 -> 10`
- blueprint accepted rows: `44 -> 29`
- buy trades: `10 -> 7`
- sell trades: `3 -> 3`
- explicit `D1_RANGE_ENTRY_BEYOND_ZONE` rejects surfaced: `15`
- net profit: `-216.67 -> -186.44`
- max drawdown: `7.13% -> 5.70%`
- profit factor worsened slightly: `0.011461 -> 0.009839`
- win rate slipped: `23.08% -> 20.00%`
- Focused `2026-02-09` buy-day audit now proves the targeted leak is closed:
- accepted buy rows: `30 -> 20`
- executed buy trades: `9 -> 6`
- executed rows already beyond zone in trade direction: `5 -> 0`
- surviving executed buys are all still `BEFORE_ZONE`
- `TP1` hits remain `0 / 6`
- This means the overshot-zone market-entry leak is no longer the active blocker.
- The remaining blocker is narrower and more semantic:
- the surviving `BUY + D1_RANGE + Choppy_Wait + Weakening + ASIA + DISCOUNT` path is still being scheduled before zone interaction, not after it
- The next safe slice should inspect whether the surviving before-zone branch needs:
- an explicit zone-touch / reclaim condition
- or a tighter readiness contract before a market-style schedule is allowed

## Latest Before-Zone Contract Finding
- `TASK-0205` tightened the same explicit `D1_RANGE` path one step further by classifying the emitted entry relative to the active Avandra zone as `BEFORE_ZONE`, `IN_ZONE`, or `BEYOND_ZONE`.
- The gate now rejects the remaining premature market-style branch explicitly as:
- `D1_RANGE_ENTRY_BEFORE_ZONE`
- Targeted validation passed:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- `7 passed`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- Fresh isolated month rerun:
- `backtest/output/task0205_prewar_1m_20260322_080603`
- Real-data impact versus `TASK-0204`:
- trades: `10 -> 2`
- blueprint accepted rows: `29 -> 2`
- buy trades: `7 -> 1`
- sell trades: `3 -> 1`
- explicit `D1_RANGE_ENTRY_BEFORE_ZONE` rejects surfaced: `27`
- net profit: `-186.44 -> -30.53`
- max drawdown: `5.70% -> 0.99%`
- profit factor degraded to `0.0` because no winners remain in the month
- Direct `blueprint_candle_audit.csv` validation on `2026-02-09` confirms the targeted buy branch is fully closed:
- accepted rows on the day: `0`
- accepted buy rows: `0`
- before-zone rejects on the day: `20`
- This means the explicit `D1_RANGE` before-zone leak is no longer the active blocker.
- The remaining surviving buy trade is on `2026-02-12`, but it is not from the explicit bypass:
- `ITEE entry_ready = true`
- `ITEE entry_reason = D1_RANGE_H4_H1_BEARISH`
- Avandra status `CONDITIONAL`
- The next safe slice should stay under `TASK-0165` and inspect that non-explicit entry-ready branch, especially why it can still schedule a before-zone buy while the explicit bypass is now hard-blocked.

## Latest Entry-Ready Probe Contract Finding
- `TASK-0206` closed that remaining `entry_ready` leak without touching unrelated entry-ready branches.
- `core/strategy_blueprint/runtime_bridge.py` now treats `D1_RANGE_H4_H1_*` rows as a separate probe family after `EXECUTE_READY` and rejects market-style entries that are still outside the active Avandra zone:
- `D1_RANGE_PROBE_ENTRY_BEFORE_ZONE`
- `D1_RANGE_PROBE_ENTRY_BEYOND_ZONE`
- Targeted validation passed:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- `10 passed`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- Fresh isolated month rerun:
- `backtest/output/task0206_prewar_1m_20260322_090458`
- Real-data impact versus `TASK-0205`:
- trades: `2 -> 1`
- blueprint accepted rows: `2 -> 1`
- buy trades: `1 -> 0`
- sell trades: `1 -> 1`
- net profit: `-30.53 -> -14.81`
- max drawdown: `0.99% -> 0.53%`
- new reject surfaced exactly once:
- `D1_RANGE_PROBE_ENTRY_BEFORE_ZONE = 1`
- Direct candle-audit validation on `2026-02-12 02:00..04:00 UTC` now shows:
- `2026-02-12T03:15:00+00:00`
- before: `SIGNAL_ACCEPTED`
- after: `D1_RANGE_PROBE_ENTRY_BEFORE_ZONE`
- This means the surviving buy-side leak is now closed too.
- The remaining open blocker has narrowed again:
- the month now contains only one trade, the older explicit sell on `2026-02-06T07:45:00+00:00`
- `ITEE entry_ready = false`
- `ITEE entry_reason = D1_RANGE`
- side `SELL`
- The next safe slice should inspect whether that exhausted explicit sell path should remain executable, especially its `TES` band, zone position, and follow-through quality.

## Latest Exhausted-Path Contract Finding
- `TASK-0207` hardened the remaining explicit `D1_RANGE` path only after it has already reached:
- `EXECUTE_READY`
- Avandra `SET-READY`
- H4 zone alignment
- inside-zone entry geometry
- In that narrow state, an explicit non-entry-ready `D1_RANGE` row now rejects if ITEE phase is `Exhausted`:
- `D1_RANGE_EXHAUSTED_PHASE`
- Targeted validation passed:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range"`
- `11 passed`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- Fresh isolated month rerun:
- `backtest/output/task0207_prewar_1m_20260322_101252`
- Real-data impact versus `TASK-0206`:
- trades: `1 -> 0`
- blueprint accepted rows: `1 -> 0`
- net profit: `-14.81 -> 0.0`
- max drawdown: `0.53% -> 0.0%`
- exact new reject count:
- `D1_RANGE_EXHAUSTED_PHASE = 1`
- Direct candle-audit validation now shows the last surviving explicit sell on `2026-02-06T07:45:00+00:00` moved from:
- `SIGNAL_ACCEPTED`
- to `D1_RANGE_EXHAUSTED_PHASE`
- This means the audited month no longer contains any executed `D1_RANGE` path.
- The open blocker has shifted again:
- semantic leak cleanup is no longer the problem
- the calibrated month now lacks a defensible executable path entirely
- The next safe slice should inspect the highest-quality non-exhausted and non-`D1_RANGE` candidates that still die upstream, so the next recovery step adds a valid path instead of reopening an invalid exhausted branch.

## Latest Non-D1-Range Candidate Finding
- `TASK-0208` added a reusable read-only audit tool:
- `tools/blocked_candidate_audit.py`
- Fresh report on the isolated zero-trade month:
- `backtest/output/task0207_prewar_1m_20260322_101252/blocked_candidate_audit.md`
- The report filters to:
- rejected rows only
- final state `EXECUTE_READY`
- Avandra status `SET-READY` or `CONDITIONAL`
- excludes every `D1_RANGE*` lineage
- excludes every `Exhausted` ITEE path
- Result on `TASK-0207`:
- candidate rows `14`
- candidate families `3`
- The strongest remaining non-`D1_RANGE*` family is now explicit:
- `WAIT_H4_RANGE + SET-READY + SELL`
- `5` rows
- window `2026-01-21 08:30 UTC -> 2026-01-22 15:45 UTC`
- ITEE signature `UP/RANGE/RANGE`, phase `Weakening`, combined bias `Conflict`
- Avandra signature `SELL + SET-READY + flags OK + score 69`
- finite RR rows `3 / 5`, all `3` positive, median RR `1.063`
- The weaker competitor is:
- `WAIT_H1_BULLISH_FLIP + CONDITIONAL + BUY`
- `8` rows
- still carries `MTF_CONFLICT_H4_BEARISH_H1_BULLISH`
- median RR `-0.383`
- only `1 / 3` finite RR rows is positive
- This means the next safe slice is no longer ambiguous:
- do not revisit any `D1_RANGE*` family
- do not prioritize the `WAIT_H1_BULLISH_FLIP` branch
- inspect whether `WAIT_H4_RANGE + SET-READY + SELL` deserves a narrow explicit contract, or whether it is still semantically invalid on `D1=UP / H4=RANGE / H1=RANGE` days despite Avandra readiness
- The best next step is a focused real-data audit of those five `WAIT_H4_RANGE` rows:
- exact zone position
- next-bar execution geometry under `signal_bar_close`
- and first-touch outcome quality before any runtime change

## Latest WAIT_H4_RANGE Geometry Finding
- `TASK-0209` added a second read-only audit tool:
- `tools/wait_h4_range_candidate_audit.py`
- Fresh report on the isolated zero-trade month:
- `backtest/output/task0207_prewar_1m_20260322_101252/wait_h4_range_candidate_audit.md`
- The previously top-ranked `WAIT_H4_RANGE + SET-READY + SELL` family is not one uniform executable path.
- It splits into two real-data clusters:
- `2026-01-21 ASIA`
- `2026-01-22 NY`
- `2026-01-21 ASIA` cluster:
- `3` rows
- all `3` rows sit `BEFORE_ZONE` by only `0.039 .. 0.082`
- all `3` keep finite positive signal-bar-close RR (`0.756 .. 1.252`)
- first execution-entry touch arrives together at `2026-01-21T09:15:00+00:00`
- all `3` rows classify cleanly as `TP1_BEFORE_SL`
- `0` `Ghost` coherence failures
- `2026-01-22 NY` cluster:
- `2` rows
- both rows sit much farther `BEFORE_ZONE` by `0.197 .. 0.227`
- signal-bar-close RR is invalid on both rows because the close is already beyond the proposed stop
- both rows carry `Ghost` coherence failure
- first execution-entry touch arrives late at `2026-01-22T17:00:00+00:00`
- both rows classify as `ENTRY_TOUCH_BAR_SL_OVERLAP`
- This narrows the recovery question again:
- do not treat the full `WAIT_H4_RANGE + SET-READY + SELL` family as one reopenable contract
- the only defensible evidence currently belongs to the smaller `2026-01-21 ASIA` subset
- the next safe slice should inspect whether that clean `ASIA` subset can be isolated by an explicit semantic condition, instead of reopening the unsafe `NY` subset with `Ghost` coherence failure and invalid market-style geometry

## Latest WAIT_H4_RANGE Signal-Bar-Close Finding
- `TASK-0210` extended the same audit so it now reconstructs the actual active-runtime entry semantic as well:
- immediate `signal_bar_close` market entry
- Fresh regenerated report on:
- `backtest/output/task0207_prewar_1m_20260322_101252/wait_h4_range_candidate_audit.md`
- The clean-vs-unsafe split survives under the active entry contract too:
- `2026-01-21 ASIA` cluster:
- `3 / 3` rows remain `TP1_BEFORE_SL` under immediate `signal_bar_close` market entry
- still `0 / 3` `Ghost` coherence failures
- still only small before-zone gap `0.039 .. 0.082`
- `2026-01-22 NY` cluster:
- `2 / 2` rows are already `INVALID_SIGNAL_CLOSE_GEOMETRY` under immediate `signal_bar_close` entry
- still `2 / 2` `Ghost` coherence failures
- still larger before-zone gap `0.197 .. 0.227`
- This means the `ASIA` subset is not only defensible under later zone-touch reconstruction.
- It is also compatible with the current runtime entry semantic, while the `NY` subset remains structurally invalid before any reopening.
- The next safe slice is now narrower and implementation-ready:
- evaluate a minimal explicit `WAIT_H4_RANGE` contract that admits only the clean `ASIA` subset
- validate it with targeted runtime-bridge tests first, then with a short real-data rerun on the isolated month

## Latest WAIT_H4_RANGE ASIA Contract Finding
- `TASK-0211` added a narrow explicit `WAIT_H4_RANGE` contract in `core/strategy_blueprint/runtime_bridge.py`.
- The contract only admits rows where:
- non-entry-ready `ITEE` reason is `WAIT_H4_RANGE`
- `D1` is directional while `H4` and `H1` stay `RANGE`
- setup has already reached `EXECUTE_READY`
- `Avandra` is `SET-READY` with `flags_reason = OK`
- H4 zone matches side
- `killzone = ASIA`
- Ghost coherence has not failed
- New explicit reject reasons now surface for the unsafe branch:
- `WAIT_H4_RANGE_NON_ASIA_KILLZONE`
- `WAIT_H4_RANGE_GHOST_COHERENCE_FAILED`
- Targeted validation passed:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "wait_h4_range" -q`
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py -k "d1_range or wait_h4_range" -q`
- `python -m py_compile core/strategy_blueprint/runtime_bridge.py tests/test_strategy_blueprint_runtime_bridge.py`
- Fresh isolated month rerun:
- `backtest/output/task0211_prewar_1m_20260322_140939`
- Real-data impact versus `TASK-0207`:
- trades: `0 -> 1`
- net profit: `0.0 -> 37.133795961942035`
- accepted `WAIT_H4_RANGE` rows: `0 -> 3`
- all `3` accepted rows belong to `2026-01-21 ASIA`
- accepted non-`ASIA` `WAIT_H4_RANGE` rows remain `0`
- the previously unsafe near-execution `NY` subset is still not reopened:
- `WAIT_H4_RANGE_GHOST_COHERENCE_FAILED = 2`
- the `ASIA` trio still collapses to one executed trade because downstream dedup blocks the other `2`
- the single executed trade exits at `take_profit`
- This means the isolated month is no longer semantically dead.
- A valid non-`D1_RANGE` recovery path now exists, but it is still intentionally narrow and data-light.
- The next safe slice should inspect whether the `ASIA` trio is being deduped exactly as intended, or whether the reopened path needs broader out-of-sample confirmation before any further expansion.

## Latest WAIT_H4_RANGE ASIA Dedup Finding
- `TASK-0212` confirmed the `2026-01-21 ASIA` trio is collapsing exactly through the intended explicit dedup contract.
- Focused report:
- `backtest/output/task0211_prewar_1m_20260322_140939/blueprint_rearm_wait_h4_range_asia.md`
- In the focused window `2026-01-21T08:30:00+00:00 .. 2026-01-21T09:00:00+00:00`:
- accepted rows: `3`
- executed trades: `1`
- accepted-but-unexecuted rows: `2`
- unique effective dedup keys: `1 / 3`
- unique setup-family keys: `1 / 3`
- All three accepted rows carry the same explicit `rearm_key` and `setup_family_key`:
- `USDJPY|SELL|BLUEPRINT|M15|OB_FVG|158.039000|158.057000|PREMIUM|ASIA|WAIT_H4_RANGE|CONFLICT`
- The two unexecuted rows are directly linked to `management_events.csv` dedup events, not inferred indirectly:
- `2026-01-21T08:45:00+00:00` -> `SIGNAL_DEDUP_BLOCK / COOLDOWN_ACTIVE / cooldown=11`
- `2026-01-21T09:00:00+00:00` -> `SIGNAL_DEDUP_BLOCK / COOLDOWN_ACTIVE / cooldown=10`
- `backtest_report.json` also records `duplicate_signal_blocks_dedup = 2` and `duplicate_signal_blocks = 0` on this rerun.
- No global max-open cap, same-family-open cap, or hidden post-acceptance blocker was needed to explain the missing two trades.
- The single surviving trade stayed clean and profitable:
- entry `2026-01-21T08:45:00+00:00`
- exit `take_profit` at `2026-01-21T09:45:00+00:00`
- realized RR `1.107`
- This means the reopened `WAIT_H4_RANGE` `ASIA` path is not leaking duplicate executions.
- The next safe slice should move from dedup diagnosis to broader evidence:
- either a narrow out-of-sample confirmation for the same contract
- or the next symbol in the priority list under the same isolated validation discipline

## Latest Shock-Window OOS Finding
- `TASK-0213` ran the same isolated USDJPY calibration profile on the fixed real-data `SHOCK_16D` window:
- `2026-02-28` to `2026-03-15`
- run directory:
- `backtest/output/task0213_shock_16d_20260322_160301`
- Real-data impact versus the `TASK-0211` pre-war month:
- accepted `WAIT_H4_RANGE` rows: `3 -> 0`
- executed `WAIT_H4_RANGE` trades: `1 -> 0`
- explicit `WAIT_H4_RANGE_NON_ASIA_KILLZONE` rejects: `0 -> 12`
- total trades in the window: `1`
- net profit: `-8.262594806374883`
- max drawdown: `0.24635781646367189%`
- The only accepted trade in the shock run is unrelated to the reopened contract:
- `2026-03-10T10:00:00+00:00`
- `TREND_ALIGNED`
- `Bullish_Trend`
- `LONDON`
- `CONDITIONAL`
- It stopped out on the same bar after entry.
- The reusable candidate audit on the shock run found:
- `Candidate rows found: 0`
- This means the explicit `ASIA`-only `WAIT_H4_RANGE` contract remains clean out of sample:
- it did not leak into the shock-window `LONDON` cluster
- but it also remains too sparse to claim robustness
- The next safe slice should stay on USDJPY and search a broader real-data window for additional `WAIT_H4_RANGE + ASIA` occurrences before moving to the next symbol.

## Latest Broader WAIT_H4_RANGE History Finding
- `TASK-0214` widened the USDJPY scan to the full currently available real-data range:
- `2025-11-17` to `2026-03-12`
- run directory:
- `backtest/output/task0214_full_history_20260322_170300`
- Full-window result:
- total trades `12`
- net profit `-63.11902966315979`
- profit factor `0.5258586097013428`
- The reopened `WAIT_H4_RANGE` path is now proven recurrent, but still highly concentrated:
- total `WAIT_H4_RANGE` rows: `1404`
- accepted rows: `38`
- accepted killzone: `ASIA` only
- accepted rows collapse into only `5` unique rearm keys and `5` executed trades
- executed trade outcomes:
- `2025-11-27 16:00` sell -> `EDGE_INVALID_AFTER_TIME`, `+6.378834`
- `2025-11-27 16:30` sell -> `EDGE_INVALID_AFTER_TIME`, `+7.566616`
- `2025-11-28 02:00` sell -> `stop_loss`, `-33.559578`
- `2025-11-28 15:00` buy -> `stop_loss`, `-32.918552`
- `2026-01-21 08:30` sell -> `take_profit`, `+35.784314`
- net PnL across all executed `WAIT_H4_RANGE` keys: `-16.748366`
- Explicit non-ASIA and ghost blocks stayed active on the broader history:
- `WAIT_H4_RANGE_GHOST_COHERENCE_FAILED = 32`
- `WAIT_H4_RANGE_NON_ASIA_KILLZONE = 18`
- The existing candidate-geometry audit on surviving `SET-READY SELL` rows found a new internal split inside `ASIA`:
- `2025-11-26 ASIA`: `5` rows, all clean `TP1_BEFORE_SL` after delayed entry touch, but none clean under immediate `signal_bar_close` market-style evaluation
- `2025-11-27 ASIA`: `8` rows, mostly market-valid RR yet all resolve `SL_BEFORE_TP1` after the first execution touch, with one row already invalid at signal close
- This moves the open blocker again:
- the explicit gate is no longer too sparse to study
- but the reopened family is still semantically mixed and not robust enough to expand
- The next safe slice should stay read-only and explain the `2025-11-27` and `2025-11-28` ASIA clusters more deeply:
- why two sell keys only exit via time-management with small gains
- why one sell key and one buy key still go straight to full stop-loss
- and whether the deciding factor is entry semantic quality, or downstream management behavior for this family

## Latest WAIT_H4_RANGE Outcome Finding
- `TASK-0215` added a reusable read-only audit tool:
- `tools/wait_h4_range_outcome_audit.py`
- Focused tool coverage was added at:
- `tests/test_wait_h4_range_outcome_audit_tool.py`
- Fresh report on the broader-history run:
- `backtest/output/task0214_full_history_20260322_170300/wait_h4_range_outcome_audit.md`
- Accepted-window scope:
- `2025-11-27T00:00:00+00:00 .. 2025-11-28T23:59:59+00:00`
- Accepted rows `35`
- distinct rearm clusters `4`
- executed trades `4`
- Post-acceptance collapse is now explicit per cluster:
- `2025-11-28 BUY` cluster `156.330000..156.368000`: accepted `16`, dedup `14`, same-bar `RR_QUALITY_BLOCK = 1`, executed `1`, exit `stop_loss`
- `2025-11-27 SELL` cluster `156.161000..156.207000`: accepted `14`, dedup `12`, same-bar `SIGNAL_BLOCK = 1`, executed `1`, exit `EDGE_INVALID_AFTER_TIME`
- `2025-11-28 SELL` cluster `156.279000..156.292000`: accepted `3`, dedup `2`, executed `1`, exit `stop_loss`
- `2025-11-27 SELL` cluster `156.315000..156.324000`: accepted `2`, dedup `1`, executed `1`, exit `EDGE_INVALID_AFTER_TIME`
- The executed-outcome diagnosis is now decisive:
- all `4` executed trades resolve `SL_BEFORE_TP` on the raw `M15` path when replayed with their actual recorded fill, stop, and target levels
- the two profitable sells were not intrinsically strong winners:
- target RR `1.310` and `2.484`
- realized RR only `0.190` and `0.226`
- each needed exactly one `TIME_MGMT_PROTECT_UPDATE`
- both were later closed by `EDGE_INVALID_AFTER_TIME`
- the two stop-loss trades never gave management a contractual chance to help:
- durations only `3` and `2` bars
- both died before leaving the `12`-bar grace window
- This isolates the dominant issue away from downstream management:
- time management is salvaging a subset of weak entries
- the main weakness is entry semantic quality of the accepted `WAIT_H4_RANGE + ASIA` family
- The next safe slice should stay read-only and compare the lone clean `2026-01-21` take-profit cluster against these four `SL_BEFORE_TP` clusters to find the smallest upstream semantic discriminator before widening the contract again.


## Closure (2026-06-03)
- Status changed to **done** during TASK-0277 housekeeping on branch cursor.
- Reason: work superseded or already delivered in later tasks; kept for project history only.
- Do not reopen unless new evidence contradicts the successor tasks listed below.
- Successors: Successor chain: TASK-0166 through TASK-0215, TASK-0256 through TASK-0265.
