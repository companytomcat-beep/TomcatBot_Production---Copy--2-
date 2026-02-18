# PHASE TM — Edge-aware Time Management Confirmation

## Status
- Implemented and validated.
- Backward compatibility preserved: feature is OFF by default.
- No changes were made to signal generation criteria or order placement flow; only trade management/reporting were extended.

## Config Keys (default OFF)
- `execution.time_mgmt_enabled: false`
- `execution.time_mgmt_entry_tf_only: true`
- `execution.time_mgmt_grace_bars: 12`
- `execution.time_mgmt_protection_bars: 24`
- `execution.time_mgmt_hard_bars: 48`
- `execution.time_mgmt_allow_loss_exit: false`
- `execution.time_mgmt_max_loss_r_multiple: 0.2`
- `execution.time_mgmt_min_progress_r: 0.2`

References:
- `core/config_loader.py:84`
- `core/config_loader.py:85`
- `core/config_loader.py:86`
- `core/config_loader.py:87`
- `core/config_loader.py:88`
- `core/config_loader.py:89`
- `core/config_loader.py:90`
- `core/config_loader.py:91`
- `config/config.yaml:83`
- `config/config.yaml:84`
- `config/config.yaml:85`
- `config/config.yaml:86`
- `config/config.yaml:87`
- `config/config.yaml:88`
- `config/config.yaml:89`
- `config/config.yaml:90`

## Implementation

### 1) New causal evaluator
- Added `execution_layer/time_management.py`:
  - `evaluate_trade_time_state(...)` computes:
    - `age_bars`
    - `progress_r`
    - `is_edge_invalid`
    - `invalid_reasons`
    - `is_stalled`
- Uses only current/past entry bars (causal).

References:
- `execution_layer/time_management.py:116`
- `execution_layer/time_management.py:123`
- `execution_layer/time_management.py:124`
- `execution_layer/time_management.py:125`
- `execution_layer/time_management.py:126`
- `execution_layer/time_management.py:127`
- `execution_layer/time_management.py:204`
- `execution_layer/time_management.py:207`

### 2) Trade management wiring
- Extended `manage_open_positions(...)` with TM config/timeframe context.
- Added phase logic (grace/protection/hard), protected invalid state, close reason codes, and conservative SL tightening.
- Added event emission helper and close helper.

References:
- `execution_layer/trade_guardian.py:225`
- `execution_layer/trade_guardian.py:240`
- `execution_layer/trade_guardian.py:289`
- `execution_layer/trade_guardian.py:609`
- `execution_layer/trade_guardian.py:620`
- `execution_layer/trade_guardian.py:683`
- `execution_layer/trade_guardian.py:726`
- `execution_layer/trade_guardian.py:749`

### 3) Runtime/backtest call-path wiring
- Live manager passes TM config and timeframe context:
  - `main.py:848`
  - `main.py:950`
  - `main.py:964`
  - `main.py:965`
  - `main.py:966`
- Backtest manager passes TM config and timeframe context:
  - `backtest/run_backtest.py:1106`
  - `backtest/run_backtest.py:1415`
  - `backtest/run_backtest.py:1430`
  - `backtest/run_backtest.py:1431`
  - `backtest/run_backtest.py:1432`

### 4) Observability/reporting
- Added report fields:
  - `time_mgmt_close_count`
  - `time_mgmt_close_reasons`
  - `time_mgmt_protected_count`
  - `avg_duration_by_exit_reason`

References:
- `backtest/run_backtest.py:871`
- `backtest/run_backtest.py:975`
- `backtest/run_backtest.py:976`
- `backtest/run_backtest.py:977`
- `backtest/run_backtest.py:978`
- `backtest/run_backtest.py:1187`
- `backtest/run_backtest.py:1188`
- `backtest/run_backtest.py:1189`
- `backtest/run_backtest.py:1740`
- `backtest/run_backtest.py:1743`
- `backtest/run_backtest.py:1747`
- `backtest/run_backtest.py:1748`
- `backtest/run_backtest.py:1749`

## Tests
- Added `tests/test_time_management.py`:
  - no time-only loss exit when `allow_loss_exit=false`
  - edge-invalid close at/above BE
  - stalled close at hard limit at/above BE
  - small-loss close only when enabled and within cap
  - reason codes/events asserted

References:
- `tests/test_time_management.py:83`
- `tests/test_time_management.py:110`
- `tests/test_time_management.py:138`
- `tests/test_time_management.py:166`

Suite result:
- `python -m pytest -q` → `101 passed`

## Smoke Metrics (Before/After)
- Profile (speed-optimized):
  - `months=1`
  - `symbols=XAUUSD`
  - `strategy.mtf_enabled=true`
  - `strategy.sell_signals_enabled=true`
  - `strategy.backtest_disable_news_filter=true`
  - `strategy.score_threshold=40` (smoke-only to ensure enough trades)

Runs:
- Before (TM OFF):
  - `backtest/output/phasetm_fast_before3/20260216_094555/backtest_report.json`
- After (TM ON):
  - `backtest/output/phasetm_fast_after3/20260216_095115/backtest_report.json`

Key comparison:
- `total_trades`: `14` → `20`
- `net_profit`: `-62.47` → `155.46`
- `profit_factor`: `0.904` → `1.214`
- `time_mgmt_close_count`: `0` → `9`
- `time_mgmt_protected_count`: `0` → `7`
- `time_mgmt_close_reasons`: `{}` → `{"EDGE_INVALID_HARD_LIMIT": 9}`
- `avg_duration_by_exit_reason` now includes `EDGE_INVALID_HARD_LIMIT` in TM-ON run.

## TIME_MGMT Event Examples (management_events.csv)
Source:
- `backtest/output/phasetm_fast_after3/20260216_095115/management_events.csv`

Short excerpts:
- `TIME_MGMT_EDGE_INVALID_PROTECTED`:
  - `symbol=XAUUSD, ticket=2, age_bars=435, progress_r=-0.0989, reason_code=EDGE_INVALID_PROTECTED, invalid_reasons=OPPOSITE_STRUCTURE_BREAK`
- `TIME_MGMT_CLOSE_EDGE_INVALID`:
  - `symbol=XAUUSD, ticket=3, age_bars=580, progress_r=0.9736, reason_code=EDGE_INVALID_HARD_LIMIT, invalid_reasons=OPPOSITE_STRUCTURE_BREAK`

## Note on Runtime
- Full MTF smoke can still be slow on dense M15 timelines.
- For fast iteration, use single-symbol smoke and shorter windows.
