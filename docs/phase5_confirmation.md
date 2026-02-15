# Phase 5 Confirmation (Entry-TF Structural Confirmation Layer)

Date: 2026-02-15

## Scope Delivered

Implemented an entry-timeframe structural confirmation layer (BOS/CHOCH) and enforced incremental-safety validation for HTF `trend_state`, without modifying execution/risk/order modules.

## What Changed

- `core/mtf_utils.py`
  - Added causal structural annotation engine:
    - `_compute_structural_annotations(...)`
  - `compute_trend_state_df(...)` now uses structural annotations for `swing_bos`.
  - Added `compute_entry_structure_df(...)`:
    - annotates `df_entry` with:
      - `entry_structure_state`
      - `entry_structure_event_type` (`BOS` / `CHOCH` / `NONE`)
      - `entry_structure_event_direction` (`BULLISH` / `BEARISH` / `NEUTRAL`)
  - Added signal row resolver + entry structure confirmation gate:
    - `_resolve_signal_row_idx(...)`
    - `_entry_structure_settings(...)`
    - `_entry_structure_confirms_signal(...)`
  - Extended `filter_signals_by_trend(...)`:
    - keeps HTF trend gate
    - applies optional entry-TF BOS/CHOCH confirmation.
  - `load_symbol_mtf_data(...)` now computes entry structure for MTF path.

- `core/config_loader.py`
  - Added strategy fields:
    - `entry_structure_confirm_enabled` (default `True`)
    - `entry_structure_confirm_lookback_bars` (default `6`)
    - `entry_structure_allow_choch` (default `True`)
    - `entry_structure_require_state` (default `True`)

- `backtest/run_backtest.py`
  - MTF frame build now computes entry structure before attaching HTF trend:
    - `compute_entry_structure_df(...)` + `attach_trend_state(...)`

- Tests
  - `tests/test_mtf_trend_state.py`
    - Added explicit incremental stability test on overlapping timestamps.
    - Added entry-structure confirmation gate test.
  - `tests/test_mtf_data_fetch_smoke.py`
    - Added assertions for entry structure columns in MTF and legacy mode.

## Incremental-Safety Invariant (Mandatory)

Added explicit test:
- compute `trend_state` on dataset A
- append future candles to get dataset B
- recompute on B
- verify identical `trend_state` on overlapping timestamps

This is implemented in:
- `tests/test_mtf_trend_state.py` (`test_compute_trend_state_df_incremental_stability_on_overlapping_timestamps`)

## Validation

- Targeted tests: passed.
- Full suite: `45 passed`.
- Legacy compatibility smoke (3 months, `mtf_enabled=false`) remained stable in this environment.
- MTF smoke comparison (1 month, `EURUSD,GBPUSD,XAUUSD`) showed trade-count reduction when entry confirmation enabled.

## Explicitly Unchanged

- No execution-layer changes.
- No risk-manager / position-sizing changes.
- No order placement / broker interaction logic changes.
