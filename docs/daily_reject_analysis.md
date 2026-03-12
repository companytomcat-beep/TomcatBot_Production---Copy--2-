# Daily Reject Analysis (تحلیل روزانه رد سیگنال)

این ابزار از فایل‌های `reject_report_*.json` یک خلاصه قابل اقدام می‌سازد.

## ورودی
- `runtime/reports/reject_report_YYYYMMDD.json`

## خروجی
- `runtime/reports/reject_digest_latest.csv`
- `runtime/reports/reject_digest_latest.md`

## اجرا
```bash
python tools/daily_reject_digest.py --days 7
```

## کاربرد
- سریع مشخص می‌کند بزرگ‌ترین گلوگاه رد سیگنال چیست.
- برای برنامه‌ریزی مرحله بعدی بهینه‌سازی استفاده می‌شود.

