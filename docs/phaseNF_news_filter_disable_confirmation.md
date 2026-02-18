# Phase NF Confirmation: Config-driven News Filter Disable

## Scope
- Implemented full disable path for News Filter with zero network/cache work when disabled.
- Backtest now supports a backtest-only override that force-disables news filter evaluation.
- Added observability counters so disabled vs enabled behavior is explicit in reports.

## Config Keys
- `strategy.news_filter_enabled` (default `true`)
  - `core/config_loader.py:64`
  - `config/config.yaml:63`
- `strategy.news_filter_fail_mode` (default `ALLOW`)
  - `core/config_loader.py:65`
  - `config/config.yaml:64`
- `strategy.news_filter_window_minutes` (default `30`)
  - `core/config_loader.py:66`
  - `config/config.yaml:65`
- `strategy.backtest_disable_news_filter` (default `true`, backtest-only override)
  - `core/config_loader.py:68`
  - `config/config.yaml:66`

## Implementation Changes
- News filter disabled reason standardized to `NEWS_FILTER_DISABLED`.
  - `core/economic_calendar.py:13`
- `evaluate_news_filter(...)` disabled fast-path returns immediately before cache/fetch.
  - Disabled early return: `core/economic_calendar.py:272`
  - Cache access only happens after enabled path: `core/economic_calendar.py:280`

- Signal layer now bypasses news evaluation entirely when disabled.
  - Disabled short-circuit branch: `signal_layers/signal_generator.py:295`
  - Disabled reason assignment: `signal_layers/signal_generator.py:299`
  - `evaluate_news_filter(...)` only called in enabled branch: `signal_layers/signal_generator.py:312`
  - Diagnostics snapshot kept in `LAST_NEWS_FILTER_STATUS`: `signal_layers/signal_generator.py:333`

- Backtest enforces `backtest_disable_news_filter` and records disabled counters.
  - Override logic: `backtest/run_backtest.py:1117`
  - Disabled override log: `backtest/run_backtest.py:1124`
  - Runtime counter init: `backtest/run_backtest.py:1172`
  - Aggregation logic for disabled status: `backtest/run_backtest.py:1480`
  - Report field: `backtest/run_backtest.py:955`
  - Run metadata field: `backtest/run_backtest.py:1775`

## Tests Added
- `tests/test_news_filter_disable.py:11`
  - Verifies disabled evaluate path returns allowed and does not call cache/fetch path.
- `tests/test_news_filter_disable.py:31`
  - Verifies backtest override forces disabled behavior and report counters reflect no blocks/unavailable/cache/fetch.

## Validation
- Test suite:
  - `python -m pytest -q`
  - Result: `101 passed`

- Smoke backtest (news disabled):
  - Command:
    - `python backtest/run_backtest.py --months 1 --symbols EURUSD --output-dir backtest/output/phasenf_smoke --log-level INFO`
  - Output report:
    - `backtest/output/phasenf_smoke/20260216_091919/backtest_report.json`
  - Key fields:
    - `news_filter_disabled_count = 73`
    - `news_filter_blocks_count = 0`
    - `news_filter_unavailable_count = 0`
    - `news_cache_hits = 0`
    - `news_cache_misses = 0`
    - `news_fetch_failures = 0`

This confirms News Filter is fully disable-able and does no HTTP/cache evaluation work in disabled mode (including backtests when override is active).
