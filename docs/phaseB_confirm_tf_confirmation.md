# Phase B - confirm_tf Trend Gating (Confirmation)

## Scope
- `confirm_tf` is now used in MTF decision-making via causal state alignment.
- No execution, risk sizing, or order placement logic was modified.

## What Changed
1. `core/mtf_utils.py`
- Added `compute_confirm_state_df(...)` using the same causal structural engine used by `compute_trend_state_df(...)`.
  - Reference: `core/mtf_utils.py:242`
- Added conservative combiner `_combine_trend_confirm_states(...)`:
  - keep `BULLISH/BEARISH` only when confirm matches trend
  - otherwise downgrade to `NEUTRAL`
  - Reference: `core/mtf_utils.py:315`
- Extended `attach_trend_state(...)` to accept confirm frame:
  - `attach_trend_state(df_entry, df_trend, df_confirm=None, confirm_tf_enabled=False)`
  - backward `merge_asof` for trend and confirm (`<= entry time`, no lookahead)
  - writes final combined state into `df_entry["trend_state"]`
  - includes aligned `confirm_time` / `confirm_state` columns for auditability
  - References: `core/mtf_utils.py:325`, `core/mtf_utils.py:371`, `core/mtf_utils.py:410`
- Updated MTF loader wiring to pass confirm frame into trend attachment:
  - Reference: `core/mtf_utils.py:842`

2. `backtest/run_backtest.py`
- Updated MTF symbol frame construction to pass `df_confirm` and `confirm_tf_enabled` into `attach_trend_state(...)`.
  - References: `backtest/run_backtest.py:641`, `backtest/run_backtest.py:645`

3. Tests
- Added `tests/test_confirm_tf_gating.py`:
  - mismatch case: trend bullish + confirm bearish => final `NEUTRAL`
    - `tests/test_confirm_tf_gating.py:31`
  - match case: trend bearish + confirm bearish => final `BEARISH`
    - `tests/test_confirm_tf_gating.py:56`
  - incremental stability on overlapping timestamps
    - `tests/test_confirm_tf_gating.py:73`

## Validation Results
- Unit tests:
  - Command: `PYTHONPATH=. pytest -q`
  - Result: `53 passed`

- MTF smoke comparison (same period/symbols, only `confirm_tf_enabled` toggled):
  - Symbols: `EURUSD, GBPUSD, XAUUSD`
  - Period: `1 month`
  - Shared settings: `mtf_enabled=true`, `sell_signals_enabled=true`

1. `confirm_tf_enabled=false`
- Run: `backtest/output/20260215_043629`
- Total trades: `33`
- Side counts: `BUY=15`, `SELL=18`
- Net profit: `-3.6378571428395787`

2. `confirm_tf_enabled=true`
- Run: `backtest/output/20260215_044313`
- Total trades: `19`
- Side counts: `BUY=6`, `SELL=13`
- Net profit: `105.41811428572228`

Outcome: enabling confirm TF **did not increase** trade count (`19 <= 33`), satisfying Phase B acceptance.

## Compatibility / Safety
- `mtf_enabled=false` path remains unchanged in behavior.
- Alignment is strictly backward-asof (`trend_time <= entry_time`, `confirm_time <= entry_time`).
- Structural states remain causal and incremental-safe.
