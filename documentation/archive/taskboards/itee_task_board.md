# تسک‌بورد پیاده‌سازی ITEE

## قوانین اجرا
- [x] بررسی ساختار ریپو، الگوی کانفیگ، لاگ و تست انجام شد.
- [x] ایجاد تسک‌بورد قبل از شروع پیاده‌سازی انجام شد.
- [x] ماژول `ITEE` کاملاً Pure بماند (بدون MT5/شبکه).
- [x] کندل جاری/باز از همه محاسبات حذف شود.
- [x] رفتار معاملاتی فعلی تغییر نکند (فقط فلگ اختیاری و پیش‌فرض خاموش).

## فاز 1: قرارداد داده و مدل‌ها
- [x] ایجاد پکیج `core/itee/`
- [x] پیاده‌سازی `models.py`:
  - [x] `Candle`
  - [x] `TFResult`
  - [x] `ITEEResult`
  - [x] `flags` و خروجی JSON

## فاز 2: هم‌ترازی و اعتبار داده
- [x] پیاده‌سازی `alignment.py`:
  - [x] نرمال‌سازی UTC
  - [x] حذف کندل آخر (در حالت پیش‌فرض)
  - [x] پرکردن گپ‌های کوچک (<3)
  - [x] خطا برای گپ بزرگ (>3)
  - [x] هم‌ترازی بالا به پایین D1/H4/H1
- [x] تست `tests/test_itee_alignment.py`

## فاز 3: اندیکاتورها
- [x] پیاده‌سازی `indicators.py`:
  - [x] `EMA20`
  - [x] `ATR14` با `True Range`
  - [x] `SMA50(close)`
  - [x] `SMA(ATR14,50)`
  - [x] `SMA/STD(volume,20)`
- [x] تست `tests/test_itee_indicators.py`

## فاز 4: پیوت و ساختار
- [x] پیاده‌سازی `pivots.py`:
  - [x] فرکتال N=2 (major)
  - [x] فرکتال N=1 (minor)
  - [x] BOS/CHoCH با Close-only
- [x] تست `tests/test_itee_pivots_structure.py`

## فاز 5: موتورهای امتیاز
- [x] پیاده‌سازی `engines_mid.py`
- [x] پیاده‌سازی `engines_veff.py`
- [x] پیاده‌سازی `engines_stem.py`
- [x] پیاده‌سازی `engines_vrsd.py`
- [x] پیاده‌سازی `engines_mse.py` (state machine قطعی)
- [x] تست `tests/test_itee_mid_veff_stem_vrsd_mse.py`

## فاز 6: برچسب تایم‌فریم و بایاس چندتایم‌فریم
- [x] پیاده‌سازی `mtf.py`:
  - [x] برچسب `UP/DOWN/RANGE`
  - [x] ترکیب بایاس D1+H4
  - [x] گیت H1 برای Pullback
- [x] تست `tests/test_itee_mtf_bias.py`

## فاز 7: ارکستریتور ITEE
- [x] پیاده‌سازی `engine.py` با تابع `analyze_itee(d1,h4,h1,...)`
- [x] پیاده‌سازی `telemetry.py` برای dump JSON + summary
- [x] تکمیل `__init__.py`

## فاز 8: تست طلایی
- [x] پیاده‌سازی `tests/test_itee_golden_fixture.py`
- [x] کنترل مقادیر کلیدی (با تلورانس شناور):
  - [x] `MID ≈ 60`
  - [x] `VEFF ≈ 95/100`
  - [x] `STEM ≈ 28`
  - [x] `VRSD ≈ 22`
  - [x] `MSE = 100`
  - [x] `TES ≈ 60.2`

## فاز 9: کانفیگ و اتصال اختیاری (OFF by default)
- [x] افزودن کلیدهای `itee.*` به `config/config.yaml`
- [x] افزودن کلیدهای `itee.*` به فایل بکاپ کانفیگ موجود
- [x] افزودن مدل در `core/config_loader.py`
- [x] اتصال در لایو/درای/بک‌تست فقط هنگام `itee.enabled=true`
- [x] تضمین عدم تغییر تصمیم معامله

## فاز 10: مستندات
- [x] ایجاد `docs/itee_spec.md` به فارسی:
  - [x] فرمول‌ها
  - [x] آستانه‌ها
  - [x] state machine
  - [x] تعریف Done
  - [x] دستور اجرای تست

## فاز 11: اعتبارسنجی نهایی
- [x] اجرای تست‌های ITEE
- [x] اجرای `python -m pytest -q` کامل
- [x] گزارش نهایی فایل‌های تغییرکرده + دستورات اجرا
