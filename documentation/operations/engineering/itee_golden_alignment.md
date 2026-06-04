# ITEE Golden Fixture Alignment

## Issue
- `tests/test_itee_golden_fixture.py` expected `MSE == 100`.
- Runtime output was consistently `MSE == 70`.

## Root Cause
- The current MSE state machine is *latest-event driven*.
- Existing tests in `tests/test_itee_mid_veff_stem_vrsd_mse.py` already enforce:
  - stale old `CHOCH` must not override newer structural events.
- In the golden fixture sequence, the latest structural state resolves to `INTERNAL_BREAK`, not `CHOCH`.
- Therefore deterministic output is `MSE=70`, not `MSE=100`.

## Fix Applied
- Golden fixture expectation updated to `MSE == 70`.
- Added incremental stability guard test:
  - same closed endpoint yields identical MSE/TES even after appending one future candle and excluding it.

## Validation
- Run:
  - `python -m pytest -q tests/test_itee_mid_veff_stem_vrsd_mse.py tests/test_itee_golden_fixture.py`
- Result: pass

