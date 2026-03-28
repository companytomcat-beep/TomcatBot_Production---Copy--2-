# Task Record

- ID: TASK-0230
- Title: Continue v2 gap reduction and assess edge state
- Status: done
- Priority: critical
- Dependencies: [TASK-0226, TASK-0228]
- Created At: 2026-03-27 14:15:00
- Updated At: 2026-03-27 14:44:28

## Summary
- Continue reducing the remaining `v1` versus `v2` real-data gap, measure reasonable trade count for the one-month `USDJPY` window, and assess current `profit factor` and edge state.

## Context
- After TASK-0226, the remaining one-month shadow gap is still dominated by `D1_RANGE`-family rows.
- After TASK-0228, fast `v2_active` iteration became cheap enough to resume logic debugging.
- The user explicitly asked to continue that gap work and also to quantify trade count realism and current edge quality.

## Scope
- In scope:
- Re-read the remaining shadow-gap cluster and isolate the dominant signature.
- Quantify a reasonable executed-trade band on the one-month `USDJPY` window.
- Assess current `v2_active_fast` trade count, `profit factor`, and edge quality.
- Apply one more narrow fix only if the next signature is clear.
- Out of scope:
- Broad redesign of multiple gates at once.
- Multi-symbol calibration.

## Constraints
- No blind softening of filters.
- Keep fixes narrow and tied to the observed real-data signature.
- Preserve the fast-iteration profile from TASK-0228.

## Assumptions
- The remaining gap is now small enough to work cluster by cluster.
- Current edge assessment should use the latest one-month fixed window for `USDJPY`.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Read latest one-month shadow-gap audit and latest fast active run.
- If a code fix is applied, rerun targeted tests and the one-month fast/shadow window as needed.
- Before/after comparison required: yes
- If yes, compare:
- Remaining gap count
- Trade count
- Net profit and `profit factor`
 - Executed:
 - `python -m pytest tests\test_strategy_blueprint_v2_fusion.py tests\test_strategy_blueprint_v2_runtime_shadow.py`
 - `py_compile` for `core/strategy_blueprint_v2/fusion.py`, `core/strategy_blueprint_v2/runtime.py`, `tests/test_strategy_blueprint_v2_fusion.py`, `tests/test_strategy_blueprint_v2_runtime_shadow.py`
 - One-month fast active rerun: `task0230_v2_active_fast_prewar_1m_stopfix`
 - One-month shadow rerun: `task0230_v2_shadow_prewar_1m_stopfix`
 - Shadow gap audit rerun: `task0230_v2_shadow_gap_audit_stopfix`

## Outcome
- Narrow fix applied:
- `v2` now rejects `Ghost` stop candidates that are invalid for the trade side and only falls back to `Avandra` if that fallback stop is itself side-valid.
- Main effect on active `v2` one-month `USDJPY` window:
- Trades: `1 -> 11`
- Net profit: `-1.4471 -> -66.9356`
- Profit factor: `0.0 -> 0.0`
- Expectancy per trade: `-1.4471 -> -6.0851`
- Max drawdown: `0.04% -> 2.72%`
- Main effect on one-month real shadow gap:
- Changed rows: `39 -> 39`
- Gap composition changed from mostly `v1 trade / v2 block` to:
- `28` rows `v1_trade_v2_block`
- `10` rows `trade_geometry_changed`
- `1` row `same_trade`
- Dominant remaining reasons in `v2`:
- `GHOST_SL_INVALID_FOR_SIDE = 35`
- `SL_FALLBACK_TO_AVANDRA = 31`
- `RR_BELOW_FLOOR = 20`
- `TP_FALLBACK_TO_AVANDRA = 7`
- Trade-count realism on this cleaned one-month window:
- `39` accepted `v1` rows collapse into only `6` independent opportunity clusters.
- Current `v2_active_fast` executes `11` trades across `4` trade clusters.
- Reasonable executed-trade band for this window is still estimated as roughly `6` to `12`; current `11` is no longer under-trading.
- Edge state:
- Current `v2_active_fast` edge is still negative and not defensible:
- `11` trades, `0` wins, `1` breakeven, `10` losses
- `profit_factor = 0.0`
- `avg_rr_realized = -0.4859`
- all exits are `stop_loss`
- buy side remains the main loss source: `10` buy trades, `net = -65.49`
- Remaining dominant technical gap:
- `D1_RANGE -> Choppy_Wait -> Avandra SET-READY BUY -> Ghost invalid for side -> Avandra fallback -> weak/late TP geometry`

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- Possible code files only if a narrow fix is justified by the observed signature.
- Files expected to be created:
- Optional new backtest output folder(s) if reruns are needed.
- Files that must remain unchanged:
- Unrelated module engines and configs.

## Risks / Regression Watch
- Possible failure modes:
- Misreading a trade-count expectation from old polluted runs.
- Overfitting the next remaining gap cluster.
- Sensitive logic that needs extra review:
- Remaining `D1_RANGE` / `Weakening` / `Choppy_Wait` cluster.

## Output / Changed Files
- `core/strategy_blueprint_v2/fusion.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- `backtest/output/task0230_v2_active_fast_prewar_1m_stopfix/backtest_report.json`
- `backtest/output/task0230_v2_active_fast_prewar_1m_stopfix/backtest_trades.csv`
- `backtest/output/task0230_v2_shadow_prewar_1m_stopfix/backtest_report.json`
- `backtest/output/task0230_v2_shadow_prewar_1m_stopfix/blueprint_candle_audit.csv`
- `backtest/output/task0230_v2_shadow_gap_audit_stopfix/blueprint_v2_shadow_gap_audit.json`
- `backtest/output/task0230_v2_shadow_gap_audit_stopfix/blueprint_v2_shadow_gap_audit.md`
- `task_manager/in_progress/TASK-0230-continue-v2-gap-reduction-and-assess-edge-state-2026-03-27_14-15-00.md`

## Handoff Notes
- This task is registered for direct execution in the current chat.
