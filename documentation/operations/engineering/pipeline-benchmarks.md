# بنچمارک خط لوله (TASK-0284)

## اجرا

```bash
python tools/benchmark_pipeline.py --mode all --skip-mt5
```

### فقط live (یک `run_cycle`)

```bash
python tools/benchmark_pipeline.py --mode live --skip-mt5 --max-symbols 5
```

### فقط backtest smoke

```bash
python tools/benchmark_pipeline.py --mode backtest --backtest-days 7 --backtest-symbols USDJPY
```

## خروجی

JSON در `runtime/benchmarks/` (gitignore):

- `live_cycle_YYYYMMDD_HHMMSS.json`
- `backtest_smoke_YYYYMMDD_HHMMSS.json`

## معیارهای هدف (پلن معماری)

| حالت | هدف |
|------|-----|
| live `run_cycle` (۲۰ نماد) | ≥۳۰٪ کاهش `run_cycle_total` نسبت به baseline |
| backtest smoke | ≥۵۰٪ کاهش `backtest_total` نسبت به baseline |

قبل از هر بهینه‌سازی فاز ۳/۴، یک baseline ذخیره کنید و بعد از تغییرات همان دستور را تکرار کنید.

## پس از بازآرایی ۲۰۲۶-۰۶

- موتور بک‌تست به `backtest/engine/` تجزیه شد؛ `run_backtest.py` باریک‌تر است.
- زنده به `live/scan_pipeline.py` و `live/trade_lifecycle.py` منتقل شد.
- برای ثبت نتیجه پس از refactor، همان دستور `--mode all --skip-mt5` را اجرا و فایل JSON در `runtime/benchmarks/` نگه دارید.
- هدف کیفی: زمان `run_cycle_total` و `backtest_total` پایدار یا بهتر از baseline قبلی (بدون رگرسیون تست).
