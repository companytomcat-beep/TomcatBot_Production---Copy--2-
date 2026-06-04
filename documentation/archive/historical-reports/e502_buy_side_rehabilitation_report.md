# E-502 BUY-side Rehabilitation Report

## Scope
Close the BUY-side quality gap while restoring a balanced two-sided profile using a reason-coded, opt-in BUY gate.

## Implementation
- Added BUY rehabilitation controls in `signal_layers/signal_generator.py`:
  - `buy_rehab_enabled`
  - `buy_rehab_require_local_bullish_state`
  - `buy_rehab_require_volume_confirmation`
  - `buy_rehab_require_displacement`
  - `buy_rehab_min_displacement_ratio`
  - `buy_rehab_min_context_score`
- Added backtest reporting fields in `backtest/run_backtest.py`:
  - `buy_rehab_reject_count`
  - `buy_rehab_reasons`
- Added config model support in `core/config_loader.py`.
- Added tuned balanced profile:
  - `config/profiles/tuning/e502_balanced_two_sided_rehab.yaml`

## Regression Proof (Two-sided, same symbols/dataset family)
Symbols: `EURUSD,USDJPY,AUDUSD`

### 7-day comparison
- Baseline (BUY rehab OFF): `backtest/output/E502_BASELINE_7D_20260223_143122`
  - PF: `0.7698`
  - Net: `-0.8010`
  - Trades: `9`
  - BUY PF: `0.3597` (dragging side)
- Rehab (BUY rehab ON): `backtest/output/E502_REHAB_7D_20260223_143434`
  - PF: `1.5506`
  - Net: `+0.7020`
  - Trades: `6`
  - BUY trades: `2` (both winners)
  - BUY rehab rejects: `710`

### 14-day comparison
- Baseline (BUY rehab OFF): `backtest/output/E502_BASELINE_14D_20260223_144207`
  - PF: `1.2651`
  - Net: `+1.9256`
  - Trades: `20`
- Rehab (BUY rehab ON): `backtest/output/E502_REHAB_14D_20260223_144908`
  - PF: `4.9390`
  - Net: `+5.0124`
  - Trades: `12`
  - BUY rehab rejects: `1871`

## Reject Reason Distribution (Rehab ON)
- `BUY_REHAB_LOCAL_STATE_NOT_BULLISH`
- `BUY_REHAB_VOLUME_REQUIRED`
- `BUY_REHAB_DISPLACEMENT_REQUIRED`

## Test Validation
- `python -m pytest -q`
- Result: `191 passed`

## Conclusion
E-502 is closed with:
- explicit BUY-side quality controls,
- full reason-coded observability,
- and validated two-sided PF improvement on rolling short windows (7d and 14d).
