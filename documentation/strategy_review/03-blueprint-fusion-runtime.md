# 03) لایه مرکزی تصمیم: بلوپرینت v2 (فیوژن)

## این لایه چرا قلب پروژه است؟
مسیر فعال تولید فقط از **blueprint v2** می‌گذرد. نسخه ۱ (ارکستریتور، قواعد تضاد، ماشین حالت) حذف شده است.

## اجزای اصلی کد

| فایل | نقش |
|------|-----|
| `core/strategy_blueprint/runtime_bridge.py` | ورودی زنده و بک‌تست؛ صدا زدن v2 |
| `core/strategy_blueprint/fusion_runtime.py` | اجرای ماژول‌ها و ساخت سیگنال |
| `core/strategy_blueprint/fusion.py` | منطق فیوژن (ادغام خروجی‌ها) |
| `core/strategy_blueprint/adapters.py` | تبدیل خروجی خام به قرارداد فیوژن |
| `core/strategy_blueprint/fusion_contracts.py` | `FusionSetup`, `FusionContext`, … |
| `core/strategy_blueprint/data_bundle.py` | بسته داده چند تایم‌فریم |
| `core/strategy_blueprint/market_structure.py` | سوینگ و ساختار (برای گیت MTF) |
| `core/strategy_blueprint/liquidity_levels.py` | سطوح برابر نقدینگی |
| `core/strategy_blueprint/liquidity_sweep.py` | تشخیص سویپ نقدینگی |

## ترتیب اجرا (خلاصه)
1. `runtime_bridge.generate_runtime_signals` داده را می‌گیرد.
2. `fusion_runtime.generate_blueprint_signals_v2` باندل داده می‌سازد.
3. ماژول‌ها اجرا می‌شوند: `ITEE` → `AVANDRA` → در صورت نیاز `Wall Hunter` و `Ghost SL`.
4. `adapters` خروجی‌ها را نرمال می‌کند.
5. `fusion.fuse_context` وضعیت نهایی (`EXECUTE_READY`, `NO_TRADE`, …) را تعیین می‌کند.
6. در صورت پذیرش، سیگنال `BLUEPRINT_V2` ساخته و به لایه اجرا می‌رود.

## پیکربندی
- `config/config.yaml` → `strategy_blueprint.engine_version: v2_active`
- مقادیر قدیمی `v1` و `v2_shadow` به `v2_active` نگاشت می‌شوند.

## تغییر امن در این لایه
- آستانه‌های فیوژن در `fusion.py` و پروفایل‌های `config/profiles/blueprint_v2_*`
- آداپترها وقتی شکل خروجی یک ماژول عوض شود

## تغییر پرریسک
- قرارداد `FusionSetup` و فیلدهای سیگنال خروجی
- ترتیب اجرای ماژول‌ها در `fusion_runtime.py`

## سند قدیمی
فایل `03-blueprint-orchestrator-and-state-machine.md` به مسیر v1 اشاره می‌کرد؛ برای مطالعه تاریخی نگه داشته می‌شود، اما مسیر فعال همان این سند است.
