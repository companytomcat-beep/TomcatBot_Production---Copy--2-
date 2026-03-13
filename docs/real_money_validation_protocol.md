# پروتکل اعتبارسنجی آماری برای آماده‌سازی پول واقعی

## هدف
- حذف تصمیم‌گیری سلیقه‌ای.
- ساخت یک روند تکرارپذیر که در هر اجرا خروجی `GO/NO_GO` بدهد.

## بازه‌های اجباری
- ۷ روز
- ۱۴ روز
- ۳۰ روز

برای هر بازه:
- یک اجرای baseline
- یک اجرای candidate
- سپس ارزیابی با دو گیت:
  - `release gate`
  - `OOS/WF gate`

## ابزار اجرا
- فایل: `tools/run_validation_pack.py`

نمونه اجرا:

```bash
python tools/run_validation_pack.py \
  --baseline-config config/profiles/blueprint_tune_control.yaml \
  --candidate-config config/profiles/blueprint_tune_scalein2_profit.yaml \
  --symbols EURUSD,GBPUSD,USDJPY \
  --windows 7,14,30 \
  --run-prefix validation_pack_blueprint_v1 \
  --update-readiness
```

## خروجی‌ها
- CSV خلاصه:
  - `runtime/reports/<run_prefix>_summary.csv`
- JSON تصمیم:
  - `runtime/reports/<run_prefix>_decision.json`
- گزارش متنی:
  - `runtime/reports/<run_prefix>_report.md`

## منطق تصمیم GO/NO_GO
تصمیم نهایی فقط وقتی `GO` می‌شود که:
1. candidate در تمام بازه‌ها `release gate` را پاس کند.
2. candidate در تمام بازه‌ها `OOS/WF gate` را پاس کند.
3. میانگین `PF` candidate نسبت به baseline افت نامجاز نداشته باشد.
4. میانگین `drawdown` candidate بدتر از نسبت مجاز نباشد.
5. تعداد معاملات candidate کمتر از کف مجاز نسبت به baseline نباشد.

این نسبت‌ها پارامتریک هستند:
- `--min-pf-ratio`
- `--max-drawdown-ratio`
- `--min-trade-ratio`

## نسخه‌بندی گیت‌ها
- `config/profiles/release_gate.yaml` (نسخه 2)
- `config/profiles/oos_gate.yaml` (نسخه 2)

هر تغییر در آستانه‌ها باید با افزایش نسخه و ثبت تاریخ انجام شود.

## تعریف Done برای این پروتکل
- اجرای کامل ۷/۱۴/۳۰ روز بدون خطا.
- تولید هر سه خروجی (`csv/json/md`).
- تصمیم `GO/NO_GO` پایدار و قابل بازتولید.
- گزارش تفاوت baseline vs candidate در هر بازه موجود باشد.
