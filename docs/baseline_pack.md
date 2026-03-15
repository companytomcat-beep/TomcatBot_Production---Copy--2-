# Baseline Pack (مبنای ثابت مقایسه)

این سند «خط مبنا»ی ثابت برای ارزیابی هر تغییر را تعریف می‌کند.

## فایل مرجع
- `config/profiles/baseline_pack.yaml`
- `config/profiles/war_window_pack.yaml`

## هدف
- همه تغییرات فقط زمانی قابل قبول هستند که روی پنجره‌های ثابت تعریف‌شده
  بدتر نشوند یا بهبود داشته باشند.

## پنجره‌ها
- `recent_7d`
- `recent_30d`
- `recent_90d`
- پنجره‌های ثابت جنگ در `war_window_pack.yaml` نگهداری می‌شوند.

## نمادها
- لیست ۱۵ نماد داخل پروفایل ذخیره شده است و باید ثابت بماند مگر با تصمیم صریح.

## نحوه تولید فرمان اجرا
```bash
python tools/render_baseline_commands.py
python tools/render_baseline_commands.py --profile config/profiles/war_window_pack.yaml
```

## قانون استفاده
- قبل از شروع هر دور بهینه‌سازی، خروجی همین baseline ثبت شود.
- بعد از تغییر، همان پنجره‌ها دوباره اجرا و مقایسه شود.
- بدون مقایسه baseline، تغییر نباید به حالت اصلی پروژه ادغام شود.
