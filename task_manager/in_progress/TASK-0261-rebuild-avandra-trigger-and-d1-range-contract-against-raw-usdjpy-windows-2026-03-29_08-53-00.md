- ID: TASK-0261
- Title: Rebuild Avandra trigger and D1-range contract against raw USDJPY windows
- Status: in_progress
- Priority: critical
- Dependencies: [TASK-0253, TASK-0256, TASK-0259, TASK-0260]
- Created At: 2026-03-29 08:53:00
- Updated At: 2026-03-29 08:53:00

## Summary
- واکاوی ریشه‌ای ماشه‌سازی آواندرا و قرارداد `D1_RANGE` روی ۲۰ فرصت خام USDJPY و اعمال اصلاحات محاسباتی/قراردادی تا فرصت‌های خام بیشتر به ستاپ سالم و قابل‌اجرا تبدیل شوند.

## Context
- پس از TASK-0260، دقت سمت در ITEE به‌طور محسوسی بهتر شد اما فروپاشی اصلی به پایین‌دست منتقل شد.
- شواهد بازپخش‌های مرجع نشان می‌دهد گلوگاه فعلی عمدتاً `NO_TRIGGER` در آواندرا و مسیر شرطی `D1_RANGE` در v2 است.
- کاربر صریحاً خواسته این دو لایه روی داده خام و ۲۰ فرصت مرجع سنجیده و ریشه‌ای اصلاح شوند.

## Scope
- In scope:
- تحلیل کندل‌به‌کندل ۲۰ فرصت خام برای علت `NO_TRIGGER` و `D1_RANGE`
- اصلاح منطق سمت/ماشه در آواندرا در صورت وجود ناسازگاری با داده خام و جهت بالادستی
- بازطراحی ریشه‌ای قرارداد `D1_RANGE` در v2 به‌جای وصله‌پینه
- سنجش قبل/بعد روی همان ۲۰ فرصت خام و بازپخش‌های مرجع
- Out of scope:
- تغییر منطق ریسک، اندازه معامله، یا مدیریت معامله مگر برای رفع ناسازگاری مستقیم این تسک

## Constraints
- از شل‌کردن کور آستانه‌ها بدون پشتوانه تحلیل روی فرصت‌های خام خودداری شود.
- نقش ITEE به‌عنوان مالک مجوز جهت که در TASK-0259 و TASK-0260 اصلاح شده، بی‌دلیل شکسته نشود.
- هر تغییر باید با تست و بازپخش محدود قابل دفاع باشد.

## Assumptions
- ۲۰ فرصت خامی که در TASK-0253 مبنا شده‌اند مرجع معتبر این دور هستند.
- خروجی فعلی ITEE پس از TASK-0260 برای این دور مبنای بالادستی قابل اتکاتری نسبت به قبل دارد.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- اندازه‌گیری قبل/بعد روی همان ۲۰ فرصت خام
- بازپخش متمرکز حداقل روی پنجره‌های `2026-02-10`, `2026-02-18`, `2026-02-23`
- بازپخش یک‌ماهه سریع USDJPY
- Before/after comparison required: yes
- If yes, compare:
- تعداد فرصت‌هایی که آواندرا روی جهت درست ماشه می‌سازد
- تعداد فرصت‌هایی که `D1_RANGE` بی‌دلیل می‌خواباند
- تعداد ستاپ‌های سالم و تعداد معاملات ماهانه
- Tests or commands to run:
- `pytest` برای آزمون‌های آواندرا، v2 و قرارداد `D1_RANGE`
- `py_compile` برای فایل‌های تغییریافته
- بازپخش‌های محدود و ماهانه
- Behavior that must remain unchanged:
- قرارداد حدضرر گاست، معنای هدف وال، و ضدتکرار خوشه بدون دلیل مستقیم عوض نشوند

## Expected Output / Changed Files
- Files expected to change:
- `core/avandra_v9/*`
- `core/strategy_blueprint_v2/fusion.py`
- `core/strategy_blueprint_v2/contracts.py`
- `core/strategy_blueprint_v2/adapters.py`
- آزمون‌های آواندرا و v2
- Files expected to be created:
- در صورت نیاز ابزار تحلیل کمکی
- Files that must remain unchanged:
- منطق ریسک و مدیریت معامله مگر در صورت کشف وابستگی مستقیم

## Risks / Regression Watch
- Possible failure modes:
- زیادشدن ستاپ‌های بد به‌جای بازشدن فرصت‌های خوب
- بازشدن دوباره مسیرهای ضعیف `D1_RANGE`
- ناسازگارشدن دوباره آواندرا با مالکیت جهت ITEE
- Sensitive logic that needs extra review:
- انتخاب سمت در آواندرا
- قرارداد `D1_RANGE` و نگاشت آن به `ALLOWED/CONDITIONAL/BLOCKED`
- Rollback or containment note:
- اگر اصلاحات پوشش فرصت را بهتر نکنند یا کیفیت را بدتر کنند، باید صریح ثبت و تسک به `todo` منتقل شود.

## Execution Notes
- Suggested implementation path:
- اول اندازه‌گیری دقیق قبل/بعد روی ۲۰ فرصت خام
- بعد اصلاح ریشه‌ای آواندرا
- سپس اصلاح قرارداد `D1_RANGE`
- در پایان بازپخش‌های مرجع و جمع‌بندی
- Code areas to inspect first:
- `core/avandra_v9/engine.py`
- `core/avandra_v9/trap_engine.py`
- `core/strategy_blueprint_v2/fusion.py`
- `core/strategy_blueprint_v2/contracts.py`
- `core/strategy_blueprint_v2/adapters.py`
- Important references:
- TASK-0253
- TASK-0256
- TASK-0259
- TASK-0260

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.
- If the executor cannot complete the task, the blocker and exact technical reason must be recorded.

## Final Report
- Outcome summary:
- Main findings:
- Validation result:
- Changed files:
- Follow-up or blocker:
