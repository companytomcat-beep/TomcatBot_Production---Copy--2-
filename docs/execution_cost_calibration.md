# کالیبراسیون هزینه اجرای بک‌تست

## هدف
این سند برای `TASK-0117` ساخته شده تا هزینه‌های اجرای واقعی (اسپرد، اسلیپیج، کمیسیون، سوآپ) را به بک‌تست نزدیک کند و خوش‌بینی کاذب عملکرد را کم کند.

## پروفایل‌های هزینه
- بدون هزینه: `config/profiles/cost_model_zero.yaml`
- هزینه کالیبره‌شده: `config/profiles/cost_model_calibrated_fx_xau.yaml`

### جزئیات پروفایل کالیبره‌شده
- اسپرد پیش‌فرض: `18` پوینت
- اسپرد طلا (`XAUUSD`): `35` پوینت
- کمیسیون پیش‌فرض هر لات هر سمت: `3.5`
- کمیسیون طلا هر لات هر سمت: `4.5`
- اسلیپیج پیش‌فرض: `4` پوینت
- اسلیپیج طلا: `8` پوینت
- سوآپ خرید/فروش پیش‌فرض: `2.0 / 1.0`
- سوآپ خرید/فروش طلا: `6.0 / 5.0`

## نحوه اجرا
```bash
python backtest/run_backtest.py --days 7 --symbols EURUSD,GBPUSD,USDJPY,XAUUSD --config-path config/profiles/cost_model_zero.yaml --run-id task0117_cost_zero_7d --log-level WARNING
python backtest/run_backtest.py --days 7 --symbols EURUSD,GBPUSD,USDJPY,XAUUSD --config-path config/profiles/cost_model_calibrated_fx_xau.yaml --run-id task0117_cost_calibrated_7d --log-level WARNING
```

## خروجی مقایسه
مسیر گزارش‌ها:
- `backtest/output/task0117_cost_zero_7d/backtest_report.json`
- `backtest/output/task0117_cost_calibrated_7d/backtest_report.json`

## نتیجه واقعی (ران ۷ روزه)
ران‌ها:
- `task0117_cost_zero_7d`
- `task0117_cost_calibrated_7d`

خروجی عددی تجمیع‌شده:
- `runtime/reports/task0117_cost_delta_7d.csv`

خلاصه تغییرات (`calibrated - zero`):
- `profit_factor`: `-0.2872`
- `expectancy`: `-1.7617`
- `net_profit`: `-25.5514`
- `max_drawdown_pct`: `+0.4504`
- `total_costs`: `+24.3893`
  - `total_commission`: `+13.2300`
  - `total_slippage`: `+11.1593`
  - `total_swap`: `+0.0000`

## برداشت
- بک‌تست بدون هزینه، برآورد خوش‌بینانه می‌دهد.
- بعد از اعمال هزینه واقع‌گرایانه، کیفیت واقعی افت معنی‌دار نشان می‌دهد.
- از این مرحله به بعد، ارزیابی ارتقا باید فقط با پروفایل هزینه کالیبره انجام شود.
