# Profit Profile Update (2026-02-23)

## What was tested
Fast A/B profile runs on `EURUSD, GBPUSD, XAUUSD` with multi-timeframe active.

Key runs:
- Baseline-like (14d): `backtest/output/D401_forward_proxy_14d`
- Time-management ON (14d): `backtest/output/AB_P5_time_mgmt_no_loss_exit_20260223_082937`
- SELL-only + time-management (14d): `backtest/output/AB_P9_sellonly_q70_tm_20260223_084851`
- SELL-only + time-management (28d): `backtest/output/AB_P9_sellonly_q70_tm_28d_20260223_085359`

## Critical finding
On tested windows, BUY side degraded performance materially.
SELL-only profile improved outcomes significantly.

## Best observed profile (current)
- `strategy.direction_mode: SELL_ONLY`
- `strategy.regime_allowed_directions`:
  - `QUIET: SELL_ONLY`
  - `NORMAL: SELL_ONLY`
  - `VOLATILE: SELL_ONLY`
  - `EXTREME: NONE`
- `strategy.scoring_v2_min_quality: 70`
- `strategy.scoring_v2_min_confidence: 0.6`
- `execution.time_mgmt_enabled: true`
- `execution.time_mgmt_allow_loss_exit: false`
- `execution.be_trigger_rr: 1.0`
- `execution.trailing_start_rr: 1.6`
- `execution.trailing_step_rr: 0.5`

## 28-day result snapshot (SELL-only profile)
- Trades: `33`
- Profit factor: `3.108`
- Win rate: `78.79%`
- Net profit: `+23.325`
- Runtime notes:
  - `time_mgmt_close_count=26`
  - `regime_gate_blocks=31`

## Latest smoke check after integration changes
- Run: `backtest/output/CURRENT_PROFILE_SMOKE_7d_v2`
- Trades: `9`
- Profit factor: `6.151`
- Net: `+19.755`
- Executed side split: `SELL=9`, `BUY=0`

## Caveat
This profile is trend-direction sensitive and may underperform when market regime flips.
Treat as an operational profile for current conditions, not a universal final model.
