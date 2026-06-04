# TASK-0279 — حذف blueprint v1 و ماندن فقط v2

- ID: TASK-0279
- Title: حذف استراتژی blueprint نسخه ۱ و یکپارچه‌سازی مسیر v2
- Status: done
- Priority: critical
- Dependencies: [TASK-0278]
- Created At: 2026-06-03 22:53:41
- Updated At: 2026-06-03 22:53:41

## Summary
حذف کامل موتور و تست‌های blueprint v1، نازک‌سازی `runtime_bridge` به مسیر v2، پیش‌فرض `v2_active` در پیکربندی، و آرشیو ابزار/پروفایل shadow مقایسه v1 با v2.

## Context
کاربر خواست فقط استراتژی نسخه ۲ بماند و هر اثر v1 (کد، کانفیگ، تست) پاک شود تا کد و پیکربندی شلوغ نباشد.

## Done Criteria
- [x] ماژول‌های v1 حذف شدند
- [x] `generate_runtime_signals` فقط v2 را صدا می‌زند
- [x] `config.yaml` و `config_loader` روی `v2_active` هستند
- [x] pytest سبز است
- [x] مستندات نقشه پروژه به‌روز شد

## Validation
- `python -m pytest tests -q` → **359 passed**

## گزارش نهایی

### خلاصه
مسیر تولید از این پس فقط `core.strategy_blueprint_v2` است. `runtime_bridge` نازک شده و `engine_version`های `v1` و `v2_shadow` به `v2_active` نگاشت می‌شوند (با هشدار لاگ).

### حذف‌شده‌ها
- `core/strategy_blueprint/orchestrator.py`
- `core/strategy_blueprint/conflict_rules.py`
- `core/strategy_blueprint/state_machine.py`
- تست‌های v1: `test_strategy_blueprint_runtime_bridge.py`, `test_blueprint_orchestrator_stubbed.py`, `test_blueprint_conflict_rules.py`, `test_blueprint_state_machine.py`
- `tests/test_blueprint_v2_shadow_gap_audit_tool.py`

### اضافه / تغییر اصلی
- `core/strategy_blueprint/data_bundle.py` — کمک‌تابع‌های باندل داده + کش تایم‌فریم
- `core/strategy_blueprint/runtime_bridge.py` — ورودی v2-only (~۱۲۰ خط)
- `config/config.yaml` → `engine_version: v2_active`
- `core/config_loader.py` → پیش‌فرض `v2_active`
- آرشیو: `config/archive/profiles/blueprint_v2_shadow_smoke.yaml`, `tools/archive/blueprint_v2_shadow_gap_audit.py`
- به‌روزرسانی انتظارات `scenario_pack` برای منبع TP فعلی fusion (استخر استخر نقدینگی وال)
- رفع import دایره‌ای: حذف `generate_runtime_signals` از `core/strategy_blueprint/__init__.py`

### فایل‌های تغییرکرده (نمونه)
`core/strategy_blueprint/*`, `core/strategy_blueprint_v2/runtime.py`, `core/strategy_blueprint_v2/scenario_pack.py`, `config/config.yaml`, `config/README.md`, `PROJECT_MAP.md`, `documentation/strategy_review/README.md`, `tests/test_strategy_blueprint_v2_runtime_shadow.py`, `tests/test_exception_hygiene_runtime.py`

### گام بعدی (خارج از این تسک)
- ادغام نام پکیج `strategy_blueprint_v2` در `strategy_blueprint` (اختیاری)
- به‌روزرسانی عمیق `documentation/strategy_review/03-*.md` برای حذف ارجاع orchestrator v1
- سطح ۳: بررسی `signal_layers` / `analytic_layers` در صورت نیاز کاربر
