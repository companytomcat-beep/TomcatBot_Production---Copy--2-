# سخت‌گیرسازی مدیریت خطا در مسیرهای داغ

## هدف
- حذف `silent swallow` در مسیرهای پرمصرف.
- حفظ رفتار معاملاتی بدون تغییر.
- قابل‌ردیابی شدن خطاها با شمارنده و کانتکست.

## تغییرات اصلی

1. `main.py`
- `main.py:408` تابع `_safe_float` فقط `TypeError/ValueError` می‌گیرد.
- `main.py:415` تا `main.py:471` در توابع:
  - `_bump_post_fill_stat`
  - `_bump_portfolio_risk_reject`
  - `_bump_regime_gate_reject`
  - `_bump_rr_quality_reject`
- به‌جای `pass`، خطا با `record_exception(...)` ثبت می‌شود (همراه با `reason_code`/`symbol`/`key`).

2. `core/strategy_blueprint/runtime_bridge.py`
- `runtime_bridge.py:13` افزودن `record_exception`.
- `runtime_bridge.py:228` در `_frame_to_bundle_candles`، خطاهای ردیفی خاموش نیستند و با `row_index` ثبت می‌شوند.
- `runtime_bridge.py:707`, `runtime_bridge.py:736`, `runtime_bridge.py:771`, `runtime_bridge.py:801`:
  - خطاهای اجرای ماژول‌های `ITEE/AVANDRA/GHOST/WALL` به شمارنده سراسری متصل شدند.
- `runtime_bridge.py:844` در `generate_blueprint_signals`:
  - خطای orchestrator علاوه بر لاگ، در `exceptions_caught_count` و `exceptions_by_location` ثبت می‌شود.
- چندین تبدیل عددی از `except Exception` به `TypeError/ValueError` محدود شد تا catch بی‌دلیل کاهش یابد.

## تست‌ها
- فایل جدید: `tests/test_exception_hygiene_runtime.py`
  - اثبات ثبت خطای runner در `runtime_bridge`.
  - اثبات عدم silent swallow در `_bump_post_fill_stat`.

## اعتبارسنجی
- اجرای تست کامل:
  - `python -m pytest -q`
  - نتیجه: `337 passed`
- اسموک بک‌تست:
  - `python backtest/run_backtest.py --days 1 --symbols EURUSD,GBPUSD,USDJPY --run-id task0114_exception_hygiene_smoke_20260312 --log-level WARNING`
  - خروجی: اجرا کامل شد، فایل گزارش تولید شد.

## نتیجه
- خطاهای recoverable در مسیرهای داغ دیگر بی‌صدا نادیده گرفته نمی‌شوند.
- شمارنده‌های exception قابل اتکاتر شدند.
- منطق سیگنال/اجرا/ریسک تغییر نکرد.
