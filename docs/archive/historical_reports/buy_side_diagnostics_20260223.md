# BUY-side Diagnostics (2026-02-23)

## Scope
Diagnostic comparison between two-sided and SELL-only profiles to isolate BUY-side contribution.

## Compared runs
- Two-sided tuned profile: `backtest/output/AB_P7_time_mgmt_q70_20260223_084008`
- SELL-only tuned profile (14d): `backtest/output/AB_P9_sellonly_q70_tm_20260223_084851`
- SELL-only tuned profile (28d): `backtest/output/AB_P9_sellonly_q70_tm_28d_20260223_085359`

## Observations
1. Two-sided profile (`AB_P7_time_mgmt_q70_20260223_084008`)
- Profit factor: `0.779`
- Net: `-6.695`
- Side breakdown:
  - `SELL`: positive aggregate pnl
  - `BUY`: negative aggregate pnl

2. SELL-only profile (`AB_P9_sellonly_q70_tm_20260223_084851`)
- Profit factor: `1.023`
- Net: `+0.29`

3. SELL-only profile (`AB_P9_sellonly_q70_tm_28d_20260223_085359`)
- Profit factor: `3.108`
- Net: `+23.325`
- Win rate: `78.79%`

## Interim conclusion
On tested windows, BUY-side entries are the dominant drag on performance.

## Operational decision applied
Current config is shifted to SELL-only regime map while BUY-side is under rehabilitation:
- `strategy.regime_allowed_directions` set to `SELL_ONLY` for QUIET/NORMAL/VOLATILE.
- `strategy.direction_mode` set to `SELL_ONLY` (global override)

## New observability added
Backtest report now includes side-level flow/performance:
- `signals_generated_by_side`
- `signals_scheduled_by_side`
- `orders_executed_by_side`
- `side_performance`

## Next corrective work
1. BUY entry quality review (structure + sweep + context mismatch cases).
2. BUY-specific gating parity checks versus SELL path.
3. Re-enable balanced two-sided mode only after rolling-window PF improvement.
