# Phase E - Min Volume Policy (Confirmation)

## Goal
Reduce skip frequency caused by `VOLUME_BELOW_MIN` while keeping risk bounded.

## What Changed
1. Config additions
- Added risk config fields:
  - `min_volume_policy` (`REJECT` default, `ROUND_UP_WITH_CAP` optional)
  - `max_risk_multiplier_when_rounding` (default `1.2`)
- References:
  - `core/config_loader.py:16`
  - `core/config_loader.py:18`
  - `config/config.yaml:12`
  - `config/config.yaml:13`
  - `config/config_backup.yaml:12`
  - `config/config_backup.yaml:13`

2. `compute_volume` policy behavior
- Extended `core/position_sizing.compute_volume(...)` with:
  - `min_volume_policy`
  - `max_risk_multiplier_when_rounding`
- New reason codes:
  - `ROUNDED_TO_MIN_VOLUME`
  - `MIN_VOLUME_EXCEEDS_RISK_CAP`
- Behavior when `raw_volume < min_volume`:
  - `REJECT` -> reject with `VOLUME_BELOW_MIN`
  - `ROUND_UP_WITH_CAP`:
    - try rounding to minimum tradable volume
    - compute actual implied risk
    - accept only if `actual_risk <= target_risk * max_risk_multiplier_when_rounding`
    - else reject with `MIN_VOLUME_EXCEEDS_RISK_CAP`
- References:
  - `core/position_sizing.py:64`
  - `core/position_sizing.py:117`
  - `core/position_sizing.py:146`

3. Backtest report counters/histograms
- Added:
  - `sizing_roundups_count`
  - `sizing_roundup_reasons`
- Included in `backtest_report.json` and runtime stats aggregation.
- References:
  - `backtest/run_backtest.py:1022`
  - `backtest/run_backtest.py:1128`
  - `backtest/run_backtest.py:1136`
  - `backtest/run_backtest.py:1140`
  - `backtest/run_backtest.py:872`
  - `backtest/run_backtest.py:873`

4. Live / dry-run routing
- Live path reads new risk policy config and passes into `compute_volume`.
  - `main.py:320`
  - `main.py:335`
  - `main.py:345`
- Dry-run path reads and passes same policy config.
  - `main_dry_run_pipeline.py:161`
  - `main_dry_run_pipeline.py:176`
  - `main_dry_run_pipeline.py:186`

## Tests
1. Added/updated sizing tests:
- `tests/test_compute_volume_rounding.py:68`
  - round-up allowed under cap
- `tests/test_compute_volume_rounding.py:87`
  - round-up rejected over cap
- `tests/test_compute_volume_rounding.py:106`
  - default legacy policy remains REJECT

2. Full suite:
- `pytest -q` => `63 passed`

## Smoke Validation
Same short backtest setup (1 month, H4, `EURUSD,GBPUSD,XAUUSD`) with only policy toggle:

1. `REJECT`
- Run: `backtest/output/20260215_090225`
- `orders_skipped_risk_calc`: `24`
- `risk_calc_reasons`: `{ "VOLUME_BELOW_MIN": 24 }`
- `sizing_roundups_count`: `0`
- `sizing_roundup_reasons`: `{ "VOLUME_BELOW_MIN": 24 }`

2. `ROUND_UP_WITH_CAP` (`max_risk_multiplier_when_rounding=1.2`)
- Run: `backtest/output/20260215_090231`
- `orders_skipped_risk_calc`: `20`
- `risk_calc_reasons`: `{ "MIN_VOLUME_EXCEEDS_RISK_CAP": 20 }`
- `sizing_roundups_count`: `2`
- `sizing_roundup_reasons`: `{ "MIN_VOLUME_EXCEEDS_RISK_CAP": 20, "ROUNDED_TO_MIN_VOLUME": 2 }`

Result:
- `VOLUME_BELOW_MIN` skips decreased (`24 -> 0`) when policy enabled.
- Some trades were safely recovered via capped round-up (`2` accepted roundups).
