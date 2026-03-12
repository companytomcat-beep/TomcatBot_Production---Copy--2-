# Release Gate (دروازه انتشار)

این ابزار قبل از ادغام تغییرات، گزارش بک‌تست را با حداقل معیارهای کیفیت مقایسه می‌کند.

## فایل‌ها
- تنظیمات: `config/profiles/release_gate.yaml`
- ابزار: `tools/release_gate_check.py`

## معیارهای پایه
- حداقل `profit_factor`
- حداقل `win_rate_pct`
- حداقل `total_trades`
- حداکثر `max_drawdown_pct`
- حداقل `expectancy`

## اجرا
```bash
python tools/release_gate_check.py --report backtest/output/<RUN_ID>/backtest_report.json
```

## کد خروج
- `0`: پاس
- `2`: رد

## مقایسه با baseline (اختیاری)
در فایل تنظیمات می‌توان `baseline_compare.enabled` را `true` کرد و گزارش baseline داد:
```bash
python tools/release_gate_check.py \
  --report backtest/output/<RUN_ID>/backtest_report.json \
  --baseline-report backtest/output/<BASELINE_RUN>/backtest_report.json
```

