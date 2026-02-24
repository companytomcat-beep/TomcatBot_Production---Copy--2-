# برنامه مهاجرت امن پروفایل‌ها (Strict / Balanced / Aggressive)

## مسیر فایل‌ها
- `config/profiles/institutional/institutional_strict.yaml`
- `config/profiles/institutional/institutional_balanced.yaml`
- `config/profiles/institutional/institutional_aggressive.yaml`

## سیاست استفاده
- `Strict`: برای کنترل ریسک و تایید چندلایه، وقتی پایداری مهم‌تر از تعداد معامله است.
- `Balanced`: پروفایل پیش‌فرض پیشنهادی برای دمو لایو و پایش واقعی.
- `Aggressive`: فقط برای آزمایش و کشف ظرفیت استراتژی، نه اجرای مالی واقعی.

## پلن مهاجرت مرحله‌ای

1. **گام 1: Shadow روی Balanced**
   - `scoring_v2_shadow_mode=true`
   - `scoring_v2_production_enabled=false`
   - مدت پایش: حداقل 3 روز بازار

2. **گام 2: Production روی Balanced**
   - `scoring_v2_production_enabled=true`
   - `scoring_v2_shadow_mode=false`
   - مدت پایش: حداقل 1 هفته

3. **گام 3: ارتقا/کاهش**
   - اگر `PF` پایدار و `DD` کنترل‌شده بود: تست `Strict`
   - اگر نرخ معامله ناکافی بود: تست محدود `Aggressive` (فقط بک‌تست/فوروارد دمو)

## معیار عبور هر مرحله
- حداقل تعداد معامله معنی‌دار (نماد-وابسته)
- `execution_rate` قابل قبول
- کاهش rejectهای غالب
- نبود خطای بحرانی در لاگ (exception های تکراری)

## Rollback فوری

در هر نشانه بی‌ثباتی:
1. بازگشت به `institutional_balanced.yaml`
2. فعال‌سازی `shadow_mode`
3. غیرفعال‌سازی هر سوییچی که در آخرین تغییر روشن شده

## نکته عملیاتی مهم
- تغییر همزمان چند سوییچ بزرگ انجام نشود.
- هر batch تغییر باید:
  - تست کامل بگذراند
  - یک smoke run مشخص داشته باشد
  - خروجی گزارش قبل/بعد ثبت شود

