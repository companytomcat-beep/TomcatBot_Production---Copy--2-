# Phase S4-B: Liquidity Fallback Constraint Confirmation

## Scope

Completed only issue #10:

- Added configurable fallback modes for synthetic liquidity levels
- Preserved backward compatibility with default `LEGACY`
- Added fallback usage/block counters and reason histogram to backtest report

No execution/risk/order-placement logic was changed.

## Changes Implemented

### 1) Configurable fallback mode

Added `strategy.liquidity_fallback_mode`:

- `LEGACY` (default): keeps prior behavior
- `OFF`: no fabricated levels
- `CONSERVATIVE`: fallback only with stronger confirmation

Code refs:

- `core/config_loader.py:56`
- `config/config.yaml:49`
- `signal_layers/signal_generator.py:179`

### 2) Fallback behavior by mode

Buy/Sell fallback handling now branches by mode:

- `LEGACY`: keeps 1.01x/0.99x fallback behavior
- `OFF`: blocks fallback when no EQ levels
- `CONSERVATIVE`: requires stronger context before allowing fallback

Code refs:

- `signal_layers/signal_generator.py:381` (BUY mode switch)
- `signal_layers/signal_generator.py:590` (SELL mode switch)
- `signal_layers/signal_generator.py:251` (`_allow_conservative_fallback`)

### 3) Counters and reasons

Added diagnostics:

- `liquidity_fallback_used_count`
- `liquidity_fallback_blocked_count`
- `liquidity_fallback_reasons`

Published per call and aggregated in backtest report.

Code refs:

- `signal_layers/signal_generator.py:34`
- `signal_layers/signal_generator.py:789`
- `backtest/run_backtest.py:1124`
- `backtest/run_backtest.py:1472`
- `backtest/run_backtest.py:933`

## Tests

New tests:

- `tests/test_liquidity_fallback_modes.py:123` LEGACY keeps behavior
- `tests/test_liquidity_fallback_modes.py:132` OFF blocks fabricated fallback
- `tests/test_liquidity_fallback_modes.py:142` CONSERVATIVE blocks without confirmation
- `tests/test_liquidity_fallback_modes.py:151` CONSERVATIVE allows with confirmation

Validation:

```bash
python -m pytest -q
```

Result: `92 passed`

## Smoke Backtest

### Default (LEGACY)

- Run: `backtest/output/phaseS4B_smoke/20260216_044730`
- `liquidity_fallback_used_count = 944`
- `liquidity_fallback_blocked_count = 0`
- `liquidity_fallback_reasons = {"LEGACY_BUY_EXTENDED_LEVELS": 118}`

### OFF (temporary override)

- Run: `backtest/output/phaseS4B_smoke_off/20260216_044751`
- `liquidity_fallback_used_count = 0`
- `liquidity_fallback_blocked_count = 0`
- `liquidity_fallback_reasons = {}`

### CONSERVATIVE (temporary override)

- Run: `backtest/output/phaseS4B_smoke_cons/20260216_044812`
- `liquidity_fallback_used_count = 0`
- `liquidity_fallback_blocked_count = 0`
- `liquidity_fallback_reasons = {}`

Interpretation:

- Default mode preserves prior behavior.
- OFF/CONSERVATIVE remove fabricated fallback usage in this smoke scenario.
- Counters are available in `backtest_report.json` for observability.

