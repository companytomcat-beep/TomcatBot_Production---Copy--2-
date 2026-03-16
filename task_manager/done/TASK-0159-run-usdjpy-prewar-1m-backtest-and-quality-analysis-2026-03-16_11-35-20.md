# TASK-0159

- ID: TASK-0159
- Title: Run USDJPY pre-war one-month backtest and quality analysis
- Status: done
- Priority: critical
- Dependencies: [TASK-0134, TASK-0140, TASK-0146, TASK-0158]
- Created At: 2026-03-16 11:35:20
- Updated At: 2026-03-16 11:48:42

## Summary
- Run a one-month pre-war USDJPY backtest, measure runtime, inspect raw opportunity flow, and deliver a quality analysis of trade count, profit factor, and symbol behavior.

## Context
- The user changed the project strategy and believes the system has become overly complex.
- They want a fresh one-month pre-war benchmark on USDJPY with direct analysis of runtime, opportunity count, likely trade throughput, and the strategy's quality on this symbol.

## Scope
- In scope:
- Run the exact one-month pre-war backtest for USDJPY.
- Measure wall-clock runtime.
- Read report, trade log, management events, and raw data to estimate raw opportunities and plausible executed trades.
- Summarize strategy quality and PnL behavior for this symbol on this window.
- Out of scope:
- Strategy changes or tuning.

## Done Criteria
- [x] One-month USDJPY pre-war backtest is completed.
- [x] Runtime and output paths are recorded.
- [x] Opportunity count and likely trade count are analyzed from data and logs.
- [x] Strategy quality analysis is documented.

## Results
- Exact window used: `2026-01-28` to `2026-02-27` UTC, covering the full day on `2026-02-27`.
- Backtest wall-clock runtime: `170.46s`.
- Runtime profile: `2208` processed bars, `109` generated signals, `20` executed trades.
- Main quality metrics: `profit_factor=0.6124`, `net_profit=-106.13`, `win_rate=40%`, `max_drawdown_pct=5.99%`.

## Opportunity Analysis
- Raw candidate flow from executed trades + RR blocks + same-side blocks totals `109` candidate signals.
- These candidates collapse into about `12` to `17` likely independent opportunity waves depending on clustering threshold.
- Candidate flow is concentrated on only `11` dates out of `23` active trading days.
- Executed trades occur on only `9` dates.
- The current `20` executed trades are not abnormally low relative to the likely independent waves on this window.
- A realistic executed-trade band for this strategy/window is about `15` to `25`, not dozens more.

## Strategy Quality Findings
- `73` raw candidates were blocked by `OPEN_POSITION_SAME_SIDE_LIMIT`; this is mostly duplicate same-wave emission, not necessarily lost independent setups.
- `16` raw candidates were rejected by `SCHEDULE_RR_BELOW_MIN_FLOOR` even after the RR floor was already lowered to `1.0`.
- Exit quality is poor: `16/20` trades end by `stop_loss`, only `1/20` reaches `take_profit`, and `3/20` are time-management invalidation exits.
- Sell side is weak but near break-even: `15` trades, `profit_factor=0.8462`, `net_pnl=-27.06`.
- Buy side is very poor: `5` trades, `profit_factor=0.1922`, `net_pnl=-79.07`.
- The strategy misses some high-range days entirely; for example `2026-02-09`, `2026-02-11`, and `2026-01-30` are high-range days with no candidate signals.

## Validation
- Backtest command:
- `python backtest/run_backtest.py --start 2026-01-28 --end 2026-02-27 --window-id PREWAR_1M --label PREWAR_1M --symbols USDJPY --timeframe M15 --run-id usdjpy_prewar_1m_20260316_1138 --runtime-profile`
- Data sources reviewed:
- `backtest_report.json`
- `backtest_trades.csv`
- `management_events.csv`
- `raw_data/USDJPY_M15.csv`

## Outputs
- Output run directory:
- `backtest/output/usdjpy_prewar_1m_20260316_1138`
- Changed files:
- `task_manager/index.md`
- `task_manager/done/TASK-0159-run-usdjpy-prewar-1m-backtest-and-quality-analysis-2026-03-16_11-35-20.md`
