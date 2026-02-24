# چک‌لیست رگرسیون لایه‌ای TomcatBot

## L1 — تنظیمات و استارتاپ
- [ ] کانفیگ با `core/config_loader.py` بدون خطا لود می‌شود.
- [ ] کلیدهای جدید سوییچ مقدار پیش‌فرض درست دارند.
- [ ] startup/shutdown بدون خطای بحرانی انجام می‌شود.

## L2 — داده
- [ ] MTF fetch برای trend/confirm/entry کامل است.
- [ ] عدم lookahead در attach trend/confirm برقرار است.
- [ ] داده fresh و volume fallback درست ثبت می‌شود.
- [ ] حالت incremental و tick feed بدون نشت حافظه کار می‌کند.

## L3 — سیگنال
- [ ] BUY/SELL هر دو مسیر عملیاتی سالم دارند.
- [ ] فیلتر زمان/خبر/MTF طبق سوییچ‌ها عمل می‌کند.
- [ ] سویپ، ساختار، نقدینگی و FVG با reason code واضح رد/قبول می‌شوند.
- [ ] Scoring V2 در حالت خاموش تاثیری بر execution ندارد.

## L4 — گیت‌های قبل اجرا
- [ ] dedup/invalidation مطابق config.
- [ ] regime gate / portfolio risk gate reason-coded.
- [ ] spread gate per-symbol نرمال‌سازی شده.
- [ ] RR quality guard درست اعمال می‌شود.

## L5 — اجرا و مدیریت معامله
- [ ] بعد از fill، entry بر مبنای price_open canonical می‌شود.
- [ ] post-fill validation برای side درست عمل می‌کند.
- [ ] BE / trailing / time management رفتاری و reason-coded سالم دارند.

## L6 — بک‌تست
- [ ] گزارش کامل تولید می‌شود.
- [ ] collision_report و sensitivity به‌درستی تولید می‌شوند.
- [ ] scoring_v2.csv و monitoring.csv معتبر هستند.
- [ ] repeatability روی دیتای یکسان قابل قبول است.

## L7 — داشبورد
- [ ] APIهای overview/config/control/backtest/history سالم.
- [ ] live log stream بدون قطع ناگهانی.
- [ ] کنترل live/shadow از UI اعمال می‌شود.
- [ ] تاریخچه و گزارش‌ها اعداد خالی ندارند.

## Gate نهایی Pass
- [ ] `pytest -q` سبز
- [ ] smoke backtest سبز
- [ ] هیچ خطای بحرانی تکراری در لاگ
- [ ] تصمیم Go/No-Go ثبت‌شده

