# AVANDRA v9.1 Task Board

- [x] 1) ایجاد تسک‌بورد و تثبیت محدوده کار (بدون تغییر رفتار ترید)
- [x] 2) پیاده‌سازی مدل‌ها و قرارداد ورودی/خروجی
- [x] 3) پیاده‌سازی تبدیل زمان UTC/Tehran و سشن‌ها
- [x] 4) پیاده‌سازی اندیکاتورها (ATR14, SMA(vol,20), STD(delta,20))
- [x] 5) پیاده‌سازی Swing N=5 و طبقه‌بندی Premium/Discount/Equilibrium
- [x] 6) پیاده‌سازی Asia Liquidity Core (P15/P85) و Asia High/Low
- [x] 7) پیاده‌سازی Trap Engine (Sweep / Displacement / Delta Flip)
- [x] 8) پیاده‌سازی POI (OB/FVG + Priority)
- [x] 9) پیاده‌سازی امتیازدهی و تصمیم نهایی خروجی
- [x] 10) پیاده‌سازی Engine Orchestrator و Telemetry
- [x] 11) ادغام اختیاری با Feature Flag خاموش پیش‌فرض
- [x] 12) افزودن تنظیمات config + مدل config_loader
- [x] 13) افزودن تست‌های واحد
- [x] 14) افزودن Golden Fixture
- [x] 15) مستندسازی فارسی
- [x] 16) اجرای تست‌ها و ثبت گزارش نهایی

## وضعیت
- وضعیت کلی: تکمیل‌شده
- نکته: ماژول فقط در حالت اختیاری اجرا می‌شود و تا وقتی `avandra.enabled=false` است، هیچ اثری روی تصمیم معامله ندارد.
