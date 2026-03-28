- ID: TASK-0219
- Title: Implement blueprint v2 fusion engine
- Status: done
- Priority: critical
- Dependencies: [TASK-0217, TASK-0218]
- Created At: 2026-03-27 06:31:31
- Updated At: 2026-03-27 08:25:00

## Summary
- Implement the new `strategy_blueprint_v2` path with rich module adapters, a unified fusion setup, shadow/active engine switching, and initial synthetic validation scaffolding.

## Context
- The current blueprint runtime compresses module outputs into thin stubs and adds post-hoc gates that distort the intended four-module strategy.
- The approved redesign introduces a parallel `v2` path and a single fused setup model that uses the full power of ITEE, AVANDRA, Ghost SL, and Wall Hunter.
- The user explicitly requested implementation of the approved v2 plan.

## Scope
- In scope:
- create `core/strategy_blueprint_v2/*`
- add engine version switching (`v1`, `v2_shadow`, `v2_active`)
- integrate `v2` into live/backtest entry points
- implement rich adapters and fusion rules
- align the necessary module behavior needed by `v2`
- add initial synthetic scenarios and regression tests
- Out of scope:
- deleting `v1` from the active path
- final profitability tuning beyond the implemented architecture

## Constraints
- Keep `v1` available and runnable during the migration.
- Make changes in reviewable, testable slices.
- Do not silently change trading behavior for `v1`.

## Assumptions
- `Ghost` remains the primary stop source.
- `Wall Hunter` remains the primary target source.
- `AVANDRA` remains the primary entry source.
- `ITEE` remains the primary regime and direction authority.

## Done Criteria
- [x] `v2` package exists and can run in shadow and active modes.
- [x] Fusion setup uses rich module outputs instead of legacy stubs.
- [x] Module-level alignment changes needed by `v2` are implemented.
- [x] Synthetic scenario pack and core tests are added.
- [x] Validation was run and task manager was updated.

## Validation
- Required checks:
- targeted unit tests for v2 adapters and fusion
- synthetic scenario tests
- smoke validation through live/backtest entry points
- Before/after comparison required: yes
- If yes, compare:
- `v1` and `v2_shadow` diagnostics for the same bars

## Findings
- مسیر موازی `core/strategy_blueprint_v2/*` ساخته شد و بدون دست‌زدن به رفتار `v1` به `runtime_bridge` وصل شد.
- سوییچ نسخه با `strategy_blueprint.engine_version = v1 | v2_shadow | v2_active` وارد قرارداد فعال شد.
- `v2` از آداپترهای غنی برای چهار ماژول استفاده می‌کند و دیگر خروجی‌ها را به `stub`های لاغر قدیمی تقلیل نمی‌دهد.
- قواعد ترکیب صریح شدند:
- جهت از `ITEE`
- ورود از `AVANDRA`
- حد ضرر از `Ghost` با بازگشت محدود به `AVANDRA`
- حد سود از `Wall Hunter` با بازگشت محدود به نردبان `TP` آواندرا
- `RR` کف `1.0` در خود موتور `v2` اعمال شد.
- هم‌ترازسازی‌های لازم برای `v2` پیاده شد:
- `ITEE` با پنجره تحلیلی موثر `500`
- `AVANDRA` با آستانه `SET-READY = 70`
- اولویت `POI` در `AVANDRA` به سمت `Extreme OB` اصلاح شد
- باگ `top_k_liquidity` در `Wall Hunter` بسته شد
- بسته سناریوی مصنوعی مستقل ساخته شد و سناریوهای کلیدی قرارداد تازه را قفل کرد.
- ممیزی کندلی حالا در `v2_shadow` ستون‌های اختلاف دو موتور، وضعیت هر دو نسخه، و `JSON` اختلاف را ذخیره می‌کند.

## Expected Output / Changed Files
- Files changed:
- `core/config_loader.py`
- `core/strategy_blueprint/runtime_bridge.py`
- `core/strategy_blueprint/telemetry.py`
- `core/avandra_v9/poi.py`
- `core/wall_hunter/engine.py`
- `config/config.yaml`
- `tests/test_wall_hunter_golden_fixture.py`
- `tests/test_strategy_blueprint_v2_runtime_shadow.py`
- Files created:
- `core/strategy_blueprint_v2/contracts.py`
- `core/strategy_blueprint_v2/adapters.py`
- `core/strategy_blueprint_v2/fusion.py`
- `core/strategy_blueprint_v2/telemetry.py`
- `core/strategy_blueprint_v2/runtime.py`
- `core/strategy_blueprint_v2/scenario_pack.py`
- `core/strategy_blueprint_v2/__init__.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- `tests/test_strategy_blueprint_v2_scenario_pack.py`
- `config/profiles/blueprint_v2_shadow_smoke.yaml`
- `config/profiles/blueprint_v2_active_smoke.yaml`

## Validation Results
- `python -m pytest tests/test_strategy_blueprint_v2_fusion.py tests/test_strategy_blueprint_v2_runtime_shadow.py tests/test_strategy_blueprint_v2_scenario_pack.py tests/test_wall_hunter_golden_fixture.py tests/test_strategy_blueprint_runtime_bridge.py tests/test_config_contracts.py`
- result: `55 passed`
- `python -m py_compile core/strategy_blueprint_v2/*.py core/strategy_blueprint/runtime_bridge.py core/strategy_blueprint/telemetry.py core/wall_hunter/engine.py core/avandra_v9/poi.py core/config_loader.py`
- result: passed
- backtest smoke (`v2_shadow`):
- `backtest/output/task0219_v2_shadow_smoke/backtest_report.json`
- `backtest/output/task0219_v2_shadow_smoke/blueprint_candle_audit.csv`
- backtest smoke (`v2_active`):
- `backtest/output/task0219_v2_active_smoke/backtest_report.json`
- `backtest/output/task0219_v2_active_smoke/blueprint_candle_audit.csv`

## Execution Notes
- `v2_shadow` فقط خروجی `v1` را معامله می‌کند و اختلاف نسخه‌ها را در ممیزی کندلی ذخیره می‌کند.
- `v2_active` فقط از موتور تازه سیگنال می‌سازد.
- حذف مسیر قدیمی `v1` عمداً انجام نشد و به مرحله قبولی عملکرد موکول شد.

## Handoff Notes
- مرز این مرحله کامل شد: معماری تازه، سناریوی مصنوعی، سوییچ نسخه، و دودآزمایی اجرایی آماده‌اند.
- مرحله بعدی باید روی بهبود کیفیت و سنجش عملکرد `v2` روی پنجره‌های ثابت `USDJPY` متمرکز شود، نه روی پاک‌سازی معماری.
