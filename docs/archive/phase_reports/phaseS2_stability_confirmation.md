# Phase S2 Stability Confirmation

## Scope Completed

Phase S2 was implemented with strict scope control:

- A) News caching + removal of repeated network fetch from signal hot path
- B) Trade-management timeframe alignment with `entry_tf` in MTF mode
- C) Deterministic MTF bar-count sufficiency against structural lookback

No execution/risk/order-placement behavior was changed in this phase.

## A) News Caching / Hot-Path Removal

Implemented cache-first news filtering with TTL and optional background refresh in `core/economic_calendar.py`.

Key references:

- `core/economic_calendar.py:19` cache lock/state (`_NEWS_CACHE_LOCK`, `_NEWS_CACHE`)
- `core/economic_calendar.py:62` cache config loader (`_load_cache_config`)
- `core/economic_calendar.py:163` background refresh worker (`_ensure_background_refresh`)
- `core/economic_calendar.py:196` cached fetch entrypoint (`_get_cached_news`)
- `core/economic_calendar.py:251` explicit fail-mode evaluation (`evaluate_news_filter`)
- `signal_layers/signal_generator.py:204` signal path now consumes `evaluate_news_filter(...)` status
- `backtest/run_backtest.py:1110` runtime counters initialized (`news_cache_hits`, `news_cache_misses`, `news_fetch_failures`)
- `backtest/run_backtest.py:1386` counters incremented from news status
- `backtest/run_backtest.py:924` counters exported into `backtest_report.json`

Added counters in report:

- `news_cache_hits`
- `news_cache_misses`
- `news_fetch_failures`

## B) Trade Management Timeframe Alignment

Trade management now resolves timeframe independently:

- MTF ON  -> management on `entry_tf`
- MTF OFF -> management on `trend_tf` (legacy behavior)

Key references:

- `main.py:145` `_resolve_management_timeframe(cfg)`
- `main.py:655` management TF selection in `manage_active_trades`
- `main.py:694` candle fetch uses resolved management TF
- `tests/test_management_timeframe.py:14` asserts MTF mode resolves to `M15`
- `tests/test_management_timeframe.py:25` asserts legacy mode resolves to `H4`

## C) MTF Data Sufficiency vs Structural Lookback

MTF loader now computes required bar counts and enforces minimum fetch size per TF.

Key references:

- `core/mtf_utils.py:52` `compute_required_mtf_bar_counts(cfg)`
- `core/mtf_utils.py:94` `_load_symbol_df(..., count_required=...)`
- `core/mtf_utils.py:878` required counts computed in `load_symbol_mtf_data`
- `core/mtf_utils.py:886` trend TF fetch with required count
- `core/mtf_utils.py:920` entry TF fetch with required count
- `core/mtf_utils.py:928` confirm TF fetch with required count
- `tests/test_mtf_required_bars.py:61` verifies requested counts >= required counts

## Validation

### Unit Tests

Command:

```bash
python -m pytest -q
```

Result:

- `81 passed`

### Smoke Backtests (1 month, EURUSD/GBPUSD/XAUUSD)

1) Legacy-compatible run (`mtf_enabled=false`)

- Run dir: `backtest/output/phaseS2_smoke/20260216_032353`
- `news_filter_unavailable_count`: `1`
- `news_cache_hits`: `212`
- `news_cache_misses`: `1`
- `news_fetch_failures`: `1`

2) MTF run (`mtf_enabled=true`, `trend_tf=H4`, `entry_tf=M15`)

- Run dir: `backtest/output/phaseS2_smoke_mtf/20260216_032535`
- `run_metadata.timeframe`: `M15`
- `run_metadata.trend_tf`: `H4`
- `run_metadata.entry_tf`: `M15`
- `runtime_flow_stats.bars_processed`: `5708` (entry-TF cadence)
- `news_filter_unavailable_count`: `1`
- `news_cache_hits`: `5557`
- `news_cache_misses`: `1`
- `news_fetch_failures`: `1`

Interpretation:

- News unavailability no longer scales with decision count (no hot-path HTTP flood).
- High cache-hit ratio confirms reuse of cached calendar state.
- MTF run operates on entry timeframe cadence (`M15`) while preserving HTF trend timeframe.

## Files Modified in S2

- `core/economic_calendar.py`
- `signal_layers/signal_generator.py`
- `backtest/run_backtest.py`
- `main.py`
- `core/mtf_utils.py`
- `tests/test_management_timeframe.py`
- `tests/test_mtf_required_bars.py`
