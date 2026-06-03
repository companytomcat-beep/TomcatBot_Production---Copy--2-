# TASK-0275

- ID: TASK-0275
- Title: سطح ۰ تمیزکاری دیسک (خروجی بک‌تست، لاگ، venv، کش)
- Status: done
- Priority: high
- Dependencies: []
- Created At: 2026-06-03 12:00:00
- Updated At: 2026-06-03 12:10:00

## Summary
- حذف امن موارد سطح ۰ روی شاخه cursor.

## Done Criteria
- [x] backtest/output پاک شد و پوشه خالی دوباره ساخته شد
- [x] logs، venv، .pytest_cache، .tmp.driveupload حذف شدند
- [x] درخت‌های __pycache__ حذف شدند
- [x] گزارش قبل/بعد ثبت شد

## Final Report
- Outcome summary: ~۱.۴۹ گیگابایت آزاد شد؛ حجم پروژه از ~۱.۵۲ گیگ به ~۰.۰۳ گیگ (اندازه‌گیری اول) / ~۳۳ مگ (اندازه‌گیری بعدی با پوشه‌های خالی).
- Main findings: ۹۵٪ حجم از backtest/output، logs، venv بود؛ هیچ فایل tracked در git حذف نشد.
- Validation result: `git status` فقط فایل تسک جدید را نشان داد؛ backtest/output و logs در gitignore.
- Changed files: فقط task_manager (این تسک).
- Follow-up: برای pytest نیاز به `python -m venv venv` و `pip install -r requirements.txt`؛ بک‌تست جدید خروجی تازه می‌سازد.
