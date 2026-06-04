# Phase D - Centralized Validation & Position Sizing (Confirmation)

## Scope
- Centralized order level validation with explicit reason codes.
- Centralized position sizing with explicit reason codes.
- Refactored backtest/live/dry paths to route through new helpers.
- No change to signal generation logic.
- No change to order execution engine internals, except upstream validation/sizing routing and reason logging.

## Implemented Modules
1. `core/order_validation.py`
- Main API: `validate_levels(...)` at `core/order_validation.py:37`
- Required reason codes implemented:
  - `SL_WRONG_SIDE` (`core/order_validation.py:10`)
  - `TP_WRONG_SIDE`
  - `SL_TOO_CLOSE`
  - `TP_TOO_CLOSE`
  - `NOT_ALIGNED_TO_TICK`
  - `BROKER_FREEZE_LEVEL` (`core/order_validation.py:15`)
  - `NAN_OR_ZERO`
  - `SPREAD_TOO_HIGH` (`core/order_validation.py:17`)

2. `core/position_sizing.py`
- Main API: `compute_volume(...)` at `core/position_sizing.py:45`
- Required reason codes implemented:
  - `TICK_VALUE_ZERO`
  - `SL_DISTANCE_ZERO`
  - `VOLUME_BELOW_MIN` (`core/position_sizing.py:12`)
  - `VOLUME_STEP_ROUNDING_TO_ZERO` (`core/position_sizing.py:13`)
  - `MARGIN_INSUFFICIENT` (`core/position_sizing.py:14`)
  - `UNKNOWN`

## Refactor Wiring
1. Backtest path
- Uses `validate_levels(...)` before placing pending orders:
  - `backtest/run_backtest.py:1070`
- Uses `compute_volume(...)` for lot sizing:
  - `backtest/run_backtest.py:1105`
- Adds counters + histograms:
  - `orders_skipped_invalid_levels`, `orders_skipped_risk_calc`
  - `invalid_levels_reasons`, `risk_calc_reasons`
  - init: `backtest/run_backtest.py:1007`
  - increment: `backtest/run_backtest.py:1082`, `backtest/run_backtest.py:1117`
- Exposes histograms in report root:
  - `backtest/run_backtest.py:865`
  - `backtest/run_backtest.py:866`

2. Live path (`main.py`)
- Uses `validate_levels(...)` upstream of execution:
  - `main.py:283`
- Uses `compute_volume(...)` upstream of execution:
  - `main.py:327`
- Logs explicit reason codes on rejection:
  - level: `main.py:295`
  - sizing: `main.py:339`

3. Dry-run path (`main_dry_run_pipeline.py`)
- Uses `validate_levels(...)`:
  - `main_dry_run_pipeline.py:107`
- Uses `compute_volume(...)`:
  - `main_dry_run_pipeline.py:168`

4. Symbol metadata enrichment for validation context
- Added spread/stops/freeze derived fields in `core/data_engine.py`:
  - function docs + keys: `core/data_engine.py:343`
  - spread/stops/freeze price derivation: `core/data_engine.py:382`

## Tests Added
1. `tests/test_validate_levels_buy_sell.py`
- buy/sell normalization + success:
  - `tests/test_validate_levels_buy_sell.py:21`
- reason-code coverage:
  - `tests/test_validate_levels_buy_sell.py:51`

2. `tests/test_compute_volume_rounding.py`
- happy path:
  - `tests/test_compute_volume_rounding.py:19`
- edge/reason-code cases:
  - `tests/test_compute_volume_rounding.py:36`

## Validation Results
1. Unit tests
- Command: `PYTHONPATH=. pytest -q`
- Result: `60 passed`

2. Smoke backtest (short)
- Run: `backtest/output/20260215_084919/backtest_report.json`
- Setup: legacy H4 override, 1 month, `EURUSD,GBPUSD,XAUUSD`

Key skip counters:
- `orders_skipped_invalid_levels`: `0`
- `orders_skipped_risk_calc`: `24`

Histograms:
- `invalid_levels_reasons`: `{}`
  - empty because invalid-level skips were zero in this smoke
- `risk_calc_reasons`:
  - `VOLUME_BELOW_MIN: 24`

Requirement status:
- Histograms are present in `backtest_report.json`.
- Histograms are non-empty when corresponding skips occur (`risk_calc_reasons` satisfied in this smoke).

## Notes
- Backward compatibility preserved:
  - existing strategy/signal logic unchanged
  - execution placement flow unchanged beyond upstream validation/sizing routing and explicit reason logging.
