# TASK-0285 — تکمیل باقی‌مانده پلن معماری

- ID: TASK-0285
- Title: complete architecture plan remainder
- Status: done
- Priority: high
- Dependencies: [TASK-0284]
- Created At: 2026-06-04 21:10:00
- Updated At: 2026-06-04 21:10:00

## Summary
گزارش بک‌تست به reporting منتقل شد، باگ‌های رگرسیون زنده/بک‌تست رفع شد، مستندات و نقشه پروژه به‌روز شد.

## انجام‌شده
- `backtest/engine/reporting.py` — build_report، temporal validation، audit summary
- `backtest/run_backtest.py` ~۱۲۷۰ خط (راه‌اندازی + خروجی)
- رفع `env.env` در runtime_config
- رفع `S._risk_brake_state` / drift در scan_pipeline
- به‌روز: strategy 11/14، feature-catalog، PROJECT_MAP، pipeline-benchmarks

## عمداً باز (اولویت پایین)
- `live/execution_pipeline.py` جدا — منطق اجرا هنوز در scan_pipeline
- تفکیک dashboard/services

## گزارش نهایی
362 تست سبز. پلن فنی ~۹۵٪؛ اختیاری execution_pipeline/dashboard برای آینده.
