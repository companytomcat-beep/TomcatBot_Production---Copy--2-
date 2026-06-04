# Phase 4 Confirmation (Structural Trend Bias on HTF)

Date: 2026-02-15

## Goal

Replace EMA proxy trend bias with structure-based HTF `trend_state` using causal swing/BOS logic, without touching execution or risk systems.

## Implemented Changes

- `core/mtf_utils.py`
  - `compute_trend_state_df(...)` now defaults to structural mode (`method="swing_bos"`):
    - Causal swing confirmation with delayed pivot confirmation (`swing_window` bars).
    - BOS only on candle close beyond last confirmed swing level (body-close rule).
    - Trend states: `BULLISH`, `BEARISH`, `NEUTRAL`.
  - Kept optional fallback `method="ema"` for compatibility/testing.
  - No change to execution/risk calls.

- `tests/test_mtf_trend_state.py`
  - Added structural causality regression:
    - prefix states remain identical when future bars are appended.
  - Added structural non-neutral detection test to ensure state machine can leave `NEUTRAL`.

## Causality / No-Lookahead

The structural trend algorithm is causal by construction:
- a pivot at index `p` is only confirmed at `p + swing_window`;
- BOS checks at bar `i` use only levels confirmed at or before `i`;
- no centered-window computation is used directly at decision time.

## Backward Compatibility

- `mtf_enabled=false` path remains legacy (single timeframe, trend filter pass-through behavior).
- No changes in execution/risk modules.
- No new dependencies introduced.

## Validation

- Test suite: `43 passed`.
- 3-month legacy backtest smoke (`mtf_enabled=false`) ran successfully after change.

## Files Modified In Phase 4

- `core/mtf_utils.py`
- `tests/test_mtf_trend_state.py`
- `docs/phase4_confirmation.md`
