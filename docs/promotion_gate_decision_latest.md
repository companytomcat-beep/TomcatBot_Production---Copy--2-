# Promotion Gate Decision (Latest)

## Source Run
- Run ID: `D401_forward_proxy_14d`
- Report: `backtest/output/D401_forward_proxy_14d/backtest_report.json`
- Trades: `backtest/output/D401_forward_proxy_14d/backtest_trades.csv`
- Gate output: `backtest/output/D401_forward_proxy_14d/promotion_gate.json`

## Decision
- `NO_GO`

## Criteria Outcome
- Profit factor: `0.3040` vs required `>= 1.30` -> FAIL
- Positive weeks ratio: `0.00` vs required `>= 0.60` -> FAIL
- Max drawdown pct: `0.4063` vs required `<= 10.0` -> PASS
- Total trades: `5` vs required `>= 80` -> FAIL

## Conclusion
Current strategy/runtime configuration does not pass release gate for real-account deployment.

