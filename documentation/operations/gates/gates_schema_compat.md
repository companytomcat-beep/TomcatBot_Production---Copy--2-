# Gates Schema Compatibility

## Goal
Keep promotion gates aligned with the current `backtest_report.json` schema, while preserving backward compatibility with legacy reports.

## Updated Components
- `tools/release_gate_check.py`
- `tools/check_oos_walk_forward.py`

## Compatibility Rules

### Release Gate
- Primary source:
  - `summary.profit_factor`
  - `summary.win_rate_pct`
  - `summary.total_trades`
  - `summary.expectancy_per_trade`
  - `drawdown.max_drawdown_pct`
- Legacy fallback:
  - top-level fields (`profit_factor`, `win_rate_pct`, `total_trades`, `max_drawdown_pct`, `expectancy`)
- Special handling:
  - If `profit_factor` is `null` and `gross_loss == 0` with positive `gross_profit`, gate treats PF as very high proxy value.

### OOS/Walk-Forward Gate
- Primary source:
  - `temporal_validation.oos.out_of_sample`
  - `temporal_validation.walk_forward.summary`
- Alias support:
  - `mean_test_pf` for `mean_test_profit_factor`
  - `folds` or `n_folds` for `fold_count`
  - `mean_expectancy` for `mean_test_expectancy`
- Special handling:
  - OOS PF `null` + no-loss scenario is treated as high proxy PF.

## Validation Tests
- `tests/test_release_gate_schema.py`
- `tests/test_oos_gate_schema.py`

Run:

```bash
python -m pytest -q tests/test_release_gate_schema.py tests/test_oos_gate_schema.py
```
