- ID: TASK-0161
- Title: Clean active runtime and config from legacy strategy contamination
- Status: done
- Priority: critical
- Dependencies: [TASK-0159, TASK-0160]
- Created At: 2026-03-16 12:30:30
- Updated At: 2026-03-16 12:39:58

## Summary
- Remove ambiguous legacy strategy branches from the active runtime contract so the bot runs only through the four-module blueprint path.

## Context
- The user confirmed the bot strategy is now only the four blueprint modules.
- `main.py`, `config/config.yaml`, and the timeframe requirement path still carry legacy observer flags, duplicate activation paths, and contradictory candle requirements.
- These ambiguities increase runtime weight, increase mistake risk, and make debugging/backtests harder.

## Scope
- In scope:
- Clean legacy standalone observer activation from active runtime entry points.
- Make module activation come only from `strategy_blueprint.enabled` and `modules.*.enabled`.
- Simplify active config and timeframe requirement logic so candle requirements align with the four-module path.
- Update targeted tests and task-manager records.
- Out of scope:
- Rewriting the blueprint modules themselves.
- Quality tuning of trade logic beyond cleanup needed to make the contract unambiguous.

## Constraints
- No unrelated strategy behavior should be softened or tuned in this task.
- Changes must stay reviewable and validated with targeted tests.
- Existing user changes outside this cleanup scope must remain untouched.

## Assumptions
- Top-level `itee` / `avandra` / `ghost_sl` / `wall_hunter` sections remain parameter packs, not activation flags.
- Backtest and dry-run paths must follow the same active contract as live runtime.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- Targeted config-contract tests
- Targeted timeframe requirement tests
- A lightweight runtime/backtest smoke validation if needed
- Before/after comparison required: yes
- If yes, compare:
- Active module contract before and after cleanup
- Unified candle requirements before and after cleanup
- Tests or commands to run:
- `python -m pytest tests/test_config_contracts.py tests/test_unified_timeframe_prefetch.py tests/test_mtf_config_defaults.py`
- Behavior that must remain unchanged:
- Blueprint runtime remains the active signal path.

## Expected Output / Changed Files
- Files expected to change:
- `main.py`
- `main_dry_run_pipeline.py`
- `backtest/run_backtest.py`
- `core/config_loader.py`
- `core/mtf_utils.py`
- `config/config.yaml`
- `docs/config_contracts_matrix.md`
- `tests/test_config_contracts.py`
- `tests/test_unified_timeframe_prefetch.py`
- `tests/test_mtf_config_defaults.py`
- `task_manager/index.md`
- Files expected to be created:
- this task file
- Files that must remain unchanged:
- blueprint module logic files unless cleanup requires a tiny contract fix

## Risks / Regression Watch
- Possible failure modes:
- breaking old dry-run or backtest assumptions still referenced by tests
- under-fetching candles if active requirement logic is oversimplified
- Sensitive logic that needs extra review:
- timeframe requirement calculation
- startup/backtest config contract summaries
- Rollback or containment note:
- If cleanup reveals a hidden dependency on legacy branches, record the blocker instead of silently reintroducing dual paths.

## Execution Notes
- Suggested implementation path:
- register task
- remove legacy observer activation from active entry points
- simplify config contract and unified timeframe requirements
- validate with targeted tests
- Code areas to inspect first:
- `main.py`
- `backtest/run_backtest.py`
- `core/config_loader.py`
- `core/mtf_utils.py`
- `config/config.yaml`
- Important references:
- `TASK-0159`
- `TASK-0160`

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.
- If the executor cannot complete the task, the blocker and exact technical reason must be recorded.

## Result
- شاخه‌های اجرای قدیمی ناظرها از مسیر زنده، خشک و بک‌تست حذف شدند.
- فعال‌سازی چهار ماژول فقط از `strategy_blueprint.enabled` و `modules.*.enabled` می‌آید.
- فیلد قدیمی `enabled` از مدل تنظیم چهار ماژول حذف شد تا دوباره به‌صورت خودکار به کانفیگ فعال تزریق نشود.
- تعداد کندل موردنیاز در مسیر فعال با نیاز چهار ماژول یکدست شد و در کانفیگ فعال `500` کندل برای `D1/H4/H1/M15` قرارداد موثر شد.
- بخش‌های پارامتر ماژول در `config/config.yaml` از پرچم فعال‌سازی قدیمی پاک شدند.

## Validation Result
- `python -m pytest tests/test_config_contracts.py tests/test_unified_timeframe_prefetch.py tests/test_mtf_config_defaults.py`
- `py_compile` برای `main.py`، `main_dry_run_pipeline.py`، `backtest/run_backtest.py`، `core/config_loader.py`، `core/mtf_utils.py`
- دودآزمایی بک‌تست:
- `python backtest/run_backtest.py --start 2026-02-26 --end 2026-02-27 --window-id CLEANUP_SMOKE --label CLEANUP_SMOKE --symbols USDJPY --timeframe M15 --run-id cleanup_contract_smoke_20260316_1249 --skip-post-backtest`
- نتیجه دودآزمایی: اجرا موفق، `0` معامله، `5` رد کف نسبت سود به زیان، و مسیر قرارداد جدید بدون شاخه قدیمی بالا آمد.

## Follow-up
- گام بعدی باید روی مرحله اول برنامه بازیابی کیفیت برود: ثبت خروجی خام هر چهار ماژول و مسیر تصمیم ارکستر روی هر کندل.
