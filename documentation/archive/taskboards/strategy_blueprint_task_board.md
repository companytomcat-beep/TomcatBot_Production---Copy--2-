# تسک‌بورد (Strategy Blueprint Orchestrator)

## قوانین اجرا
- [x] بررسی ساختار ریپو انجام شد.
- [x] این تسک‌بورد قبل از کدنویسی ساخته شد.
- [x] عدم تغییر رفتار فعلی ترید (فقط اسکلت Blueprint).
- [x] همه Feature Flagها پیش‌فرض خاموش.

## فاز 1: قراردادهای مشترک
- [x] ساخت پکیج `core/strategy_blueprint/`
- [x] پیاده‌سازی `contracts.py` (Candle/DataBundle/Module stubs/UnifiedSetup)
- [x] افزودن `to_json()` برای خروجی یکپارچه
- [x] تست‌ها: `tests/test_blueprint_contracts.py`

## فاز 2: اعتبارسنجی داده
- [x] پیاده‌سازی `validation.py`
- [x] حذف کندل باز (آخرین کندل) در صورت فعال بودن پرچم
- [x] بررسی ترتیب زمانی و Gap بر اساس TF
- [x] تست‌ها: `tests/test_blueprint_validation.py`

## فاز 3: قوانین تضاد
- [x] پیاده‌سازی `conflict_rules.py`
- [x] Hard veto / Soft veto / `size_factor`
- [x] محاسبه RR با گارد تقسیم بر صفر
- [x] تست‌ها: `tests/test_blueprint_conflict_rules.py`

## فاز 4: ماشین حالت
- [x] پیاده‌سازی `state_machine.py`
- [x] حالات: `OBSERVATION/SETUP_DETECTED/ARMED/EXECUTE_READY/NO_TRADE/IN_TRADE/COOLDOWN`
- [x] تست‌ها: `tests/test_blueprint_state_machine.py`

## فاز 5: ارکستریتور + تله‌متری
- [x] پیاده‌سازی `orchestrator.py` با dependency injection
- [x] ترتیب اجرا و gating ماژول‌ها طبق Blueprint
- [x] پیاده‌سازی `telemetry.py` (dump JSON + summary)
- [x] تست‌ها: `tests/test_blueprint_orchestrator_stubbed.py`

## فاز 6: کانفیگ و مستندات
- [x] افزودن کلیدهای `strategy_blueprint` و `modules` در `config/config.yaml`
- [x] افزودن همان کلیدها در نسخه بکاپ کانفیگ (نزدیک‌ترین فایل بکاپ موجود)
- [x] مستند فارسی: `docs/strategy_blueprint.md`

## فاز 7: اعتبارسنجی نهایی
- [x] اجرای `python -m pytest -q`
- [x] گزارش فایل‌های تغییر کرده + نتیجه تست
