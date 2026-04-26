- ID: TASK-0268
- Title: Write deep ITEE module documentation and confidence guide
- Status: done
- Priority: medium
- Dependencies: [TASK-0256, TASK-0258, TASK-0260]
- Created At: 2026-04-20 20:09:02
- Updated At: 2026-04-20 20:14:28

## Summary
- مستندسازی عمیق ماژول ITEE با زبان ساده اما فنی، شامل توضیح کد، مسیر محاسبات، منطق خروجی‌ها و درصد اعتماد پیشنهادی به هر خروجی.

## Context
- کاربر می‌خواهد بررسی چهار ماژول را دانه‌به‌دانه شروع کند و از ITEE آغاز شده است.
- خروجی مورد نیاز فقط توضیح شفاهی نیست؛ باید یک سند `md` کنار مستندات موجود پروژه ساخته شود.
- بخش اعتماد به خروجی‌ها باید تا حد امکان به شواهد کد و ممیزی‌های قبلی همین مخزن تکیه کند.

## Scope
- In scope:
- بررسی کامل مسیر ITEE از ورودی تا خروجی
- توضیح فایل‌های اصلی ITEE و نقش هر کدام
- مستندسازی محاسبات MID، VEFF، STEM، VRSD و MSE
- توضیح منطق ترکیب چندزمانه و پرچم‌ها
- ارائه جدول اعتماد پیشنهادی برای خروجی‌های مهم ITEE
- ساخت فایل مستند جدید کنار مستندات `strategy_review`
- به‌روزرسانی فهرست مستندات در صورت نیاز
- Out of scope:
- تغییر منطق معاملاتی ITEE
- بازطراحی ماژول
- مستندسازی عمیق سایر ماژول‌ها در این تسک

## Constraints
- منطق کد ITEE نباید تغییر کند مگر خطای قطعی در خود مستندسازی کشف شود.
- هر درصد اعتماد باید صریحاً به‌عنوان «پیشنهادی/تقریبی» یا «اندازه‌گیری‌شده در نمونه مرجع» برچسب‌گذاری شود.

## Assumptions
- مسیر مناسب برای سند جدید، پوشه `documentation/strategy_review` است.
- درصدهای اعتماد باید بیشتر از جنس اعتماد تحلیلی-عملیاتی باشند، نه ادعای آماری قطعی روی همه بازارها.

## Done Criteria
- [x] سند عمیق ITEE ساخته شده باشد.
- [x] مسیر کد و محاسبات ماژول با زبان ساده توضیح داده شده باشد.
- [x] جدول اعتماد خروجی‌ها به‌صورت شفاف داخل سند آمده باشد.
- [x] فهرست مستندات در صورت نیاز به‌روزرسانی شده باشد.
- [x] گزارش نهایی داخل همین تسک ثبت شده باشد.

## Validation
- Required checks:
- خواندن فایل‌های اصلی `core/itee/*`
- خواندن آزمون‌های `ITEE`
- اتکا به ممیزی‌های قبلی `TASK-0256`, `TASK-0258`, `TASK-0260`
- اجرای آزمون‌های مرتبط ITEE پس از اتمام مستند
- Before/after comparison required: no
- If yes, compare:
- Tests or commands to run:
- `python -m pytest tests/test_itee_alignment.py tests/test_itee_indicators.py tests/test_itee_mid_veff_stem_vrsd_mse.py tests/test_itee_mtf_bias.py tests/test_itee_pivots_structure.py tests/test_itee_golden_fixture.py -q`
- Behavior that must remain unchanged:
- کد و تنظیمات ITEE

## Expected Output / Changed Files
- Files expected to change:
- task_manager/index.md
- این فایل تسک
- documentation/strategy_review/README.md
- Files expected to be created:
- یک سند جدید عمیق برای ITEE در `documentation/strategy_review`
- Files that must remain unchanged:
- core/itee/*
- config/config.yaml

## Risks / Regression Watch
- Possible failure modes:
- اشتباه‌گرفتن «اعتماد مهندسی» با «دقت آماری بازار»
- اغراق در درصد اعتماد بدون پشتوانه کافی
- Sensitive logic that needs extra review:
- direction_side
- combined_bias
- trend_exhaustion_score
- Rollback or containment note:
- چون تغییر منطقی نداریم، در صورت مشکل فقط سند یا فهرست مستندات بازگردانی می‌شود

## Execution Notes
- Suggested implementation path:
- اول خواندن کد و ممیزی‌های قبلی، بعد نوشتن سند، بعد اجرای آزمون‌های مرتبط
- Code areas to inspect first:
- core/itee/engine.py
- core/itee/mtf.py
- core/itee/alignment.py
- core/itee/pivots.py
- core/itee/indicators.py
- tests/test_itee_*
- Important references:
- task_manager/done/TASK-0256-find-direction-inversion-root-cause-in-itee-and-avandra-2026-03-28_11-18-00.md
- task_manager/done/TASK-0258-measure-itee-direction-accuracy-on-logical-windows-2026-03-28_12-06-16.md
- task_manager/done/TASK-0260-calibrate-itee-direction-against-raw-usdjpy-windows-2026-03-29_08-18-01.md

## Handoff Notes
- این تسک برای ساخت مستند عمیق ITEE ثبت شده است.

## Final Report
- Outcome summary:
- یک سند عمیق و مستقل برای ماژول `ITEE` کنار مستندات راهبرد پروژه ساخته شد که ورودی، خروجی، پاک‌سازی داده، اندیکاتورها، ساختار بازار، پنج موتور پایه، منطق چندزمانه، پرچم‌ها و جدول اعتماد خروجی‌ها را پوشش می‌دهد.

- Main findings:
- `ITEE` در نسخه فعلی بیشتر یک موتور «فهم زمینه و اجازه جهت» است تا موتور «ورود نهایی».
- مهم‌ترین خروجی عملیاتی فعلی آن `direction_side` است، نه صرفاً `combined_bias`.
- شواهد قبلی پروژه نشان می‌دهند که قبل از کالیبراسیون، مالکیت جهت در ITEE ضعیف بوده، اما در `TASK-0260` روی 20 پنجره خام مرجع USDJPY بهبود جدی پیدا کرده است.
- در سند جدید، درصدهای اعتماد به‌صورت «اعتماد پیشنهادی به خروجی ماژول» ارائه شدند، نه «احتمال برد معامله».
- نتیجه نهایی سند این است که:
- اعتماد کلی ITEE به‌عنوان موتور فهم زمینه و جهت حدود 70٪ است
- اعتماد به آن به‌عنوان موتور ورود نهایی حدود 45٪ تا 50٪ است و نباید از آن انتظار بیشتر داشت

- Validation result:
- کدهای اصلی `core/itee/*` و آزمون‌های ITEE خوانده و تحلیل شدند.
- ممیزی‌های قبلی `TASK-0256`, `TASK-0258`, `TASK-0260` در بخش اعتماد و دقت استفاده شدند.
- فرمان زیر اجرا شد و پاس شد:
- `python -m pytest tests/test_itee_alignment.py tests/test_itee_indicators.py tests/test_itee_mid_veff_stem_vrsd_mse.py tests/test_itee_mtf_bias.py tests/test_itee_pivots_structure.py tests/test_itee_golden_fixture.py -q`
- نتیجه: `35 passed`

- Changed files:
- `documentation/strategy_review/15-itee-deep-dive.md`
- `documentation/strategy_review/README.md`
- `task_manager/index.md`
- `task_manager/done/TASK-0268-write-deep-itee-module-documentation-and-confidence-guide-2026-04-20_20-09-02.md`

- Follow-up or blocker:
- گام بعدی طبیعی این است که همین سبک پرونده عمیق برای `AVANDRA` هم نوشته شود تا مرز مسئولیت این دو ماژول کنار هم کاملاً شفاف شود.
