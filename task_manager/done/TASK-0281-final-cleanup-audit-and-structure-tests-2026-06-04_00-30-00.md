# TASK-0281 — ممیزی پاک‌سازی نهایی و تست‌های ساختاری

- ID: TASK-0281
- Title: Final cleanup inventory, structural audit, hygiene tests
- Status: done
- Priority: high
- Dependencies: [TASK-0280]
- Created At: 2026-06-04 00:30:00
- Updated At: 2026-06-04 00:30:00

## Summary
اسکن کل پروژه برای فایل/پوشه اضافی، باگ ساختاری، و تست‌های محافظتی.

## Done Criteria
- [x] گزارش `docs/CLEANUP_INVENTORY.md`
- [x] `tests/test_project_structure_hygiene.py`
- [x] strip UTF-8 BOM از 26 فایل (`core/` + `tests/` + `backtest/`)
- [x] pytest کامل سبز (**365 passed**)
- [x] گزارش نهایی در همین فایل

## گزارش نهایی
- `docs/CLEANUP_INVENTORY.md` — نقشه مرحله ۴ (حذف / آرشیو / ignore)
- `tests/test_project_structure_hygiene.py` — 8 تست ساختاری
- باگ یافت‌شده: BOM در منابع `core`؛ فیلتر خبر در `main` وصل نیست؛ `economic_calendar` / `risk_manager` فقط تست
