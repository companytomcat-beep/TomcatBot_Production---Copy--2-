- ID: TASK-0260
- Title: Calibrate ITEE direction against raw USDJPY windows
- Status: in_progress
- Priority: critical
- Dependencies: [TASK-0253, TASK-0256, TASK-0258, TASK-0259]
- Created At: 2026-03-29 08:18:01
- Updated At: 2026-03-29 08:18:01

## Summary
- واکاوی عمیق تشخیص جهت در ITEE روی پنجره‌های خام USDJPY و اعمال اصلاحات ریشه‌ای در کالیبراسیون و محاسبات تا جهت قابل‌استفاده و هماهنگ‌تری با داده خام تولید شود.

## Context
- پس از بازطراحی مالکیت جهت بین ITEE و آواندرا، گره اصلی به ITEE منتقل شد.
- در TASK-0258 دقت جهت ITEE روی ۲۰ پنجره خام ضعیف اندازه‌گیری شد.
- در TASK-0256 مشخص شد که ITEE در `Choppy_Wait` و مسیرهای `D1_RANGE` بیش از حد سخت‌گیر و مبهم است.
- کاربر صریحاً خواسته است خود ITEE ریشه‌ای بررسی و کالیبره شود تا در اکثر مواقع سمت درست را طبق داده خام بدهد.

## Scope
- In scope:
- تحلیل جزءبه‌جزء ITEE روی پنجره‌های خام مرجع USDJPY
- شکستن خطا به لایه‌های برچسب‌گذاری، ترکیب چندتایم‌فریمی، و نمره اطمینان
- اصلاح محاسبات و کالیبراسیون داخل ITEE
- اندازه‌گیری قبل/بعد روی همان ۲۰ پنجره
- Out of scope:
- بازطراحی دوباره آواندرا، گاست یا وال هانتر مگر برای سازگاری حداقلی آزمون
- تغییر قراردادهای ریسک، اجرا یا مدیریت معامله

## Constraints
- از دست‌کاری بی‌دلیل آستانه‌ها بدون پشتوانه تحلیل پنجره‌های خام خودداری شود.
- مسیر فعال نسخه `v2` باید با تست و بازپخش محدود اعتبارسنجی شود.
- تغییرات باید تا حد امکان داخل خود ITEE و لایه ترجمه نزدیک آن بمانند.

## Assumptions
- ۲۰ پنجره خامی که در TASK-0253 و TASK-0258 استفاده شده‌اند مبنای معتبر این مرحله هستند.
- داده خام USDJPY فعلاً به اندازه کافی سالم است و مظنون اصلی خود ITEE است، نه خرابی عمومی داده.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- اندازه‌گیری قبل/بعد دقت جهت ITEE روی همان ۲۰ پنجره
- بازپخش متمرکز روی پنجره‌های `2026-02-10` و `2026-02-18`
- Before/after comparison required: yes
- If yes, compare:
- تعداد پنجره‌های درست، غلط، و نامشخص ITEE
- Tests or commands to run:
- `pytest` برای آزمون‌های ITEE و مسیر `v2`
- بازپخش محدود بک‌تست روی پنجره‌های مرجع
- Behavior that must remain unchanged:
- ضدتکرار، قرارداد حدضرر/حدسود، و منطق ریسک نباید بدون دلیل تغییر کنند.

## Expected Output / Changed Files
- Files expected to change:
- `core/itee/*`
- `core/strategy_blueprint_v2/adapters.py`
- آزمون‌های ITEE و آزمون‌های `v2`
- Files expected to be created:
- در صورت نیاز ابزار تحلیل یا گزارش کمکی
- Files that must remain unchanged:
- منطق ریسک و اجرای سفارش مگر برای رفع ناسازگاری مستقیم آزمون

## Risks / Regression Watch
- Possible failure modes:
- زیادشدن سمت‌های غلط به‌جای کم‌شدن `unresolved`
- بازشدن دوباره مسیرهای ضعیف `D1_RANGE`
- Sensitive logic that needs extra review:
- منطق ترکیب `D1/H4/H1`
- نگاشت `uncertain` به قرارداد قابل‌مصرف
- Rollback or containment note:
- اگر اصلاحات دقت را بدتر کردند، باید به‌وضوح مستند و تسک به `todo` منتقل شود.

## Execution Notes
- Suggested implementation path:
- اول تحلیل کد و اندازه‌گیری ریشه خطا
- بعد اصلاح محدود و ریشه‌ای در ITEE
- سپس اندازه‌گیری قبل/بعد و بازپخش پنجره‌های مرجع
- Code areas to inspect first:
- `core/itee/mtf.py`
- `core/itee/engine.py`
- `core/itee/models.py`
- `core/strategy_blueprint_v2/adapters.py`
- Important references:
- TASK-0253
- TASK-0256
- TASK-0258
- TASK-0259

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.
- If the executor cannot complete the task, the blocker and exact technical reason must be recorded.

## Final Report
- Outcome summary:
- Main findings:
- Validation result:
- Changed files:
- Follow-up or blocker:
