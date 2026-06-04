# Phase 3 Confirmation (MTF Trend State + Minimal Trend Gate)

Date: 2026-02-14

## Scope Completed

Phase 3 was implemented with strict scope control:

1. Real trend state is computed from `df_trend` (trend timeframe) using a causal EMA baseline.
2. Trend state is attached to `df_entry` with backward time alignment (no lookahead).
3. A minimal trend-bias gate was added after signal generation:
   - `BUY` allowed only in `BULLISH`
   - `SELL` allowed only in `BEARISH`
   - `NEUTRAL` blocks both
4. Backward compatibility is preserved:
   - When `mtf_enabled=false`, behavior stays legacy/single-timeframe and trend filter is pass-through.

## What Changed

- `core/mtf_utils.py`
  - Added `compute_trend_state_df(...)` (EMA20/EMA50 -> `BULLISH`/`BEARISH`/`NEUTRAL`).
  - Replaced placeholder mapper with `attach_trend_state(...)`.
  - Kept compatibility alias `attach_trend_state_placeholder(...)`.
  - Added `filter_signals_by_trend(...)` post-signal gate.
  - Updated `load_symbol_mtf_data(...)` to attach real trend state in MTF mode, and provide `NEUTRAL` default in legacy mode.

- `main.py`
  - Wired `mtf_enabled` from config.
  - Applied `filter_signals_by_trend(...)` immediately after `generate_signals(...)`.

- `main_dry_run_pipeline.py`
  - Wired `mtf_enabled` from config.
  - Applied `filter_signals_by_trend(...)` immediately after `generate_signals(...)`.

- `backtest/run_backtest.py`
  - MTF mode now uses `attach_trend_state(...)` for aligned entry frame.
  - Applied `filter_signals_by_trend(...)` after `generate_signals(...)`.
  - Added timeframe metadata to report `run_metadata`:
    - `mtf_enabled`
    - `trend_tf`
    - `confirm_tf`
    - `confirm_tf_enabled`
    - `entry_tf`

- Tests
  - Updated `tests/test_mtf_data_fetch_smoke.py`
  - Added `tests/test_mtf_trend_state.py`

## What Did NOT Change (By Design)

- No risk sizing changes (`risk_manager` untouched).
- No order placement / execution behavior changes.
- No SL/TP logic or position management refactor.
- No dependency changes.
- No multi-timeframe signal-scoring logic rewrite yet (only minimal trend gate).

## Validation Performed

- Unit tests for MTF config/data/trend alignment and no-lookahead behavior pass.
- Backtest compatibility with `mtf_enabled=false` remains consistent with baseline metrics:
  - 3-month legacy run remained identical (`total_trades=154`, `net_profit=-226.56952679328774`).
- In `mtf_enabled=true`, entry dataframe carries `trend_state` and trend metadata appears in report.
- MTF smoke comparison (same period/symbol basket: `EURUSD,GBPUSD,XAUUSD`, 1 month):
  - without trend gate: `75` trades
  - with trend gate: `71` trades
