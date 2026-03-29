- ID: TASK-0260
- Title: Calibrate ITEE direction against raw USDJPY windows
- Status: done
- Priority: critical
- Dependencies: [TASK-0253, TASK-0256, TASK-0258, TASK-0259]
- Created At: 2026-03-29 08:18:01
- Updated At: 2026-03-29 08:46:34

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
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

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
- ITEE direction calibration was redesigned around an explicit current-flow side instead of letting D1 dominate the side decision.
- The active v2 adapter now consumes an explicit directional side from ITEE and no longer relies only on parsing textual bias labels.
- On the 20 raw USDJPY logical windows, ITEE direction coverage improved materially.
- Main findings:
- Root cause was not only thresholds. The main defect was conflating higher-timeframe regime with current directional side.
- `label_from_mse_mid()` was too eager to collapse directional states into `RANGE` once `mse >= 70`.
- D1/H4 were over-owning direction even when H1 had the clearer current flow.
- After calibration, the raw-window direction metrics improved from:
  - usable correct: `5/20 -> 18/20`
  - ever correct: `7/20 -> 18/20`
  - dominant wrong: `7/20 -> 4/20`
  - unresolved only: `8/20 -> 1/20`
- Focused replays showed the bottleneck moved downstream:
  - `2026-02-18` is now mostly blocked by `NO_TRIGGER`, not by missing ITEE side.
  - `2026-02-23` is now mainly blocked by `D1_RANGE` plus Avandra quality/trigger conditions.
- Monthly USDJPY performance did not improve yet because downstream blockers still dominate:
  - total trades: `1`
  - net profit: `-12.3576`
  - profit factor: `0.0`
- Validation result:
- `python -m pytest tests\test_itee_mtf_bias.py tests\test_strategy_blueprint_v2_fusion.py -q` -> `26 passed`
- `python -m py_compile core\itee\models.py core\itee\mtf.py core\itee\telemetry.py core\strategy_blueprint_v2\adapters.py tests\test_itee_mtf_bias.py tests\test_strategy_blueprint_v2_fusion.py` -> passed
- Focused replays:
  - `backtest/output/task0260_v2_active_smoke_feb18_itee_calibration/blueprint_candle_audit.csv`
  - `backtest/output/task0260_v2_active_smoke_feb23_itee_calibration/blueprint_candle_audit.csv`
  - `backtest/output/task0260_v2_active_fast_prewar_1m_itee_calibration/backtest_report.json`
- Changed files:
- `core/itee/models.py`
- `core/itee/mtf.py`
- `core/itee/telemetry.py`
- `core/strategy_blueprint_v2/adapters.py`
- `tests/test_itee_mtf_bias.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- Follow-up or blocker:
- ITEE direction is no longer the primary collapse point. The next root bottlenecks are:
  - Avandra `NO_TRIGGER`
  - conditional `D1_RANGE` flow in v2
  - remaining `ITEE_UNCERTAIN` handling on specific windows
