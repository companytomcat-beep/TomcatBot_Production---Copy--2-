# Phase FIX-FILL Confirmation

## Scope
Applied a minimal execution-layer fix to anchor post-fill state to broker fill price (`price_open`) and protect against wrong-side SL/TP after fill.
No signal criteria/strategy logic changes were made.

## What Changed

### 1) Post-fill validation and re-anchor utilities
- Added post-fill side reason codes and validators in `core/order_validation.py:18`, `core/order_validation.py:229`, `core/order_validation.py:265`.
- `validate_levels_relative_to_fill(direction, fill, sl, tp)` enforces:
  - BUY: `sl < fill < tp`
  - SELL: `tp < fill < sl`
- `reanchor_levels_to_fill(...)` rebuilds SL/TP distances from signal anchor to fill anchor.

### 2) Live execution now uses canonical fill entry
- Main flow now tracks post-fill counters in `main.py:70` and logs summary in `main.py:479`.
- Added helpers for fill extraction and safe corrective actions:
  - `main.py:324` `_extract_fill_position`
  - `main.py:358` `_append_post_fill_event`
  - `main.py:404` `_close_position_safe`
- Live order path now:
  - captures fill and sets canonical entry (`entry_price`/`fill_price_open`)
  - re-anchors SL/TP to fill when needed
  - validates post-fill side constraints
  - attempts modify when required
  - force-closes if still invalid (safe fallback)
  at `main.py:933` to `main.py:1272`.

### 3) Verification no longer accepts wrong-side levels
- Added row-level verification helper in `core/data_engine.py:18`.
- Post-open verification now calls this helper and blocks `verified=True` when fill-relative SL/TP is invalid:
  - `core/data_engine.py:1026` to `core/data_engine.py:1080`.

### 4) Trade management now prefers fill-based entry
- `execution_layer/trade_guardian.py:98` adds canonical entry resolver.
- BE/trailing now use `entry_price`/`fill_price_open` before legacy `entry` at `execution_layer/trade_guardian.py:313`.

### 5) Persistence/restore keeps both signal and fill anchors
- Restore now hydrates canonical entry + signal entry in `core/startup_manager.py:100` to `core/startup_manager.py:128`.
- Shutdown persistence now stores `signal_entry`, `fill_price_open`, `entry_price`, `initial_sl` in `core/startup_manager.py:261` to `core/startup_manager.py:264`.

### 6) Backtest observability and post-fill counters
- Added post-fill counters to report/runtime in `backtest/run_backtest.py:982` and `backtest/run_backtest.py:1204`.
- Added post-fill re-anchor + event emission in pending order execution:
  - `POST_FILL_LEVELS_MODIFIED` at `backtest/run_backtest.py:1315` and `backtest/run_backtest.py:1424`
  - `POST_FILL_LEVELS_INVALID` at `backtest/run_backtest.py:1381`
  - `POST_FILL_FORCE_CLOSE` at `backtest/run_backtest.py:1448`

## Tests Added
- `tests/test_post_fill_reanchor.py:15`
- `tests/test_post_fill_reanchor.py:31`
- `tests/test_data_engine_post_fill_verify.py:11`
- `tests/test_data_engine_post_fill_verify.py:30`
- `tests/test_trade_guardian.py:108`

## Validation Run
- Full tests: `python -m pytest -q` -> **113 passed**.
- Smoke backtest: `python backtest/run_backtest.py --months 1 --symbols EURUSD --output-dir backtest/output/smoke_fix_fill --log-level ERROR`
  - Run dir: `backtest/output/smoke_fix_fill/20260217_051559`
  - Report counters include:
    - `post_fill_reanchor_count: 3`
    - `post_fill_invalid_levels_count: 0`
    - `post_fill_modify_attempts: 0`
    - `post_fill_modify_failures: 0`
    - `post_fill_force_close_count: 0`
  - `management_events.csv` contains `POST_FILL_LEVELS_MODIFIED` events.

## Example Log (from new behavior)
`[POST-FILL] Re-anchoring EURUSD BUY to fill price (signal_entry=1.36373000 fill_price=1.36404000)`
