# TASK-0282 — مرحله ۴ پاک‌سازی

- ID: TASK-0282
- Status: done
- Priority: high
- Dependencies: [TASK-0281]

## Summary
اجرای چهار پیشنهاد: gitignore، مستندات fusion، آرشیو ماژول‌های مرده، تکمیل حذف لایه‌های legacy از git.

## گزارش نهایی
- `.gitignore`: `.obsidian/`, `runtime/*` + `runtime/README.md`
- آرشیو: `core/archive/economic_calendar.py`, `execution_layer/archive/risk_manager.py`, `tools/archive/debug_*.py`
- حذف: `utils/logger_setup.py`, تست‌های news/risk_manager، API خبر از `data_engine`
- مستندات: strategy_review، feature_catalog، برچسب تاریخی v1
- حذف از git: `signal_layers/`, `analytic_layers/` (باقی‌مانده از merge)
- **355 passed**
