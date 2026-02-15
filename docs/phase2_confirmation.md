# Phase 2 Confirmation (MTF Data Fetching + Alignment Wiring)

## Scope Kept
- No signal logic changes.
- No execution logic changes.
- No risk logic changes.
- Backward compatibility preserved for `mtf_enabled=false`.

## Implemented
- Added MTF utility module:
  - `core/mtf_utils.py`
  - `attach_trend_state_placeholder(df_entry, df_trend)` (no-lookahead backward alignment, placeholder `NEUTRAL`)
  - `load_symbol_mtf_data(...)` for unified live/dry data loading
- Wired live pipeline to load:
  - `df_entry`, `df_trend`, `df_confirm` (optional)
  - still passes only `df_entry` to current signal generator
- Wired dry-run pipeline similarly.
- Wired backtest pipeline similarly:
  - fetches `df_trend`/`df_entry`/`df_confirm` when `mtf_enabled=true`
  - uses `df_entry` as primary processing dataframe
  - keeps legacy single-timeframe behavior when `mtf_enabled=false`

## Tests Added
- `tests/test_mtf_data_fetch_smoke.py`
  - verifies MTF load path returns all required dataframes
  - verifies placeholder alignment has no lookahead (`trend_time <= entry time`)
- Existing config test retained:
  - `tests/test_mtf_config_defaults.py`

## Verification
- `pytest -q tests/test_mtf_config_defaults.py tests/test_mtf_data_fetch_smoke.py` -> passed
- Backtest compatibility check (`mtf_enabled=false`):
  - Baseline: `backtest/output/20260214_194416/backtest_report.json`
  - New run: `backtest/output/20260214_200032/backtest_report.json`
  - Key summary metrics: `SUMMARY_MATCH`

## Modified Files
- `core/mtf_utils.py`
- `main.py`
- `main_dry_run_pipeline.py`
- `backtest/run_backtest.py`
- `tests/test_mtf_data_fetch_smoke.py`
- `docs/phase2_confirmation.md`
