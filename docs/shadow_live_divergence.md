# Shadow vs Live Divergence

این ابزار اختلاف شاخص‌های کلیدی بین حالت سایه‌ای و حالت واقعی را استخراج می‌کند.

## ابزار
- `tools/compare_shadow_live_reports.py`

## اجرا
```bash
python tools/compare_shadow_live_reports.py \
  --shadow-report backtest/output/<SHADOW_RUN>/backtest_report.json \
  --live-report backtest/output/<LIVE_RUN>/backtest_report.json
```

## خروجی
- `runtime/reports/shadow_live_divergence.csv`
- `runtime/reports/shadow_live_divergence.json`

## شاخص‌های مقایسه‌شده
- profit_factor
- win_rate_pct
- total_trades
- net_profit
- max_drawdown_pct
- expectancy

