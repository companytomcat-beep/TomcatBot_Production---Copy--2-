# TASK-0117

- ID: TASK-0117
- Title: Calibrate execution-cost realism (spread/slippage/commission/swap)
- Status: done
- Priority: medium
- Dependencies: [TASK-0116]
- Created At: 2026-03-12 10:44:29
- Updated At: 2026-03-13 05:08:36

## Summary
- Backtest costs must reflect real execution conditions before capital promotion.
- Goal: calibrate per-symbol cost profiles and measure sensitivity of metrics.

## Done Criteria
- [x] Define cost profiles for key symbol classes (FX and Gold at minimum).
- [x] Report PF/expectancy deltas between zero-cost and calibrated-cost modes.
- [x] Keep scenarios reproducible via profile-based config.
- [x] Add at least one automated test for cost model correctness.

## Progress Notes
- Added profile-based cost scenarios:
  - `config/profiles/cost_model_zero.yaml`
  - `config/profiles/cost_model_calibrated_fx_xau.yaml`
- Added deterministic unit tests for entry/exit cost accounting:
  - `tests/test_execution_cost_model.py`
- Produced calibration report:
  - `docs/execution_cost_calibration.md`
  - `runtime/reports/task0117_cost_delta_7d.csv`
- Executed reproducible 7-day comparison:
  - `task0117_cost_zero_7d`
  - `task0117_cost_calibrated_7d`

## Output / Changed Files
- config/profiles/cost_model_*.yaml
- docs/execution_cost_calibration.md
- tests/test_execution_cost_model.py

## Execution Notes
- This task reduces optimistic bias in backtest performance.
- Started with code-path audit in `backtest/run_backtest.py`; cost hooks already exist for spread/slippage/commission/swap and need profile calibration + reproducible comparisons.
