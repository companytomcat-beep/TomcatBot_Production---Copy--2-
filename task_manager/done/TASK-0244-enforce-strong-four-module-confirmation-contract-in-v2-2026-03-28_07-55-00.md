# Task Record

- ID: TASK-0244
- Title: Enforce strong four-module confirmation contract in v2
- Status: done
- Priority: critical
- Dependencies: [TASK-0242]
- Created At: 2026-03-28 07:55:00
- Updated At: 2026-03-28 05:43:03

## Summary
- Tighten `v2` so `EXECUTE_READY` is reserved for truly strong four-module confirmations instead of weak Wall paths or `D1_RANGE` override paths.

## Context
- TASK-0242 removed low-level bugs in Ghost, target selection, and rearm identity.
- The fixed USDJPY month still produced zero strong four-module confirmations.
- Every surviving executable row still depended on either a weak/fallback Wall path or `ITEE` override via `D1_RANGE`.

## Scope
- In scope:
- inspect and tighten `v2` execution contract around Wall strength and `ITEE` override
- add regression tests
- rerun fixed USDJPY month
- quantify how many rows remain truly executable
- Out of scope:
- broad tuning inside module math
- live config changes

## Constraints
- This must be a contract repair, not blind filter softening.
- The change should keep `SETUP_READY` visibility for weak rows instead of silently hiding them.

## Done Criteria
- [x] Weak/fallback Wall path rows cannot become `EXECUTE_READY`.
- [x] `D1_RANGE` override rows cannot become `EXECUTE_READY`.
- [x] Tests cover both degradations.
- [x] One-month USDJPY rerun is recorded.

## Validation
- Required checks:
- targeted fusion/runtime tests
- one-month USDJPY rerun
- Before/after comparison required: yes
- If yes, compare:
- `task0242c_v2_active_fast_prewar_1m_rearmfix`
- new month rerun after contract tightening
- Tests or commands to run:
- `python -m pytest tests/test_strategy_blueprint_v2_fusion.py tests/test_strategy_blueprint_v2_runtime_shadow.py -q`

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint_v2/fusion.py`
- tests
- `task_manager/index.md`

## Final Report
- Outcome summary:
- قرارداد `v2` سفت شد تا مسیر ضعیف `Wall Hunter` و عبور `ITEE` از مسیر `D1_RANGE` دیگر نتوانند `EXECUTE_READY` بسازند و فقط به `SETUP_READY` تنزل پیدا کنند.
- بازپخش یک‌ماهه `USDJPY` بعد از این اصلاح نشان داد آن ۴ معامله باقی‌مانده‌ی قبلی اصلاً ستاپ قوی چهارماژولی نبوده‌اند؛ اجرای سریع به `0` معامله و سود خالص `0` رسید.
- Main findings:
- قبل از اصلاح، خط پایه `task0242c_v2_active_fast_prewar_1m_rearmfix` برابر `4` معامله و `-61.84` سود خالص بود.
- بعد از اصلاح، اجرای سریع `task0244_v2_active_fast_prewar_1m_strongcontract` برابر `0` معامله و `0` سود خالص شد.
- در اجرای ممیزی‌دار `task0244_v2_active_smoke_prewar_1m_strongcontract` تعداد `EXECUTE_READY` به `0` و `SETUP_READY` به `31` رسید.
- از `84` ردیف `Avandra = SET-READY`، تعداد `31` ردیف به `SETUP_READY` و تعداد `53` ردیف به `NO_TRADE` ختم شدند.
- علت غالب `SETUP_READY` ها:
- `WALL_WEAK_PATH_ONLY = 31`
- `ITEE_OVERRIDE_ONLY = 6`
- `GHOST_SL_INVALID_FOR_SIDE = 11`
- `SL_FALLBACK_TO_AVANDRA = 11`
- خوشه‌های واقعی `SETUP_READY` به `5` خوشه شکستند:
- `2026-01-29 17:30 SELL`: هدف فقط از جایگزین آواندرا
- `2026-02-06 08:00..09:30 SELL`: فقط مسیر ضعیف وال
- `2026-02-09 12:00..15:45 BUY`: مسیر ضعیف وال + حدضرر نامعتبر گوست
- `2026-02-09 19:15..19:30 BUY`: وال در حالت fallback
- `2026-02-25 08:30..09:45 SELL`: عبور `D1_RANGE` + مسیر ضعیف وال
- علت غالب `NO_TRADE` در میان ردیف‌های `Avandra = SET-READY`:
- `ITEE_UNCERTAIN = 41`
- `WAIT_H4_RANGE = 7`
- `ITEE_AVANDRA_SIDE_CONFLICT = 4`
- Validation result:
- `python -m pytest tests/test_strategy_blueprint_v2_fusion.py tests/test_strategy_blueprint_v2_runtime_shadow.py -q` → `28 passed`
- `python -m py_compile core/strategy_blueprint_v2/fusion.py tests/test_strategy_blueprint_v2_fusion.py` → پاس
- بازپخش سریع و ممیزی‌دار یک‌ماهه `USDJPY` هر دو کامل اجرا شدند.
- Changed files:
- `core/strategy_blueprint_v2/fusion.py`
- `tests/test_strategy_blueprint_v2_fusion.py`
- `task_manager/index.md`
- Follow-up or blocker:
- گره اصلی بعدی دیگر پنهان نیست: `Wall Hunter` روی خوشه‌های واقعی هنوز مسیر قوی نمی‌سازد و `ITEE` نیز در `Avandra SET-READY` های زیادی روی `ITEE_UNCERTAIN` می‌ماند. دور بعد باید مستقیم روی همین دو ریشه برود.
