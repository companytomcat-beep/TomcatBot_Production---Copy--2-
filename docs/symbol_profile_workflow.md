# Symbol Profile Workflow (جریان پروفایل نماد)

هدف این جریان، جدا کردن تنظیمات هر نماد است تا همه نمادها با یک نسخه تنظیم مشترک مجبور به رفتار یکسان نشوند.

## خروجی‌ها
- قالب دستی:
  - `config/profiles/symbol_profile_template.yaml`
- پیشنهاد خودکار از نتیجه بک‌تست:
  - `tools/suggest_symbol_profiles.py`
  - خروجی پیش‌فرض: `config/profiles/symbol_profiles_suggested.yaml`

## اجرای پیشنهاد خودکار
```bash
python tools/suggest_symbol_profiles.py --input backtest/output/<RUN_ID>/symbol_performance.csv
```

## نحوه استفاده
1. خروجی پیشنهادی را بررسی کن.
2. برای نمادهای کم‌معامله یا زیان‌ده، ریسک و سخت‌گیری را محافظه‌کارانه نگه دار.
3. برای نمادهای پایدار، ریسک را تدریجی افزایش بده.
4. سپس فقط کلید `strategy.symbol_profiles` را به کانفیگ اصلی منتقل کن.

## اصل مهم
- این ابزار فقط پیشنهاد می‌دهد و تغییر خودکار روی کانفیگ اجرا نمی‌کند.

