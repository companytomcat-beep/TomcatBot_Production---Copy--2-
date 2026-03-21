- ID: TASK-0162
- Title: Remove dead legacy wrapper files
- Status: done
- Priority: critical
- Dependencies: [TASK-0161]
- Created At: 2026-03-16 14:10:37
- Updated At: 2026-03-16 14:13:24

## Summary
- Delete dead legacy wrapper files left behind after the active runtime was cleaned to blueprint-only execution.

## Context
- The user requested removal of old files and dead wrappers before moving to strategy-quality work.
- After TASK-0161, four `integration.py` wrappers remained on disk but were no longer referenced by live, dry-run, or backtest paths.
- Some package `__init__` exports still exposed those dead wrappers.

## Scope
- In scope:
- Remove dead wrapper files for the four modules.
- Clean package exports that still point at removed wrappers.
- Update task-manager records and validate imports/tests.
- Out of scope:
- Rewriting module engines or deleting documentation history.

## Constraints
- Only files with no active code references should be deleted.
- Do not delete useful module engines or data models.

## Assumptions
- `core/*/integration.py` files are legacy observer wrappers, not part of the active four-module blueprint path anymore.

## Done Criteria
- [x] Implementation is complete and matches the requested outcome.
- [x] No unrelated code or config is changed.
- [x] Validation steps were executed and results were recorded.
- [x] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- import/reference search for removed wrappers
- targeted tests
- bytecode compile for affected packages
- Before/after comparison required: yes
- If yes, compare:
- references to removed wrappers before and after deletion
- Tests or commands to run:
- `python -m pytest tests/test_config_contracts.py tests/test_unified_timeframe_prefetch.py tests/test_mtf_config_defaults.py`
- `python -m py_compile core/itee/__init__.py core/avandra_v9/__init__.py core/sl_finder_ghost/__init__.py core/wall_hunter/__init__.py`
- Behavior that must remain unchanged:
- active blueprint runtime and backtest imports remain valid

## Expected Output / Changed Files
- Files expected to change:
- `core/itee/__init__.py`
- `core/avandra_v9/__init__.py`
- `task_manager/index.md`
- Files expected to be created:
- this task file
- Files expected to be deleted:
- `core/itee/integration.py`
- `core/avandra_v9/integration.py`
- `core/sl_finder_ghost/integration.py`
- `core/wall_hunter/integration.py`

## Risks / Regression Watch
- Possible failure modes:
- hidden imports from removed wrapper files outside the active path
- Sensitive logic that needs extra review:
- package-level exports in `__init__`
- Rollback or containment note:
- if any hidden import appears during validation, record blocker instead of re-adding dual paths

## Execution Notes
- Suggested implementation path:
- verify references
- delete dead wrappers
- clean exports
- run tests and compile checks

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Result
- چهار wrapper قدیمی حذف شدند:
- `core/itee/integration.py`
- `core/avandra_v9/integration.py`
- `core/sl_finder_ghost/integration.py`
- `core/wall_hunter/integration.py`
- exportهای باقیمانده در `core/itee/__init__.py` و `core/avandra_v9/__init__.py` تمیز شدند.
- جست‌وجوی ارجاع بعد از حذف، هیچ مصرف فعالی برای این wrapperها نشان نداد.

## Validation Result
- `git grep` برای نام wrapperهای حذف‌شده روی فایل‌های پایتون، بدون تطبیق فعال برگشت.
- `python -m pytest tests/test_config_contracts.py tests/test_unified_timeframe_prefetch.py tests/test_mtf_config_defaults.py`
- `python -m py_compile core/itee/__init__.py core/avandra_v9/__init__.py core/sl_finder_ghost/__init__.py core/wall_hunter/__init__.py main.py backtest/run_backtest.py`
- دودآزمایی بک‌تست:
- `python backtest/run_backtest.py --start 2026-02-26 --end 2026-02-27 --window-id WRAPPER_DELETE_SMOKE --label WRAPPER_DELETE_SMOKE --symbols USDJPY --timeframe M15 --run-id wrapper_delete_smoke_20260316_1414 --skip-post-backtest`
- نتیجه دودآزمایی: اجرا موفق، `0` معامله، `5` رد کف نسبت سود به زیان، بدون خطای import یا مسیر مرده.

## Follow-up
- مسیر برای شروع فاز بهبود کیفیت باز است: ثبت خروجی خام چهار ماژول و تصمیم ارکستر روی هر کندل.
