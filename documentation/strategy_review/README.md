# مرور عمیق راهبرد ربات

این پوشه برای فهم کامل راهبرد فعلی ربات ساخته شده است؛ نه فقط برای دیدن نام فایل‌ها، بلکه برای این که بتوانی منطق تصمیم‌گیری ربات را مثل یک نقشه ذهنی درک کنی.

نکته خیلی مهم:
- این گزارش‌ها بر اساس کد و پیکربندی فعال فعلی نوشته شده‌اند.
- بعضی مستندات قدیمی پروژه مثل `documentation/STRATEGY_GUIDE.md` و `documentation/BOT_ARCHITECTURE.md` با مسیر فعال امروز یکسان نیستند.
- در این پوشه، اولویت با «کد فعلی» و `config/config.yaml` است، نه با مستندات قدیمی.

## هدف این گزارش‌ها
- بفهمی ربات دقیقاً چه کاری انجام می‌دهد.
- بفهمی هر بخش چه ورودی و چه خروجی دارد.
- بفهمی اگر یک روز خواستی چیزی را اصلاح کنی، از کجا باید شروع کنی.
- بتوانی بین «تغییر امن» و «تغییر خطرناک» فرق بگذاری.
- به مرور برای آماده‌سازی ربات برای سرمایه واقعی، دانش خودت را ساختاری بالا ببری.

## ترتیب پیشنهادی مطالعه
1. `00-active-config-map.md`
2. `01-overview-and-current-strategy.md`
3. `02-data-timeframes-and-flow.md`
4. `03-blueprint-fusion-runtime.md` (مسیر فعال؛ سند قدیمی orchestrator فقط تاریخی)
5. `04-itee-and-avandra.md`
6. `05-ghost-and-wall-hunter.md`
7. `06-filters-risk-execution-and-trade-management.md`
8. `07-live-vs-backtest.md`
9. `08-learning-roadmap-and-editing-guide.md`
10. `09-glossary.md`
11. `11-module-output-usage-table.md`
12. `12-backtest-evaluation-framework.md`
13. `13-debugging-checklist.md`
14. `14-project-diagrams.md`
15. `10-strengths-weaknesses-and-overall-assessment.md`

## پرونده‌های عمیق ماژولی
- `15-itee-deep-dive.md`
- `16-avandra-deep-dive.md`
- `17-ghost-sl-deep-dive.md`
- `18-wall-hunter-deep-dive.md`

## خلاصه یک‌خطی راهبرد فعلی
ربات ابتدا چند تایم‌فریم را می‌گیرد، بعد با چند موتور تحلیلی تصمیم می‌سازد، بعد با فیلترهای ریسک و کیفیت آن را کنترل می‌کند، بعد سفارش می‌فرستد، و بعد از باز شدن معامله آن را مدیریت می‌کند.

## نقشه خیلی خلاصه مسیر تصمیم
1. داده چند تایم‌فریم گرفته می‌شود.
2. بسته داده (باندل داده) ساخته می‌شود.
3. `ITEE` وضعیت روند و خستگی و بی‌نظمی بازار را می‌سنجد.
4. `AVANDRA` تله نقدینگی، امتیاز ستاپ و ناحیه ورود را می‌سازد.
5. `Wall Hunter` نقشه نقدینگی و اهداف سطح بالا را می‌دهد.
6. `Ghost SL` حد ضرر مناسب را پیدا می‌کند.
7. `core/strategy_blueprint/fusion.py` خروجی ماژول‌ها را یکی می‌کند.
8. `core/strategy_blueprint/runtime_bridge.py` مسیر v2 را صدا می‌زند و خروجی را به سیگنال اجرایی تبدیل می‌کند.
9. فیلترهای ریسک، کیفیت نسبت سود به زیان، اسپرد و سبد معاملاتی اعمال می‌شوند.
10. اگر همه چیز خوب باشد، معامله باز می‌شود.
11. بعد از باز شدن، مدیریت معامله فعال می‌شود: سر‌به‌سر، حد ضرر دنباله‌دار، برداشت بخشی از سود و مدیریت زمانی.

## پرونده‌های اصلی کد که باید بشناسی
- `config/config.yaml`
- `main.py`
- `core/mtf_utils.py`
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint/data_bundle.py`
- `core/strategy_blueprint/fusion_runtime.py`
- `core/strategy_blueprint/fusion.py`
- `core/strategy_blueprint/fusion_contracts.py`
- `core/order_validation.py`
- `core/position_sizing.py`
- `core/portfolio_risk.py`
- `core/regime_gate.py`
- `execution_layer/trade_guardian.py`
- `execution_layer/time_management.py`
- `backtest/run_backtest.py`

## روش درست استفاده از این پوشه
- اول فقط تصویر کلی را بگیر.
- بعد هر بار فقط یک پرونده را بخوان.
- هم‌زمان کد همان بخش را باز کن.
- بعد با زبان خودت برای خودت توضیح بده که آن بخش چه می‌کند.
- اگر جایی نفهمیدی، آن بخش باید به یک تسک یا یک پرسش جدا تبدیل شود.

## مهم‌ترین نکته آموزشی
برای مسلط شدن به این پروژه لازم نیست از روز اول همه اصطلاحات ترید را بلد باشی.
اگر این سه چیز را بفهمی، بقیه آرام‌آرام قابل فهم می‌شود:
- ربات داده را از کجا می‌گیرد
- ربات تصمیم را در چه مراحلی می‌سازد
- ربات کجاها تصمیم را رد می‌کند
