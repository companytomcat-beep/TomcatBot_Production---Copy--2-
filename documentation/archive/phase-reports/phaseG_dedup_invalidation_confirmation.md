# Phase G Confirmation - Signal De-duplication + Setup Invalidation

## Scope
- Implemented upstream signal blocking only.
- No changes to execution/risk/order-placement decision logic.
- Backward compatibility preserved: feature flags default to disabled.

## What Changed

### 1) New dedup/invalidation helper module
- `core/signal_dedup.py:111` `apply_signal_dedup(...)`
- `core/signal_dedup.py:168` `get_setup_invalidation_reason(...)`
- `core/signal_dedup.py:78` `make_signal_key(...)`
- `core/signal_dedup.py:107` `serialize_signal_key(...)`
- Key shape implemented:
  `(symbol, direction, entry_tf, setup_type, setup_level_bucket)`

### 2) Config wiring (disabled by default)
- `core/config_loader.py:47`
- `core/config_loader.py:48`
- `core/config_loader.py:49`
- `core/config_loader.py:50`
- `core/config_loader.py:51`
- `config/config.yaml:53`
- `config/config.yaml:54`
- `config/config.yaml:55`
- `config/config.yaml:56`
- `config/config.yaml:57`

Added strategy keys:
- `signal_dedup_enabled` (default `false`)
- `signal_dedup_cooldown_bars` (default `12`)
- `signal_dedup_atr_bucket_mult` (default `0.25`)
- `setup_invalidation_enabled` (default `false`)
- `setup_invalidation_move_atr_mult` (default `1.5`)

### 3) Signal metadata for stable setup typing
- `signal_layers/signal_generator.py:26`
- `signal_layers/signal_generator.py:27`
- `signal_layers/signal_generator.py:382`
- `signal_layers/signal_generator.py:397`
- `signal_layers/signal_generator.py:569`
- `signal_layers/signal_generator.py:584`

Added optional fields to `Signal`:
- `setup_type`
- `setup_level`

No signal criteria were changed; metadata only.

### 4) Backtest pipeline integration + reporting/events
- `backtest/run_backtest.py:43`
- `backtest/run_backtest.py:75`
- `backtest/run_backtest.py:917`
- `backtest/run_backtest.py:918`
- `backtest/run_backtest.py:919`
- `backtest/run_backtest.py:1054`
- `backtest/run_backtest.py:1117`
- `backtest/run_backtest.py:1136`
- `backtest/run_backtest.py:1386`
- `backtest/run_backtest.py:1404`
- `backtest/run_backtest.py:1456`
- `backtest/run_backtest.py:1572`

Added management events:
- `SIGNAL_DEDUP_BLOCK`
- `SETUP_INVALIDATED`

Added report counters/histograms:
- `duplicate_signal_blocks_dedup`
- `setups_invalidated_count`
- `invalidation_reasons`

### 5) Live/dry-run dedup wiring (upstream only)
- `main.py:174`
- `main.py:175`
- `main.py:176`
- `main_dry_run_pipeline.py:52`
- `main_dry_run_pipeline.py:53`
- `main_dry_run_pipeline.py:54`

## Tests Added
- `tests/test_signal_dedup.py:22`
- `tests/test_signal_dedup.py:70`

Coverage:
- repeated signals inside cooldown are blocked
- invalidation reason resolution (opposite trend / move-away)

## Validation

### Unit tests
- Command: `PYTHONPATH=. pytest -q`
- Result: `70 passed`

### Smoke backtest (1 month, all configured symbols)
- Baseline (features OFF):
  - `backtest/output/phaseg_baseline_all2/20260215_094518/backtest_report.json`
- Phase G enabled (features ON):
  - `backtest/output/phaseg_enabled_all2/20260215_094617/backtest_report.json`

Metrics:
- `signals_generated`: `521 -> 225` (material reduction, -56.8%)
- `orders_executed`: `69 -> 63` (small reduction, -8.7%, no collapse)
- `duplicate_signal_blocks_dedup`: `0 -> 296`
- `setups_invalidated_count`: `0 -> 0` (none in this run)

Management events:
- `backtest/output/phaseg_enabled_all2/20260215_094617/management_events.csv`
- Contains `296` rows with `event=SIGNAL_DEDUP_BLOCK`

### Additional 1-month smoke (EURUSD/GBPUSD/XAUUSD)
- Enabled run:
  - `backtest/output/phaseg_enabled/20260215_094146/backtest_report.json`
- `setups_invalidated_count = 2`
- `invalidation_reasons.PRICE_MOVED_AWAY = 2`

## Backward Compatibility
- Defaults are OFF in `config/config.yaml`.
- With OFF flags, legacy behavior remains unchanged.
