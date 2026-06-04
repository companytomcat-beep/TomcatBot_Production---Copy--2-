# کاتالوگ کامل فیچرهای TomcatBot (بر مبنای کد)

## 1) مسیر اجرای واقعی ربات (Workflow واقعی)

این مسیر از کدهای اصلی استخراج شده است:

1. **راه‌اندازی و بارگذاری تنظیمات**
   - فایل: `main.py`
   - ماژول تنظیمات: `core/config_loader.py`
   - اتصال: `core/mt5_connector.py`, `core/mt5_manager.py`

2. **دریافت داده (تک‌تایم/چند‌تایم)**
   - فایل: `core/mtf_utils.py`
   - تابع کلیدی: `load_symbol_mtf_data(...)`
  - قرارداد تایم‌فریم همیشه از `trend_tf` / `confirm_tf` / `entry_tf` خوانده می‌شود:
     - روند: `trend_tf`
     - تایید: `confirm_tf` (در صورت فعال بودن)
     - ورود: `entry_tf`
   - اگر خاموش باشد: رفتار تک‌تایم‌فریم حفظ می‌شود.

3. **ساخت سیگنال (blueprint v2)**
   - ورودی: `core/strategy_blueprint/runtime_bridge.py` → `generate_runtime_signals`
   - موتور: `core/strategy_blueprint/fusion_runtime.py` → `generate_blueprint_signals_v2`
   - ترتیب عملیاتی فعلی:
     - باندل داده چندتایم‌فریم (`data_bundle.py`)
     - ماژول‌ها: ITEE، Avandra، Wall Hunter، Ghost SL
     - آداپتور + فیوژن (`adapters.py`, `fusion.py`)
     - گیت‌های MTF در `core/mtf_utils.py` (سوینگ / سویپ نقدینگی از `market_structure`, `liquidity_*`)
     - فیلتر خبر: `core/news_filter/` در `live/scan_pipeline.py` قبل از `generate_runtime_signals` (در بک‌تست داخل `backtest/engine/bar_loop.py`؛ پیش‌فرض config ممکن است خاموش باشد)

4. **گیت‌های قبل از اجرا**
   - MTF trend gate: `core/mtf_utils.py::filter_signals_by_trend`
   - dedup/invalidation: `core/signal_dedup.py`
   - regime gate: `core/regime_gate.py`
   - portfolio risk gate: `core/portfolio_risk.py`
   - order levels validation: `core/order_validation.py`
   - position sizing: `core/position_sizing.py`

5. **ارسال سفارش و مدیریت پس از پرشدن**
   - اسکن و اجرا: `live/scan_pipeline.py` (فراخوانی از `main.py`)
   - re-anchor روی `price_open`: `reanchor_levels_to_fill(...)`
   - صحت SL/TP بعد از fill: `validate_levels_relative_to_fill(...)`

6. **مدیریت معامله باز**
   - فایل: `execution_layer/trade_guardian.py`
   - قابلیت‌ها: BE، trailing، time management
   - ماژول کمکی زمانی: `execution_layer/time_management.py`

7. **گزارش‌گیری**
   - بک‌تست: `backtest/run_backtest.py` + `backtest/engine/reporting.py`
   - گزارش‌ها: `backtest_report.json`, `symbol_performance.csv`, `management_events.csv`, `scoring_v2.csv`, `collision_report.csv`, ...
   - داشبورد: `dashboard/app.py`, `dashboard/services.py`

---

## 2) فیچرها به تفکیک لایه

## 2.1) لایه اتصال و هسته
- اتصال امن MT5 با retry/backoff.
- تشخیص نوع حساب و گارد ایمنی.
- shutdown نرم و ایمن.
- کنترل Runtime (روشن/خاموش + حالت `live`/`shadow`).
- مدیریت state پایدار (SQLite + lock/retry).

## 2.2) لایه داده
- دریافت MTF و هم‌ترازسازی causal.
- محاسبه bar-count مورد نیاز برای تحلیل ساختاری.
- fresh-data check.
- جایگزینی حجم در دیتای ناقص.
- حالت incremental برای کندل بسته + کش.
- tick feed قابل فعال/غیرفعال.

## 2.3) لایه تحلیل/سیگنال
- ساختار بازار (swing + BOS/CHOCH).
- نقدینگی (EQH/EQL + inducement).
- سویپ نقدینگی (دوطرفه).
- FVG detection/ranking.
- ساخت سیگنال BUY/SELL.
- گیت‌های محلی: ساختار/اسکور/بازتوانی BUY.
- امتیازدهی زمینه (DXY + regime + وزن‌دهی).
- Scoring V2: کیفیت + اطمینان + رتبه نهایی.
- Selection V2 + Stability + Production switch (shadow/fallback/kill-switch).

## 2.4) لایه اجرا/ریسک
- اعتبارسنجی سطح SL/TP با reason code.
- اعتبارسنجی اسپرد نرمال‌شده (points/pips + per-symbol).
- محاسبه حجم با reason code.
- سیاست min volume (`REJECT` یا `ROUND_UP_WITH_CAP`).
- گارد ریسک پرتفوی/همبستگی/ارزی.
- re-anchor بعد از fill روی قیمت واقعی.

## 2.5) مدیریت پوزیشن
- Break-even و trailing با تنظیمات کامل.
- time management هوشمند (بدون time-only close در حالت پیش‌فرض).
- مدیریت رویدادها با reason code.

## 2.6) بک‌تست و اعتبارسنجی
- بک‌تست روی دیتای واقعی MT5.
- مدل اجرایی نزدیک به واقعیت (bid/ask, spread-aware stop, gap exit).
- collision logging (برخورد همزمان SL/TP در یک کندل).
- collision sensitivity analysis (what-if).
- parameter sweep برای آستانه‌های Scoring V2.

## 2.7) داشبورد
- مانیتورینگ سلامت لایه‌ها.
- کنترل live/shadow/enable.
- لاگ زنده.
- اجرای بک‌تست از UI + نمایش گزارش‌ها.
- تاریخچه معاملات MT5.
- چندزبانگی FA/EN + تم روشن/تاریک.
- فرم تنظیمات + ویرایش YAML.

---

## 3) قابلیت سوییچ (ON/OFF) فیچرها

### 3.1) سوییچ‌های موجود قبلی (نمونه)
- `strategy.confirm_tf_enabled`
- `strategy.trend_tf`
- `strategy.confirm_tf`
- `strategy.entry_tf`
- `strategy.sell_signals_enabled`
- `strategy.signal_dedup_enabled`
- `strategy.setup_invalidation_enabled`
- `strategy.news_filter_enabled`
- `strategy.regime_gate_enabled`
- `strategy.rr_quality_guard_enabled`
- `execution.time_mgmt_enabled`
- `execution.tick_feed_enabled`
- `strategy.scoring_v2_*`

### 3.2) سوییچ‌های اضافه‌شده در این مرحله
- `strategy.time_filter_enabled`
- `strategy.volume_confirmation_scoring_enabled`
- `strategy.displacement_scoring_enabled`
- `strategy.divergence_scoring_enabled`
- `strategy.inducement_scoring_enabled`
- `strategy.fvg_confluence_enabled`
- `strategy.context_scoring_enabled`
- `strategy.sweep_freshness_enforced`

هدف این سوییچ‌ها:
- کنترل دقیق‌تر سخت‌گیری لایه سیگنال
- تست A/B بدون تغییر کد
- رفع «ناهماهنگی ناشی از انباشت گیت‌ها»

---

## 4) وضعیت فعال‌سازی فعلی

براساس `config/config.yaml`:
- کل سوییچ‌های بولی: `64`
- فعال: `47`
- غیرفعال: `17`
- نسبت فعال: `73.44%`

گزارش عددی کامل:
- `documentation/archive/historical-reports/feature_activation_report.md`

---

## 5) نقاط ناهماهنگی اصلی که ناپایداری می‌سازند

1. **انباشت گیت‌ها**: چندین گیت سخت‌گیر پشت سر هم (MTF + امتیاز + dedup + invalidation + regime + spread + risk).
2. **گلوگاه سویپ**: حجم بالای رد با `NO_SWEEP_AFTER_FORMATION` و `STALE_SWEEP_CANDIDATE`.
3. **فشار روی نرخ اجرا**: نسبت سیگنال به اجرای سفارش در بسیاری از ران‌ها پایین.
4. **پروفایل جهت‌گیری**: وقتی جهت محدود می‌شود (مثل `SELL_ONLY`)، ظرفیت فرصت بازار کم می‌شود.
5. **عدم یکسان‌سازی پروفایل بین بک‌تست/لایو**: باعث اختلاف رفتار واقعی و آزمایشی می‌شود.

---

## 6) جمع‌بندی

- از نظر «تعداد فیچر»، ربات غنی است.
- از نظر «هماهنگی فیچرها با هم»، نیاز به بازنگری سیستماتیک دارد.
- تمرکز اصلی از اینجا به بعد باید روی:
  - کاهش تداخل گیت‌ها
  - کالیبراسیون سخت‌گیری
  - همسان‌سازی پروفایل اجرا بین حالت‌ها
  - پایش عددی لایه‌به‌لایه باشد.
