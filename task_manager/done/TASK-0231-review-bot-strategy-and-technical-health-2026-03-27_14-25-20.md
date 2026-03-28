- ID: TASK-0231
- Title: Review bot strategy and technical health
- Status: done
- Priority: high
- Dependencies: []
- Created At: 2026-03-27 14:25:20
- Updated At: 2026-03-27 14:56:33

## Summary
- Produce a complete review of the bot covering strategy strengths and weaknesses, technical strengths and weaknesses, feature sufficiency versus excess, current maturity, and missing capabilities.

## Context
- The user wants a full report on the current bot state.
- The review should be grounded in the current repository, active config, active runtime path, and available tests/docs.

## Scope
- In scope:
- Inspect active config and runtime entry points.
- Inspect the main strategy pipeline and risk/execution layers.
- Inspect documentation and tests to estimate maturity and coverage.
- Report findings, open risks, strengths, gaps, and missing features.
- Out of scope:
- Any strategy or code changes beyond task-manager bookkeeping.

## Constraints
- Keep production logic unchanged.
- Base conclusions on code and repo evidence, not only on legacy docs.

## Assumptions
- Default active config is `config/config.yaml` unless launch tooling overrides it.
- Existing `v2` profiles may represent near-term direction but not necessarily current default runtime behavior.

## Done Criteria
- [x] Review is complete and answers all user questions.
- [x] No unrelated code or config is changed.
- [x] Validation steps and evidence sources are recorded.
- [x] Risks and confidence limits are stated where needed.

## Validation
- Required checks:
- Review strategy docs, active config, runtime entrypoints, core modules, execution/risk modules, and representative tests.
- Before/after comparison required: no
- If yes, compare:
- Tests or commands to run:
- Read-only inspection commands only.
- Behavior that must remain unchanged:
- Trading logic, config, and runtime behavior.

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/in_progress/TASK-0231-review-bot-strategy-and-technical-health-2026-03-27_14-25-20.md`
- Files expected to be created:
- This task file.
- Files that must remain unchanged:
- Strategy, execution, risk, docs, and tests.

## Risks / Regression Watch
- Possible failure modes:
- Confusing prepared profiles with the default runtime path.
- Overstating maturity without checking tests and active runtime guards.
- Sensitive logic that needs extra review:
- `main.py`, `core/strategy_blueprint/*`, `core/strategy_blueprint_v2/*`, `backtest/run_backtest.py`, risk and execution layers.
- Rollback or containment note:
- Only task-manager files may change.

## Execution Notes
- Suggested implementation path:
- Start from active config and runtime labels, then inspect strategy pipeline modules, then risk/execution and tests, then synthesize findings.
- Code areas to inspect first:
- `config/config.yaml`
- `main.py`
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint_v2/runtime.py`
- `backtest/run_backtest.py`
- Important references:
- `documentation/strategy_review/00-active-config-map.md`
- `documentation/strategy_review/01-overview-and-current-strategy.md`

## Handoff Notes
- Main review conclusions:
- Default runtime remains `strategy_blueprint` on `engine_version: v1`.
- The development direction is `v2_active`, but parity/edge is still being audited through TASK-0225 and TASK-0230.
- Architecture and test coverage are strong; live-readiness and validated edge are still not strong enough.
- If the runtime is launched with external profile overlays outside the repo, conclusions about the active engine version may need refinement.

## Stored Review Report

### Executive Summary
- این ربات از نظر مهندسی ضعیف نیست؛ معماری آن برای یک پروژه معاملاتی شخصی یا نیمه‌حرفه‌ای بالاتر از حد متوسط است.
- ضعف اصلی فعلی کمبود قابلیت نیست؛ ضعف اصلی کمبود اثبات مزیت آماری و ناتمام‌بودن همگرایی بین مسیر `v1` و `v2` است.
- نتیجه عملی: پروژه برای پژوهش، آزمایش و توسعه بسیار خوب است، اما برای اتکای کامل در پول واقعی هنوز زود است.

### Current State
- مسیر پیش‌فرض اجرا همچنان `strategy_blueprint` با `engine_version: v1` است.
- مسیر توسعه فعال پروژه به سمت `v2_active` می‌رود، اما هنوز اختلاف رفتاری `v1` و `v2` به‌طور کامل بسته نشده است.
- در `config/config.yaml` بلوپرینت فعال است و چهار ماژول `ITEE`، `AVANDRA`، `Ghost SL` و `Wall Hunter` هم فعال هستند.
- قرارداد زمانی مؤثر در حالت بلوپرینت عملاً `H4/H1/M15` است، حتی اگر کاربر در فایل خام پیکربندی چیز دیگری ببیند.

### Strategy Strengths
- راهبرد تک‌سیگنالی ساده نیست و چند لایه تحلیل و تصمیم دارد.
- از چند ماژول تخصصی برای فهم روند، شکار نقدینگی، ساخت حد ضرر و تعیین هدف استفاده می‌کند.
- تصمیم نهایی فقط با یک شرط ساخته نمی‌شود و چند فیلتر هم‌زمان روی آن اثر می‌گذارند.
- مفهوم `size_factor` باعث می‌شود ربات فقط صفر و یکی نباشد و بتواند در حالت‌های مرزی، حجم را کم کند.
- فیلترهای بعد از تولید سیگنال مثل کنترل نسبت سود به زیان، اسپرد، ریسک سبد و محدودیت هم‌بستگی باعث می‌شوند خروجی خام مستقیماً اجرا نشود.

### Strategy Weaknesses
- مزیت آماری فعلاً ضعیف یا اثبات‌نشده است.
- آخرین اجرای `v2_active_fast` روی پنجره یک‌ماهه `USDJPY` فقط `1` معامله داشته، `net_profit = -1.447053937914978` بوده و `profit_factor = 0.0` ثبت کرده است.
- در همان اجرای مرجع، `avg_rr_realized = -0.11505442920500336` بوده که نشانه خوبی برای کیفیت لبه نیست.
- اختلاف `v1` و `v2` هنوز زیاد است؛ در آخرین گزارش شکاف سایه‌ای، `39` ردیف تغییرکرده دیده شده که `38` مورد آن از نوع `v1_trade_v2_block` بوده است.
- دلیل غالب این شکاف `RR_BELOW_FLOOR` بوده و امضای غالب ماژولی هم `ITEE=Choppy_Wait | AV=SET-READY | GHOST/WALL=NONE` است؛ یعنی هنوز قرارداد تصمیم‌گیری در حالت‌های مرزی خوب تثبیت نشده است.
- پیچیدگی منطق از مزیت اثبات‌شده جلو زده است؛ یعنی قوانین زیاد شده‌اند، ولی خروجی سودآور پایدار هنوز دیده نمی‌شود.

### Technical Strengths
- معماری لایه‌ای و نسبتاً تمیز است: تحلیل، ارکستراسیون، ریسک، اجرا، مدیریت معامله و بک‌تست از هم جدا شده‌اند.
- حل قرارداد پیکربندی، تقدم فعال‌سازی و هشدارهای تضاد نسبتاً خوب طراحی شده است.
- کنترل ریسک سبد، ریسک نماد، ریسک ارزی و هم‌بستگی در کد وجود دارد.
- نگهبان اجرا و مدیریت معامله فقط به ورود متکی نیستند و بعد از بازشدن معامله هم مداخله می‌کنند.
- موتور بک‌تست فقط شمارش ساده سود و ضرر نیست و برخورد هم‌زمان حد سود/ضرر، شکاف، قیمت خرید/فروش و ممیزی اجرا را هم در نظر می‌گیرد.
- پوشش آزمون قوی است. در زمان این بازبینی، `82` آزمون هدفمند کلیدی اجرا شد و همه پاس شدند.
- شمار فایل‌های آزمون پایتون حدود `103` و شمار فایل‌های اصلی پایتون در مسیرهای محوری حدود `107` بود که برای این نوع پروژه نشانه خوبی است.

### Technical Weaknesses
- پیکربندی خام و قرارداد مؤثر همیشه یکسان نیستند و این برای اپراتور می‌تواند گمراه‌کننده باشد؛ نمونه روشن آن `confirm_tf_enabled` است.
- مهم‌ترین حفاظت‌های عملیاتی در پیکربندی فعال خاموش مانده‌اند:
- ترمز روزانه/هفتگی خاموش است.
- پایش انحراف اجرا خاموش است.
- گزارش ردها خاموش است.
- دروازه ترفیع برای اجرای زنده اجباری نیست.
- مدل هزینه اجرای فعال عملاً صفر است:
- کمیسیون صفر
- لغزش صفر
- سوآپ صفر
- هزینه کل در آخرین گزارش مرجع هم صفر ثبت شده است.
- مستندات وضعیت فعال از کد عقب افتاده‌اند؛ بعضی اعداد مستند با پیکربندی واقعی فعلی نمی‌خوانند.

### Are Features Enough Or Too Many
- پاسخ کوتاه: قابلیت‌ها از نظر تعداد کافی هستند و برای مرحله فعلی حتی کمی زیاد هم شده‌اند.
- این پروژه کمبود قابلیت اصلی ندارد.
- در عوض، نسبت بین «پیچیدگی» و «لبه اثبات‌شده» هنوز متعادل نیست.
- وجود پروفایل‌های زیاد، مسیرهای چندگانه `v1` و `v2`، ابزارهای ممیزی متعدد و حالت‌های نرم‌گیر باعث شده پروژه برای پژوهش بسیار قوی شود، اما برای تصمیم‌گیری ساده و شفاف سخت‌تر شود.
- نتیجه: اضافه‌کردن قابلیت جدید در این مرحله معمولاً ارزش کمتری از تثبیت و حذف ابهام دارد.

### Maturity Assessment
- از نظر مهندسی: خوب رو به بالا.
- از نظر طراحی استراتژی: خوب از نظر ایده و لایه‌بندی، اما نه از نظر اثبات نهایی.
- از نظر آمادگی برای پول واقعی: پیش‌تولید یا آزمایشی.
- از نظر پژوهش و توسعه: قوی.
- از نظر بهره‌برداری زنده با اتکای بالا: هنوز زود است.

### Missing Capabilities
- اجباری‌کردن دروازه ترفیع قبل از اجرای زنده.
- فعال‌سازی و الزام استفاده از مدل هزینه واقعی متناسب با نماد و کارگزار.
- اجرای اجباری اعتبارسنجی بیرون‌نمونه و واک‌فوروارد روی اجراهای مرجع، نه فقط داشتن قابلیت آن.
- بستن شکاف `v1` و `v2` و انتخاب یک مسیر قطعی برای تولید سیگنال.
- کالیبراسیون واقعی در سطح هر نماد، نه فقط تمرکز غالب روی `USDJPY`.
- همگام‌سازی مستندات با قرارداد واقعی کد و پیکربندی مؤثر.
- ساده‌سازی برخی مسیرهای مرزی که الان باعث تضادهای زیاد بین نسخه‌ها می‌شوند.

### Main Evidence
- پیکربندی پیش‌فرض: `strategy_blueprint.enabled = true` و `engine_version = v1`.
- حل‌کننده پیکربندی در حالت بلوپرینت، قرارداد زمانی مؤثر را به `H4/H1/M15` با `confirm_tf_enabled = true` تبدیل می‌کند.
- اجرای مرجع `v2_active_fast`:
- `total_trades = 1`
- `net_profit = -1.447053937914978`
- `profit_factor = 0.0`
- `avg_rr_realized = -0.11505442920500336`
- در همان اجرا، تحلیل بیرون‌نمونه و واک‌فوروارد غیرفعال بوده‌اند.
- گزارش شکاف سایه‌ای `v2`:
- `Changed rows = 39`
- `v1_trade_v2_block = 38`
- `RR_BELOW_FLOOR = 35`
- امضای غالب: `ITEE=Choppy_Wait | AV=SET-READY | GHOST/WALL=NONE`
- فرمان آزمون هدفمند اجراشده:
- `python -m pytest -q tests/test_config_contracts.py tests/test_mtf_config_defaults.py tests/test_strategy_blueprint_runtime_bridge.py tests/test_strategy_blueprint_v2_runtime_shadow.py tests/test_strategy_blueprint_v2_fusion.py tests/test_portfolio_risk.py tests/test_regime_gate.py tests/test_trade_guardian.py tests/test_live_promotion_guard.py`
- نتیجه آزمون: `82 passed`

### Suggested Priority Order
- اول: بستن شکاف `v1` و `v2` و انتخاب مسیر قطعی.
- دوم: الزام هزینه واقعی، دروازه ترفیع و کنترل‌های عملیاتی برای اجرای زنده.
- سوم: اعتبارسنجی بیرون‌نمونه و واک‌فوروارد روی پنجره‌های مرجع با تعداد معامله معنادار.
- چهارم: کاهش پیچیدگی غیرضروری و حذف مسیرهای مبهم.
- پنجم: به‌روزرسانی مستندات فعال تا با رفتار واقعی کد هم‌راستا شوند.
