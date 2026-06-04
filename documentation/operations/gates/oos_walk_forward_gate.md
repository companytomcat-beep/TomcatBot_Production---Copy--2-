# OOS / Walk-Forward Gate

این دروازه بررسی می‌کند که کیفیت داده‌ی «خارج از نمونه» و «پنجره‌ای» قبل از انتشار قابل قبول باشد.

## فایل‌ها
- تنظیمات: `config/profiles/oos_gate.yaml`
- ابزار: `tools/check_oos_walk_forward.py`

## اجرا
```bash
python tools/check_oos_walk_forward.py --report backtest/output/<RUN_ID>/backtest_report.json
```

## خروجی
- کد خروج `0`: پاس
- کد خروج `2`: رد

## نکته
- معیارها عمداً سخت‌گیر هستند تا از ادغام تغییرات ناپایدار جلوگیری شود.

