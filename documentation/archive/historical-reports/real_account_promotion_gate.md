# Real Account Promotion Gate

## Purpose
Provide a deterministic `GO / NO_GO` decision before moving from demo/forward validation to real account.

## Inputs
- Backtest report JSON: `backtest_report.json`
- Optional trade ledger CSV: `backtest_trades.csv`

## Criteria (default)
- Profit factor >= `1.30`
- Positive weeks ratio >= `0.60`
- Max drawdown pct <= `10.0`
- Total trades >= `80`

## Command
```bash
python tools/promotion_gate_report.py \
  --report backtest/output/<run_id>/backtest_report.json \
  --trades backtest/output/<run_id>/backtest_trades.csv \
  --output backtest/output/<run_id>/promotion_gate.json
```

## Output
- JSON with:
  - final decision (`GO` or `NO_GO`)
  - criterion-level pass/fail details
  - computed metrics summary

## Notes
- This gate does not change trading behavior.
- It is an operational control for release decisions.

