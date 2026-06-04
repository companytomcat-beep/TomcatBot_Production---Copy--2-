# Phase 6 Confirmation (Liquidity-Context Filter Layer)

Date: 2026-02-15

## Objective

Add causal liquidity-context awareness (sweep + proximity) as a minimal filter layer on top of existing MTF gating to avoid mid-range entries, without touching execution/risk modules.

## Implemented

- `core/mtf_utils.py`
  - Added liquidity settings resolver:
    - `_liquidity_context_settings(...)`
  - Added causal liquidity evaluator:
    - `evaluate_liquidity_context_at_index(...)`
    - Uses only bars up to target index (`hist = df[:idx+1]`).
    - Uses existing modules:
      - `identify_swings(...)`
      - `find_equal_levels(...)`
      - `check_liquidity_sweep(...)`
    - Enforces:
      - proximity to nearest EQH/EQL via ATR threshold
      - recent sweep requirement (optional by config)
  - Added helper:
    - `_liquidity_context_confirms_signal(...)`
  - Extended `filter_signals_by_trend(...)` to include liquidity confirmation after:
    - trend alignment
    - entry-structure confirmation

- `core/config_loader.py`
  - Added strategy parameters (with safe defaults):
    - `liquidity_context_enabled`
    - `liquidity_context_lookback_bars`
    - `liquidity_sweep_lookback_bars`
    - `liquidity_proximity_atr_mult`
    - `liquidity_require_sweep`
    - `liquidity_require_volume_confirmation`
    - `liquidity_eq_atr_multiplier`
    - `liquidity_require_equal_level`

## Causality and Incremental Safety

- Liquidity decision for index `i` is computed only from candles `<= i`.
- No future bars are accessed for sweep/proximity decisions.
- Incremental-stability test added for overlap behavior.

## Tests Added/Updated

- `tests/test_mtf_trend_state.py`
  - `test_liquidity_context_blocks_midrange_entry`
  - `test_liquidity_context_allows_near_recent_sweep`
  - `test_liquidity_context_incremental_stability_on_overlap`
  - (Trend incremental invariant remains covered as well.)

- `tests/test_mtf_data_fetch_smoke.py`
  - Existing MTF data assertions remain valid.

## Validation

- Full test suite: `48 passed`.
- Legacy compatibility (`mtf_enabled=false`) preserved in 3-month smoke run.
- MTF smoke comparison (1 month, `EURUSD,GBPUSD,XAUUSD`):
  - liquidity disabled: 33 trades
  - liquidity enabled: 15 trades

## Explicitly Unchanged

- No execution-layer edits.
- No risk sizing / SLTP / order placement changes.
