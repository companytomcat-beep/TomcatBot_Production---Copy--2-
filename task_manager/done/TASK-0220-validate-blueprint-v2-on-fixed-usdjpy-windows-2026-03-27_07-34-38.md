- ID: TASK-0220
- Title: Validate blueprint v2 on fixed USDJPY windows
- Status: done
- Priority: critical
- Dependencies: [TASK-0219]
- Created At: 2026-03-27 07:34:38
- Updated At: 2026-03-27 08:31:35

## Summary
- Run the planned validation pack for blueprint `v2`, including synthetic scenario tests and fixed-window USDJPY backtests, and record the resulting diagnostics and quality baseline.

## Context
- `TASK-0219` implemented the new `v2` fusion engine, shadow mode, active mode, and synthetic scenario pack.
- The next required step is validation: confirm that the synthetic cases stay green and measure the real backtest behavior on the fixed USDJPY windows defined by the redesign plan.
- The user explicitly asked to run the validations and the simulation tests.

## Scope
- In scope:
- run the `v2` synthetic and regression tests
- run USDJPY fixed-window backtests with `v2_shadow`
- inspect the generated candle-audit outputs and summarize key differences or blockers
- Out of scope:
- profitability tuning
- deleting `v1`
- multi-symbol validation beyond USDJPY

## Constraints
- Do not change trading logic unless a validation blocker forces a targeted fix.
- Keep `v1` behavior unchanged.
- Use the fixed windows from the redesign plan.

## Assumptions
- Validation should start with `v2_shadow` because it preserves `v1` execution while exposing per-candle divergence.
- The fixed windows are:
- `2025-12-28` to `2026-02-27`
- `2026-01-28` to `2026-02-27`
- `2026-02-28` to `2026-03-15`

## Done Criteria
- [x] Synthetic tests were executed and results recorded.
- [x] USDJPY one-month, two-month, and shock-window shadow backtests were executed.
- [x] Generated diagnostics were inspected and summarized.
- [x] Task manager was updated with validation results and any blockers.

## Validation
- Required checks:
- `pytest` for `v2` fusion, shadow, scenario-pack, and runtime-bridge coverage
- fixed-window USDJPY backtests in `v2_shadow`
- Before/after comparison required: yes
- If yes, compare:
- `v1` versus `v2` candle-audit divergence on the same bars

## Findings
- آزمون‌های شبیه‌سازی و رگرسیون `v2` کامل سبز شدند: `55 passed`.
- در جریان اعتبارسنجی یک باگ واقعی در ثبت اختلاف `v1/v2` پیدا شد:
- `build_emitted_signal_snapshot` روی `tp_targets` حاوی مقدار خالی (`None`) می‌شکست.
- باگ در `core/strategy_blueprint_v2/telemetry.py` بسته شد و آزمون بازگشتی اضافه شد.
- سه پنجره ثابت `USDJPY` در حالت `v2_shadow` کامل اجرا شدند:
- یک‌ماهه قبل جنگ
- شانزده‌روزه شوک
- دوماهه قبل جنگ
- نتیجه اصلی خیلی روشن است:
- `v2` روی هر سه پنجره در تمام کندل‌ها به `NO_TRADE` رسیده است.
- یعنی در حالت سایه، تمام معامله‌های موجود از `v1` آمده‌اند و `v2` هنوز حتی یک ستاپ اجرایی نهایی تولید نکرده است.

## Validation Results
- آزمون‌ها:
- `python -m pytest tests/test_strategy_blueprint_v2_fusion.py tests/test_strategy_blueprint_v2_runtime_shadow.py tests/test_strategy_blueprint_v2_scenario_pack.py tests/test_wall_hunter_golden_fixture.py tests/test_strategy_blueprint_runtime_bridge.py tests/test_config_contracts.py`
- نتیجه: `55 passed`
- بررسی نحوی:
- `python -m py_compile core/strategy_blueprint_v2/telemetry.py`
- نتیجه: passed
- پنجره یک‌ماهه قبل جنگ:
- اجرا: `backtest/output/task0220_v2_shadow_prewar_1m_clean`
- معامله‌های `v1`: `16`
- `profit_factor`: `0.0`
- `net_profit`: `-292.5076`
- اختلاف پذیرش `v1/v2`: `35` کندل
- حالت‌های غالب: `OBSERVATION -> NO_TRADE = 2116` ، `EXECUTE_READY -> NO_TRADE = 92`
- علت‌های غالب `v2`: `D1_RANGE=700`, `ITEE_UNCERTAIN=688`, `NO_TRIGGER=442`
- زمان دیواری اجرا: حدود `623.8s`
- پنجره شوک:
- اجرا: `backtest/output/task0220_v2_shadow_shock_16d_clean`
- معامله‌های `v1`: `1`
- `profit_factor`: `inf` عملی به‌خاطر یک برد و بدون باخت
- `net_profit`: `7.7301`
- اختلاف پذیرش `v1/v2`: `1` کندل
- حالت‌های غالب: `OBSERVATION -> NO_TRADE = 857` ، `EXECUTE_READY -> NO_TRADE = 91`
- علت‌های غالب `v2`: `ITEE_UNCERTAIN=464`, `NO_TRIGGER=179`, `ASIA_WINDOW_INSUFFICIENT_CANDLES=87`
- زمان دیواری اجرا: حدود `319.9s`
- پنجره دوماهه قبل جنگ:
- اجرا: `backtest/output/task0220_v2_shadow_prewar_2m_clean`
- معامله‌های `v1`: `33`
- `profit_factor`: `0.0261`
- `net_profit`: `-407.5234`
- اختلاف پذیرش `v1/v2`: `93` کندل
- حالت‌های غالب: `OBSERVATION -> NO_TRADE = 3973` ، `EXECUTE_READY -> NO_TRADE = 195`
- علت‌های غالب `v2`: `D1_RANGE=1388`, `ITEE_UNCERTAIN=1104`, `NO_TRIGGER=773`
- زمان دیواری اجرا: حدود `1250.1s`

## Expected Output / Changed Files
- Files changed:
- `core/strategy_blueprint_v2/telemetry.py`
- `tests/test_strategy_blueprint_v2_runtime_shadow.py`
- `task_manager/index.md`
- this task file
- Files created:
- `backtest/output/task0220_v2_shadow_prewar_1m_clean/*`
- `backtest/output/task0220_v2_shadow_shock_16d_clean/*`
- `backtest/output/task0220_v2_shadow_prewar_2m_clean/*`

## Risks / Regression Watch
- Possible failure modes:
- `v2` currently over-blocks and collapses to `NO_TRADE` across all fixed windows.
- performance target is not met:
- یک‌ماهه هدف `< 90s` بود و فعلی حدود `623.8s`
- دوماهه هدف `< 240s` بود و فعلی حدود `1250.1s`
- Sensitive logic that needs extra review:
- `ITEE` uncertainty mapping inside `v2`
- `D1_RANGE` handling inside `v2`
- `AVANDRA` trigger/no-trigger path under the new fusion contract

## Execution Notes
- `v2_shadow` اکنون بدون استثنای پنهان روی سه پنجره کامل اجرا شد.
- ممیزی کندلی نشان داد `shadow_v2_state` در هر سه پنجره فقط `NO_TRADE` بوده است.
- این یعنی معماری تازه از نظر صحت اجرایی بالا آمده، ولی از نظر قرارداد تصمیم‌گیری هنوز بیش‌ازحد سخت‌گیر است.

## Handoff Notes
- مرحله بعدی باید «اصلاح رفتار» باشد نه «اصلاح معماری پایه».
- سه مسیر اولویت‌دار برای بازکردن گلوگاه `v2`:
- نگاشت عدم‌قطعیت `ITEE`
- قرارداد `D1_RANGE` در موتور تازه
- مسیر `AVANDRA NO_TRIGGER` و کمبود داده پنجره آسیا
