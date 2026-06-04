# Strategy Blueprint (نسخه اسکلت ارکستریتور)

## هدف Blueprint
هدف این لایه، یکپارچه‌سازی خروجی ۴ ماژول تحلیل در یک خروجی واحد و قطعی است:
- ITEE
- AVANDRA v9.1
- Ghost SL Finder
- Wall Hunter

در این فاز فقط «قراردادها + قوانین + ارکستریتور اسکلت» ساخته شده و هیچ رفتار ترید فعلی تغییر نکرده است.

## قرارداد ورودی
ورودی ارکستریتور یک `DataBundle` است:
- `asset`
- `timeframes` (مانند `D1/H4/H1/M15`)
- `meta` شامل:
  - `tick_size`
  - `pip_size`
  - `timezone=UTC`
  - `exclude_last_unclosed=True`
  - `expected_tf_seconds`
- `entry_price` (اختیاری)

## اعتبارسنجی داده
قبل از اجرای ماژول‌ها:
1. آخرین کندل (کندل بسته‌نشده) حذف می‌شود اگر `exclude_last_unclosed=True`.
2. ترتیب زمانی هر تایم‌فریم باید صعودی و Strict باشد.
3. Gap در پنجره تحلیل بررسی می‌شود (بر اساس `expected_tf_seconds`).

## قرارداد خروجی
خروجی نهایی `UnifiedSetup` است:
- `state`
- `side`
- `entry / entry_zone`
- `sl / tp(3)`
- `rr`
- `size_factor`
- `modules` (خروجی خام ماژول‌ها)
- `vetoes`
- `reasons`

## نقش هر ماژول در ارکستریتور
- ITEE: وضعیت ساختار/رژیم و پرچم‌های choppy/data error
- AVANDRA: سمت، امتیاز، وضعیت ستاپ، ناحیه ورود، TP
- Ghost SL: SL و ریسک در معرض
- Wall Hunter: استخرها/POI/اهداف

> در این مرحله خود ماژول‌ها پیاده‌سازی نشده‌اند و ارکستریتور با stub/DI کار می‌کند.

## قوانین تضاد و وتو
### Hard Veto
- هر `data_error`
- `itee.choppy == True`
- `avandra.status == NO-TRADE`

### Soft Rules
- رژیم نامطمئن (`50<=tes<=70`) => `size_factor *= 0.5`
- امتیاز `avandra` بین `70..89` => `size_factor *= 0.5`
- وضعیت `CONDITIONAL` => `mtf_conflict=True` و `size_factor *= 0.5`
- اگر `ghost.risk_pct > 2`:
  - حالت محافظه‌کار => وتوی کامل
  - حالت تهاجمی => `size_factor *= 0.5`

اگر `size_factor < min_size_factor` => `NO_TRADE`

## ماشین حالت
حالات:
- `OBSERVATION`
- `SETUP_DETECTED`
- `ARMED`
- `EXECUTE_READY`
- `NO_TRADE`
- `IN_TRADE` (placeholder)
- `COOLDOWN` (placeholder)

منطق پایه:
1. وتوی سخت => `NO_TRADE`
2. اگر امتیاز AVANDRA کمتر از 70 => `OBSERVATION`
3. در غیر اینصورت `SETUP_DETECTED`
4. اگر ITEE وتو نکند => `ARMED`
5. اگر `ARMED` و SL حاضر باشد و ریسک OK/کاهش‌یافته باشد => `EXECUTE_READY`

## ترتیب اجرای ارکستریتور
1. Validate + حذف کندل باز
2. اگر `strategy_blueprint.enabled=false` => خروجی `None`
3. اجرای ITEE (یا Neutral)
4. اجرای AVANDRA (یا Neutral)
5. اجرای Wall Hunter فقط اگر `avandra.score>=70`
6. اجرای Ghost SL فقط اگر `avandra.score>=70`
7. اعمال conflict rules + ساخت `UnifiedSetup`
8. در Shadow Mode: dump JSON + log summary

## فعال‌سازی Feature Flags
کلیدهای جدید:
- `strategy_blueprint.*`
- `modules.itee.*`
- `modules.avandra.*`
- `modules.ghost_sl.*`
- `modules.wall_hunter.*`

پیش‌فرض همه خاموش است تا رفتار فعلی ربات تغییر نکند.

## معیار Done این فاز
- قراردادها، اعتبارسنجی، state machine، conflict rules و orchestrator اسکلت تکمیل شده باشد.
- تست‌های واحد مربوطه پاس شوند.
- هیچ اتصال به مسیر اجرای واقعی سفارش اضافه نشده باشد.

## دستور اجرای تست
```bash
python -m pytest -q
```
