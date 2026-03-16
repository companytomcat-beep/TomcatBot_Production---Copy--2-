# ماتریس قرارداد کانفیگ و اولویت فلگ‌ها

## هدف
این سند برای جلوگیری از حالت‌های مبهم در اجرا نوشته شده است. منطق «کدام فلگ واقعا اثر می‌گذارد» و «چه ترکیب‌هایی هشدار می‌دهند» در یک جا ثبت شده است.

## کلیدهای فعال‌سازی اصلی

| حوزه | کلید | نقش |
|---|---|---|
| استراتژی اصلی | `strategy_blueprint.enabled` | اگر `true` باشد، مسیر اصلی سیگنال از بلوپرینت می‌آید. |
| ماژول‌های بلوپرینت | `modules.*.enabled` | فقط وقتی اثر دارند که بلوپرینت فعال باشد. |
| پارامترهای ماژول | `itee.*` / `avandra.*` / `ghost_sl.*` / `wall_hunter.*` | فقط بسته پارامتر هستند و فعال‌سازی‌شان از `modules.*.enabled` می‌آید. |
| قرارداد تایم‌فریم | `strategy.trend_tf` / `strategy.confirm_tf` / `strategy.entry_tf` | تعریف بازه‌های موثر روند، تایید و ورود. |
| تایید تایم میانی | `strategy.confirm_tf_enabled` | روشن یا خاموش کردن بازه تایید میانی در قرارداد فعلی. |
| فروش | `strategy.sell_signals_enabled` | فعال‌سازی سمت فروش؛ مستقل از MTF. |
| جهت کلی | `strategy.direction_mode` | محدودکننده نهایی جهت (`BOTH/BUY_ONLY/SELL_ONLY/NONE`). |
| امتیازدهی V2 | `strategy.scoring_v2_selection_enabled` | دروازه اصلی V2. |
| تولیدی V2 | `strategy.scoring_v2_production_enabled` | فقط در صورت فعال بودن Selection معنا دارد. |
| سایه V2 | `strategy.scoring_v2_shadow_mode` | اگر روشن باشد، اجرای واقعی V2 را تحت‌الشعاع قرار می‌دهد. |
| خبر | `strategy.news_filter_enabled` | روشن/خاموش فیلتر خبر. |
| حالت خطای خبر | `strategy.news_filter_fail_mode` | فقط وقتی فیلتر خبر روشن است معنا دارد. |

## قوانین اولویت (Precedence)

1. **بلوپرینت خاموش + فلگ ماژول‌های بلوپرینت روشن**
کد هشدار: `BLUEPRINT_MODULES_IGNORED_WHEN_BLUEPRINT_DISABLED`

2. **وجود فلگ فعال‌سازی قدیمی داخل بخش پارامتر ماژول**
کد هشدار: `LEGACY_MODULE_ENABLE_FLAGS_IGNORED`

3. **Production V2 روشن + Selection V2 خاموش**
کد هشدار: `SCORING_V2_PRODUCTION_IGNORED_WHEN_SELECTION_DISABLED`

4. **Production V2 روشن + Shadow V2 روشن**
کد هشدار: `SCORING_V2_SHADOW_OVERRIDES_PRODUCTION_EXECUTION`

5. **فیلتر خبر خاموش + Fail Mode روی BLOCK**
کد هشدار: `NEWS_FAIL_MODE_IGNORED_WHEN_FILTER_DISABLED`

6. **فروش روشن + جهت فقط خرید**
کد هشدار: `SELL_ENABLED_BUT_DIRECTION_MODE_BUY_ONLY`

7. **فروش خاموش + جهت فقط فروش**
کد هشدار: `SELL_ONLY_DIRECTION_WITH_SELL_DISABLED`

## خروجی لاگ شروع
در شروع برنامه، خلاصه قرارداد کانفیگ با پیشوند زیر چاپ می‌شود:

`[CONFIG-CONTRACT] ...`

این بلوک شامل این موارد است:
- حالت استراتژی و تایم‌فریم‌ها
- وضعیت V2
- ماژول‌های موثر واقعی
- گیت‌های اصلی
- لیست هشدارهای فعال

## چیت‌شیت امن برای اپراتور

### سوئیچ امن به حالت سایه
1. `strategy.scoring_v2_selection_enabled: true`
2. `strategy.scoring_v2_shadow_mode: true`
3. `strategy.scoring_v2_production_enabled: false`

### سوئیچ امن به حالت تولیدی V2
1. `strategy.scoring_v2_selection_enabled: true`
2. `strategy.scoring_v2_shadow_mode: false`
3. `strategy.scoring_v2_production_enabled: true`
4. وضعیت `warnings` در لاگ شروع را چک کن (نباید هشدار بحرانی داشته باشد).

### پاک‌سازی امن قرارداد
1. فعال‌سازی ماژول را فقط در `modules.*.enabled` نگه دار.
2. از گذاشتن `enabled` داخل `itee`/`avandra`/`ghost_sl`/`wall_hunter` خودداری کن.
3. اگر هشداری در `warnings` با کد `LEGACY_MODULE_ENABLE_FLAGS_IGNORED` دیدی، آن پرچم قدیمی را از کانفیگ حذف کن.
