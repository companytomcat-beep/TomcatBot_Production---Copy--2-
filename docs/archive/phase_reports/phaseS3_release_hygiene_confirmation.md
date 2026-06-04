# Phase S3 Release/Runtime Hygiene Confirmation

## Scope Completed

All S3 items were implemented:

1) SELL enablement is explicit and independent from `mtf_enabled`.
2) Spread gate supports per-symbol normalized units (points / pips) instead of one absolute price threshold.
3) Repo defaults/test expectations are aligned (`mtf_enabled=false`), and tests explicitly set MTF when needed.

No strategy criteria (structure/sweep/FVG) were changed.

## A) SELL Flag Clarity (Issue #7)

### What changed

- Removed implicit fallback from `sell_signals_enabled -> mtf_enabled`.
- SELL signal path is now controlled only by explicit `strategy.sell_signals_enabled`.
- Added startup log summary for SELL flag status.

### Code references

- `signal_layers/signal_generator.py:137`
  - `sell_enabled = bool(strategy_cfg.get('sell_signals_enabled', False))`
- `signal_layers/signal_generator.py:469`
  - SELL path comment updated to explicit flag behavior
- `core/config_loader.py:33`
  - Added `sell_signals_enabled: bool = False` to strategy schema
- `config/config.yaml:43`
  - Added repo default `sell_signals_enabled: false`
- `main.py:946`
  - Startup resolution of SELL status
- `main.py:948`
  - One-line log: `[INIT] SELL signals enabled=%s (mtf_enabled=%s)`

### Verification

- `tests/test_sell_flag_explicit.py:90`
  - Confirms SELL does **not** auto-enable when `mtf_enabled=true` and sell flag is false.
- `tests/test_sell_flag_explicit.py:106`
  - Confirms SELL can be enabled even when `mtf_enabled=false`.

## B) Spread Gate Scaling (Issue #8)

### What changed

Added normalized spread handling:

- Convert spread to `spread_points` using symbol `point`/`tick_size`.
- Resolve per-symbol max spread threshold via:
  1) `risk.max_spread_points_by_symbol`
  2) `risk.max_spread_pips_by_symbol` (FX)
  3) `risk.max_spread_points`
  4) `risk.max_spread_pips` (FX)
- Legacy `risk.max_spread` (absolute price) remains as backward-compatible fallback when normalized thresholds are not provided.

### Code references

- `core/order_validation.py:69`
  - `spread_price_to_points(...)`
- `core/order_validation.py:105`
  - `resolve_max_spread_points(...)`
- `core/order_validation.py:154`
  - `validate_levels(..., spread_points, max_spread_points, ...)`
- `main.py:440`
  - Reads/computes `spread_points` from live symbol info
- `main.py:447`
  - Resolves effective per-symbol max spread points
- `main.py:474`
  - Passes normalized spread inputs into `validate_levels`
- `backtest/run_backtest.py:1191`
  - Reads/computes `spread_points` for backtest symbol
- `backtest/run_backtest.py:1198`
  - Resolves effective max spread points per symbol
- `backtest/run_backtest.py:1225`
  - Passes normalized spread inputs into `validate_levels`
- `core/config_loader.py:21`
  - Added spread config fields in risk schema
- `config/config.yaml:11`
  - Added normalized spread defaults:
    - `max_spread_points: 40`
    - `max_spread_points_by_symbol.XAUUSD: 70`

### Verification

- `tests/test_spread_normalization.py:16`
  - FX vs XAU spread normalization sanity in points.
- `tests/test_spread_normalization.py:25`
  - Per-symbol override and pips-to-points resolution.
- `tests/test_spread_normalization.py:40`
  - Level validation honors normalized spread thresholds.

## C) Config/Test Hygiene (Issue #12)

### What changed

- Kept repo default `mtf_enabled: false` in config.
- Confirmed test default expectations remain correct.
- Added explicit tests for SELL/MTF decoupling and spread normalization.

### Code references

- `config/config.yaml:40`
  - `mtf_enabled: false` preserved
- `tests/test_mtf_config_defaults.py:17`
  - asserts `mtf_enabled` default false
- `tests/test_sell_flag_explicit.py`
- `tests/test_spread_normalization.py`

## Validation Results

### Test suite

Command:

```bash
python -m pytest -q
```

Result:

- `86 passed`

### 1-month smoke backtest (EURUSD, GBPUSD, XAUUSD)

Command:

```bash
python backtest/run_backtest.py --months 1 --symbols EURUSD,GBPUSD,XAUUSD --output-dir backtest/output/phaseS3_smoke --log-level ERROR
```

Run:

- `backtest/output/phaseS3_smoke/20260216_040816`

Spread behavior:

- `spread_rejects_count = 0`
- `spread_rejects_by_symbol = {}`
- `orders_skipped_invalid_levels = 0`

Interpretation:

- Spread gate no longer causes symbol-biased blanket rejects.
- Normalized thresholds behave consistently across FX and XAU symbols in smoke conditions.

