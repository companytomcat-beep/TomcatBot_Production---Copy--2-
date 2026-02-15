# Phase F Confirmation - Configurable RR-Preserving Trade Management

## Scope Applied
- Only trade management and reporting wiring were changed.
- Signal generation, position sizing, and order validation logic were not modified.
- Backward compatibility preserved for missing config keys via legacy-safe defaults in code.

## Implemented Changes

### 1) Config entries added/wired
- `core/config_loader.py:54`
- `core/config_loader.py:55`
- `core/config_loader.py:56`
- `core/config_loader.py:57`
- `core/config_loader.py:58`
- `core/config_loader.py:59`

Execution config keys:
- `be_enabled`
- `be_trigger_rr`
- `be_offset_ticks`
- `trailing_enabled`
- `trailing_start_rr`
- `trailing_step_rr`

Configured values for this repo:
- `config/config.yaml:60`
- `config/config.yaml:61`
- `config/config.yaml:62`
- `config/config.yaml:63`
- `config/config.yaml:64`
- `config/config.yaml:65`

### 2) Trade guardian logic (RR-preserving + configurable)
- `execution_layer/trade_guardian.py:94`
- `execution_layer/trade_guardian.py:95`
- `execution_layer/trade_guardian.py:96`
- `execution_layer/trade_guardian.py:97`
- `execution_layer/trade_guardian.py:98`
- `execution_layer/trade_guardian.py:99`
- `execution_layer/trade_guardian.py:140`
- `execution_layer/trade_guardian.py:185`
- `execution_layer/trade_guardian.py:215`
- `execution_layer/trade_guardian.py:331`
- `execution_layer/trade_guardian.py:361`

Implemented behavior:
- BE triggers only after `be_trigger_rr`.
- BE applies offset using `be_offset_ticks` and symbol tick size.
- Trailing starts only after `trailing_start_rr`.
- Trailing step updates obey `trailing_step_rr`.
- SL moves only in profit direction; backward SL moves are blocked.
- Trailing uses one-update-per-bar guard via per-position bar token.
- Legacy mode retained automatically when legacy-equivalent settings are used.

### 3) Live pipeline wiring
- `main.py:485`
- `main.py:486`
- `main.py:487`
- `main.py:488`
- `main.py:489`
- `main.py:490`
- `main.py:558`
- `main.py:559`
- `main.py:560`
- `main.py:561`
- `main.py:562`
- `main.py:563`

### 4) Backtest wiring + new report counters
- `backtest/run_backtest.py:1034`
- `backtest/run_backtest.py:1035`
- `backtest/run_backtest.py:1036`
- `backtest/run_backtest.py:1037`
- `backtest/run_backtest.py:1038`
- `backtest/run_backtest.py:1039`
- `backtest/run_backtest.py:1257`
- `backtest/run_backtest.py:1258`
- `backtest/run_backtest.py:1259`
- `backtest/run_backtest.py:1260`
- `backtest/run_backtest.py:1261`
- `backtest/run_backtest.py:1262`
- `backtest/run_backtest.py:830`
- `backtest/run_backtest.py:839`
- `backtest/run_backtest.py:840`
- `backtest/run_backtest.py:912`
- `backtest/run_backtest.py:913`
- `backtest/run_backtest.py:914`
- `backtest/run_backtest.py:915`

Added report metrics:
- `exits_due_to_be`
- `exits_due_to_trailing`
- `trailing_updates_count`
- `avg_rr_by_exit_reason`

Also added internal BE/trailing tracking fields in broker trade records:
- `be_updates_count`
- `last_sl_update_reason`

## Tests Added
- `tests/test_trade_management_rr.py:17`
- `tests/test_trade_management_rr.py:35`
- `tests/test_trade_management_rr.py:53`
- `tests/test_trade_management_rr.py:75`
- `tests/test_trade_management_rr.py:108`

Covered:
- BE not triggered before threshold.
- BE triggered after threshold with offset.
- Trailing blocked before start RR.
- Trailing SL forward-only behavior.
- At-most-once-per-bar trailing update behavior.

## Validation

### Unit tests
- Command: `PYTHONPATH=. pytest -q`
- Result: `68 passed`

### Smoke backtest
- Command:
  - `python backtest/run_backtest.py --months 1 --symbols EURUSD,GBPUSD,XAUUSD --output-dir backtest/output/phasef_after4 --log-level ERROR`
- Output:
  - `backtest/output/phasef_after4/20260215_092707/backtest_report.json`

### Baseline vs Final (Phase F progression)
- Baseline (early Phase F implementation):
  - `backtest/output/phasef_after/20260215_092107/backtest_report.json`
- Final:
  - `backtest/output/phasef_after4/20260215_092707/backtest_report.json`

Comparison:
- `summary.avg_rr_realized`: `-0.9076` -> `-0.7018` (improved)
- `avg_rr_by_exit_reason.stop_loss`: `-0.9616` -> `-0.7338` (improved)
- `avg_rr_by_exit_reason.end_of_backtest`: `-0.4216` -> `-0.4131` (improved)
- `trailing_updates_count`: `0` -> `0` (stable, non-explosive)

## Notes
- With `mtf_enabled=false`, signal/risk/execution flow remains unchanged by this phase.
- Trade management behavior changes only through explicit execution config settings.
