# Phase A - SELL Engine in Signal Layer (Confirmation)

## Scope
- Implement SELL-capable signal generation in `signal_layers/signal_generator.py` with minimal extension of existing BUY flow.
- Keep execution/risk/order modules untouched.
- Preserve legacy behavior when `mtf_enabled=false` (BUY-only by default).

## Code Changes
- `signal_layers/signal_generator.py`
  - Added `_build_sell_levels(...)` symmetric to buy-level builder.
  - Added SELL enable switch:
    - `sell_signals_enabled` (explicit opt-in), fallback to `mtf_enabled`.
  - Added SELL scan paths:
    - EQH + sweep + displacement + FVG + contextual scoring.
    - Supplementary recent-high fallback scan.
  - Fixed control-flow bug:
    - BUY bearish-state check no longer hard-returns from function.
    - BUY is gated by `buy_state_ok`; SELL path can still run.
  - Kept `Signal` schema unchanged and direction-aware (`buy`/`sell`).

- `tests/test_sell_signal_generation.py`
  - `test_sell_signal_generated_when_enabled`
    - Builds deterministic bearish scenario with monkeypatches and asserts at least one SELL signal with valid `SL > entry > TP`.
  - `test_sell_disabled_in_legacy_mode`
    - Confirms legacy mode (`mtf_enabled=false` and no explicit sell flag) does not emit SELL signals.

## Verification
- Unit tests:
  - Command: `PYTHONPATH=. pytest -q`
  - Result: `50 passed`

- Smoke backtest (legacy compatibility):
  - Command: `python backtest/run_backtest.py --months 1 --symbols EURUSD,GBPUSD,XAUUSD --log-level WARNING`
  - Run: `backtest/output/20260215_041942`
  - Result: unchanged legacy profile (BUY-only, same summary as prior legacy smoke).

- Smoke backtest (SELL-enabled controlled run):
  - Executed via `run_backtest(...)` with in-memory config override:
    - `strategy.mtf_enabled=true`
    - `strategy.sell_signals_enabled=true`
  - Run: `backtest/output/20260215_042001`
  - Direction counts from `backtest_trades.csv`:
    - BUY: `15`
    - SELL: `18`
  - Symbol x side:
    - `EURUSD BUY=4, SELL=4`
    - `GBPUSD BUY=3, SELL=14`
    - `XAUUSD BUY=8, SELL=0`

## Notes
- No changes were made in:
  - risk sizing modules
  - execution/order placement modules
  - trade management modules
- Phase A objective is met: SELL exists and is active in signal layer when enabled, while legacy mode remains backward compatible.
