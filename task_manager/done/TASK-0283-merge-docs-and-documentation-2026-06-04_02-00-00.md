# Task Record

- ID: TASK-0283
- Title: ادغام docs و documentation در درخت واحد طبقه‌بندی‌شده
- Status: done
- Priority: medium
- Dependencies: [TASK-0282]
- Created At: 2026-06-04 02:00:00
- Updated At: 2026-06-04 02:30:00

## Summary
- ادغام پوشه‌های `docs/` و `documentation/` در یک درخت `documentation/` با زیرپوشه‌های strategy، operations، modules، project، archive.

## Context
- دو پوشه مستندات موازی باعث سردرگمی مسیرها و لینک‌های شکسته می‌شد.
- درخواست کاربر: یک پوشه documentation تمیز با نام‌گذاری منظم.

## Scope
- In scope: git mv، READMEهای شاخص، ریدایرکت `docs/README.md`، به‌روز `PROJECT_MAP.md`، ارجاعات تسک‌های باز.
- Out of scope: بازنویسی عمیق محتوای strategy (مثلاً جدول ماژول v1 در 11-module-output).

## Done Criteria
- [x] همه فایل‌های عملیاتی از `docs/` منتقل شدند.
- [x] `strategy_review` → `documentation/strategy`.
- [x] README شاخص در هر بخش.
- [x] pytest سبز (355 passed).
- [x] ارجاعات TASK-0270/0271 به مسیر جدید.

## Validation
- `python -m pytest tests -q` → 355 passed

## Outputs / Changed Files
- `documentation/` (ساختار جدید + READMEها)
- `docs/README.md` (ریدایرکت)
- `PROJECT_MAP.md`
- `task_manager/todo/TASK-0270-*.md`, `TASK-0271-*.md`
- حذف `Untitled 1.md`

## Final Report

### ساختار نهایی
```
documentation/
├── README.md                 # شاخص اصلی
├── strategy/                 # راهنمای راهبرد (قبلاً strategy_review)
├── operations/
│   ├── gates/
│   ├── runbooks/
│   ├── baselines/
│   ├── protocols/
│   ├── config/
│   ├── dashboard/
│   └── engineering/
├── modules/                  # specهای ماژول
├── project/                  # known-bugs، timeline، cleanup-inventory، feature-catalog
└── archive/
    ├── legacy/
    ├── historical-reports/
    ├── taskboards/
    └── phase-reports/
```

### نگاشت مهم
| قبل | بعد |
|-----|-----|
| `docs/*.md` (عملیاتی) | `documentation/operations/**` |
| `docs/archive/*` | `documentation/archive/**` |
| `documentation/strategy_review/` | `documentation/strategy/` |
| `docs/CLEANUP_INVENTORY.md` | `documentation/project/cleanup-inventory.md` |
| `KNOWN_BUGS.md` | `documentation/project/known-bugs.md` |

### یافته‌ها
- هیچ import پایتونی به `docs/` یا `strategy_review` ندارد.
- لینک‌های تاریخی داخل `task_manager/done/` عمداً دست نخورده (آرشیو تسک).
- `docs/` فقط `README.md` ریدایرکت باقی مانده.

### گام بعدی (اختیاری)
- کامیت git با پیام `docs: merge docs/ into unified documentation/ tree`
- به‌روز TASK-0243 برای مسیر خروجی `documentation/strategy/`
- به‌روز عمیق `documentation/strategy/11-module-output-usage-table.md` و `14-project-diagrams.md` برای مسیر fusion v2
