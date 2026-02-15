# Phase H Confirmation - Operational Runtime Controls

## Scope
- Implemented runtime control gates and observability only.
- No change to structure/sweep/FVG/liquidity signal criteria beyond gating.
- No change to execution/risk/order-placement logic, except adding gate inputs and reason/counter recording.

## 1) Score Threshold Wiring (config-driven)

Implemented:
- Replaced hardcoded score gate (`60`) with config-driven `strategy.score_threshold`.
- Applied to both BUY and SELL scoring gates.

References:
- `signal_layers/signal_generator.py:159`
- `signal_layers/signal_generator.py:389`
- `signal_layers/signal_generator.py:575`
- `core/config_loader.py:25`
- `config/config.yaml:52`

Behavior:
- Threshold is read from config every signal pass.
- Log lines now show the active configured threshold.

## 2) Spread Gate (pre-order)

Implemented:
- `risk.max_spread` is now loaded from config model and wired into level validation calls.
- Rejections use reason code `SPREAD_TOO_HIGH`.
- Added backtest counters and histogram:
  - `spread_rejects_count`
  - `spread_rejects_by_symbol`

References:
- `core/config_loader.py:9`
- `config/config.yaml:10`
- `main.py:322`
- `main_dry_run_pipeline.py:143`
- `backtest/run_backtest.py:1205`
- `backtest/run_backtest.py:1212`
- `backtest/run_backtest.py:920`
- `backtest/run_backtest.py:921`

Important fix included:
- `max_spread` was not previously part of `RiskConfig`, so it was silently dropped at load-time.
- Added to `RiskConfig` so the gate is now enforceable.

## 3) News Filter Reliability + Explicit Fail Modes

Implemented:
- Added config controls:
  - `strategy.news_filter_enabled`
  - `strategy.news_filter_fail_mode` (`ALLOW` / `BLOCK`)
  - `strategy.news_filter_window_minutes`
- Added explicit evaluation API with reason codes.
- Non-silent behavior on unavailable calendar (missing URL / fetch failure):
  - explicit warning log
  - explicit reason code
  - fail-mode behavior enforced

Reason codes:
- `FILTER_DISABLED`
- `UNAVAILABLE_ALLOW_MODE`
- `UNAVAILABLE_BLOCK_MODE`
- `HIGH_IMPACT_EVENT`
- `NO_HIGH_IMPACT_EVENT`

Backtest counters added:
- `news_filter_unavailable_count`
- `news_filter_blocks_count`

References:
- `core/economic_calendar.py:9`
- `core/economic_calendar.py:61`
- `signal_layers/signal_generator.py:32`
- `signal_layers/signal_generator.py:199`
- `backtest/run_backtest.py:922`
- `backtest/run_backtest.py:923`
- `backtest/run_backtest.py:1380`
- `backtest/run_backtest.py:1384`
- `core/config_loader.py:53`
- `core/config_loader.py:54`
- `core/config_loader.py:55`
- `config/config.yaml:58`
- `config/config.yaml:59`
- `config/config.yaml:60`

## Tests Added

- `tests/test_score_threshold_config.py:97`
- `tests/test_score_threshold_config.py:109`
- `tests/test_spread_gate.py:7`
- `tests/test_spread_gate.py:24`
- `tests/test_news_filter_fail_modes.py:9`
- `tests/test_news_filter_fail_modes.py:22`
- `tests/test_news_filter_fail_modes.py:35`

Result:
- `PYTHONPATH=. pytest -q`
- `77 passed`

## Smoke Validation (1-month)

### Normal runtime config
Run:
- `backtest/output/phaseh_smoke/20260215_101743/backtest_report.json`

Observed:
- `signals_generated=40`
- `orders_executed=8`
- `spread_rejects_count=0`
- `news_filter_unavailable_count=219`
- `news_filter_blocks_count=0`

### Simulated strict spread mode (for gate proof)
Run (temporary test config with very low `max_spread`):
- `backtest/output/phaseh_smoke_spread_sim2/20260215_102127/backtest_report.json`

Observed:
- `spread_rejects_count=35`
- `invalid_levels_reasons.SPREAD_TOO_HIGH=35`
- `spread_rejects_by_symbol={XAUUSD:17, EURUSD:10, GBPUSD:8}`
- `news_filter_unavailable_count=219`

## Backward Compatibility

- `news_filter_fail_mode` defaults to `ALLOW` (non-blocking on unavailability, same effective permissive behavior).
- `news_filter_enabled` default remains enabled, same as prior functional intent.
- Dedup/invalidation from Phase G remain default-disabled.
