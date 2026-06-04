# Buy-Side Root Cause Fix (2026-02-23)

## Problem observed
- BUY performance can degrade sharply in fast adverse moves (notably on `XAUUSD`) while SELL side remains acceptable.
- Existing tests mostly validated direction correctness, but did not validate **anchor relevance** (how far/old liquidity anchor could be).

## Root causes found
1. **Liquidity anchor window could include pre-formation candles**
   - SL anchor could be selected from candles before the setup level was formed.
   - This allows stale/irrelevant anchors to affect BUY/SSELL SL construction.

2. **No explicit optional cap on anchor distance from swept level**
   - Very distant anchors were not bounded when anchor mode was enabled.
   - This can create unstable stop distances under regime shifts.

## Code fixes implemented
- `signal_layers/signal_generator.py`
  - `_build_buy_levels(...)` and `_build_sell_levels(...)` now accept `formed_idx` and enforce:
    - anchor search starts at `max(lookback_start, formed_idx)`
  - Added optional `max_anchor_distance` guard in both builders.
  - Wired config value `strategy.sl_liquidity_anchor_max_atr_distance` into runtime (`ATR * multiplier`).

- `core/config_loader.py`
  - Added `StrategyConfig.sl_liquidity_anchor_max_atr_distance: float = 0.0`
  - `0.0` keeps legacy behavior for backward compatibility.

- `config/config.yaml`
  - Added:
    - `strategy.sl_liquidity_anchor_max_atr_distance: 0.0`

## Test hardening
- `tests/test_sl_distance_floor.py`
  - Added/updated tests for:
    - min-risk floor behavior (BUY/SELL)
    - anchor distance guard behavior (BUY/SELL)
    - formation-index bounded anchor search (BUY/SELL)

All tests pass:
- `python -m pytest -q` -> `185 passed`

## Validation runs
- `BUY_DIAG_POSTFIX_SMOKE_7D`: BUY underperformance still appears in this short window, concentrated in `XAUUSD` counter-trend attempts.
- Fix removes a structural anchoring flaw and adds missing test coverage; it does not force strategy-side bias changes by default.

## Operational note
- Since `sl_liquidity_anchor_max_atr_distance` is default `0.0`, behavior is unchanged unless explicitly enabled.
- This was kept to avoid hidden strategy drift in live/dry/backtest without deliberate tuning.
