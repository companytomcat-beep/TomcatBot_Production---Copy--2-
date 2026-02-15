# Backtest

Real-data MT5 backtest runner:

```bash
python backtest/run_backtest.py --months 3 --timeframe H4
```

Optional:

```bash
python backtest/run_backtest.py --months 3 --timeframe H4 --symbols "XAUUSD,EURUSD,BTCUSD"
python backtest/run_backtest.py --months 3 --timeframe H4 --initial-balance 10000
```

Outputs are generated under:

- `backtest/output/<run_id>/backtest_report.json`
- `backtest/output/<run_id>/backtest_trades.csv`
- `backtest/output/<run_id>/equity_curve.csv`
- `backtest/output/<run_id>/symbol_performance.csv`
- `backtest/output/<run_id>/management_events.csv`
