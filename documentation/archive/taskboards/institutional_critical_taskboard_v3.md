# تسک‌بورد توسعه فیچرهای حیاتی موسسه‌ای (نسخه 3)

هدف: تکمیل فیچرهای حیاتی برای پایداری، کنترل ریسک عملیاتی، و هماهنگی بین لایه‌ها با کلیدهای کانفیگ و گزارش‌پذیری کامل.

## معیار تکمیل
- هر فیچر کلید فعال/غیرفعال داشته باشد.
- رفتار پیش‌فرض پروژه بدون فعال‌سازی دستی تغییر نکند.
- برای هر فیچر، شمارنده/دلیل قابل گزارش وجود داشته باشد.
- تست واحد و اسموک کوتاه پاس شود.

## ترک S — پایداری اجرا
- `I200-S001` ترمز ریسک روزانه/هفتگی (Auto Brake) — `DONE`
- `I200-S002` پایش انحراف اجرای واقعی نسبت به مدل بک‌تست (Execution Drift) — `DONE`
- `I200-S003` سخت‌گیری تطبیقی امتیاز سیگنال (Adaptive Strictness) — `DONE`

## ترک T — کیفیت تصمیم سیگنال
- `I200-T001` پروفایل سشن نمادمحور (Symbol Session Profile) — `DONE`
- `I200-T002` گزارش روزانه ریشه رد سیگنال‌ها (Reject Root-Cause Report) — `DONE`

## ترک U — استقرار امن
- `I200-U001` رول‌اوت امن Scoring V2 (Shadow → Production Guard) — `DONE`
- `I200-U002` گیت اجباری Promotion قبل از حالت Live — `DONE`

## ترک V — اعتبارسنجی بک‌تست
- `I200-V001` ارزیابی چندپنجره‌ای بک‌تست (Multi-Window Evaluator) — `DONE`

## خروجی‌های نهایی مورد انتظار
- کانفیگ‌های جدید در `config/config.yaml` و مدل `core/config_loader.py`
- ماژول‌های جدید در `core/` و `backtest/`
- تست‌های جدید در `tests/`
- گزارش تکمیل در `docs/institutional_critical_taskboard_v3.md` (همین فایل با وضعیت نهایی)

## وضعیت اجرا
- تست کامل: `210 passed`
- اسموک بک‌تست کوتاه: `backtest/output/I200_SMOKE_1D`
- خروجی ارزیابی چندپنجره‌ای: `backtest/output/I200MW_CHECK_multi_window_summary_20260224_152316.csv`

## فایل‌های کلیدی پیاده‌سازی
- `core/config_loader.py`
- `config/config.yaml`
- `signal_layers/time_filters.py`
- `signal_layers/signal_generator.py`
- `core/adaptive_strictness.py`
- `core/risk_brake.py`
- `core/execution_drift.py`
- `core/reject_report.py`
- `core/live_promotion_guard.py`
- `core/scoring_v2.py`
- `main.py`
- `backtest/run_backtest.py`
- `backtest/multi_window_evaluator.py`

## جزئیات پیاده‌سازی هر آیدی
- `I200-S001`:
  - کلیدها: `risk.daily_weekly_brake_enabled`, `risk.daily_loss_brake_pct`, `risk.weekly_loss_brake_pct`, `risk.risk_brake_mode`, `risk.risk_brake_cooldown_hours`
  - کد: `core/risk_brake.py`, اتصال در `main.py` (داخل `run_cycle`)
  - رفتار: در حالت `SHADOW_ONLY` ارسال سفارش واقعی را خشک می‌کند، در حالت `BLOCK_NEW` سفارش جدید را متوقف می‌کند.
- `I200-S002`:
  - کلیدها: `execution.execution_drift_*`
  - کد: `core/execution_drift.py`, اتصال در `main.py` بعد از پرشدن معامله
  - رفتار: اسلیپیج میانگین/نرخ سمت اشتباه را در پنجره گردشی می‌سنجد و در صورت فعال بودن، می‌تواند حالت را به سایه ببرد.
- `I200-S003`:
  - کلیدها: `strategy.adaptive_strictness_*` + `strategy.score_threshold_runtime_override`
  - کد: `core/adaptive_strictness.py`, اتصال در `main.py`، مصرف در `signal_layers/signal_generator.py`
  - رفتار: با نرخ پذیرش سیگنال، آستانه امتیاز را نرم بالا/پایین می‌کند (فقط وقتی فعال باشد).
- `I200-T001`:
  - کلیدها: `strategy.symbol_session_profile_enabled`, `strategy.symbol_session_profiles`
  - کد: `signal_layers/time_filters.py`, مصرف در `signal_layers/signal_generator.py`
  - رفتار: هر نماد می‌تواند سشن اختصاصی داشته باشد (مثلاً فقط لندن/نیویورک).
- `I200-T002`:
  - کلیدها: `execution.reject_report_enabled`, `execution.reject_report_flush_minutes`, `execution.reject_report_top_n`, `execution.reject_report_output_dir`
  - کد: `core/reject_report.py`, اتصال در `main.py`
  - خروجی: فایل روزانه `reject_report_YYYYMMDD.json` با دلایل غالب رد سیگنال.
- `I200-U001`:
  - کلیدها: `strategy.scoring_v2_rollout_*`
  - کد: `core/scoring_v2.py`, نمایش در `signal_layers/signal_generator.py` و `backtest/run_backtest.py`
  - رفتار: تا قبل از رسیدن به حداقل چرخه/کیفیت، تولید نسخه 2 را در حالت سایه نگه می‌دارد.
- `I200-U002`:
  - کلیدها: `execution.enforce_promotion_gate_for_live`, `execution.promotion_gate_*`
  - کد: `core/live_promotion_guard.py`, اتصال در `main.py` (شروع برنامه)
  - رفتار: اگر تصمیم ارتقا `NO_GO` باشد، بسته به تنظیم، برنامه را به سایه می‌برد یا غیرفعال می‌کند.
- `I200-V001`:
  - کلیدها: `backtest.multi_window_eval_*` (برای پروفایل ابزار)
  - کد: `backtest/multi_window_evaluator.py`
  - خروجی: فایل `*_multi_window_summary_*.csv` برای مقایسه پایداری چند بازه‌ای.
