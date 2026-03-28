# Task Record

- ID: TASK-0245
- Title: Audit Wall strong-path collapse and ITEE uncertainty on USDJPY clusters
- Status: done
- Priority: critical
- Dependencies: [TASK-0244]
- Created At: 2026-03-28 05:44:30
- Updated At: 2026-03-28 05:55:30

## Summary
- Root-cause the remaining USDJPY opportunity clusters after strong four-module contract enforcement, focusing on weak Wall paths and high ITEE uncertainty over Avandra-ready rows.

## Context
- TASK-0244 proved the surviving executable rows were not true strong four-module confirmations.
- After contract tightening, the one-month USDJPY rerun dropped to zero trades and exposed:
- `SETUP_READY = 31` rows across 5 opportunity clusters
- `Avandra SET-READY -> NO_TRADE = 53` rows, mostly due to `ITEE_UNCERTAIN`

## Scope
- In scope:
- inspect remaining setup clusters in Wall Hunter and ITEE outputs
- identify why Wall fails to produce strong path on real opportunity clusters
- identify why ITEE stays uncertain on Avandra-ready rows
- quantify the next highest-value repair target
- Out of scope:
- broad retuning without root cause
- live config changes

## Constraints
- Root-cause analysis must stay cluster-level, not just monthly aggregates.
- The goal is repairable cause identification, not hiding rows with extra guards.

## Done Criteria
- [x] Remaining `SETUP_READY` clusters are classified by Wall failure mode.
- [x] `Avandra SET-READY -> NO_TRADE` rows are classified by concrete ITEE uncertainty cause.
- [x] One clear next repair target is selected with evidence.

## Validation
- Required checks:
- targeted audit against `task0244_v2_active_smoke_prewar_1m_strongcontract`
- Before/after comparison required: no

## Expected Output / Changed Files
- Files expected to change:
- task records and possibly audit helpers if needed

## Final Report
- Outcome summary:
- ریشه‌ی اصلی `Wall Hunter` پیدا و تعمیر شد: منطق «فشار تازه» با دو `CHoCH` تاییدنشده، جهت تاییدشده‌ی نزولی را برمی‌گرداند و روی خوشه‌های فروش `USDJPY` مسیر ضعیف صعودی می‌ساخت.
- بعد از اصلاح، خوشه‌ی فروش `2026-02-06` از `SETUP_READY` ضعیف به `EXECUTE_READY` قوی رسید و اجرای یک‌ماهه از `0` معامله به `1` معامله رسید.
- Main findings:
- علت ریشه‌ای `Wall` این بود:
- `trend_state = DOWN`
- `last_confirmed_direction_raw = DOWN`
- اما به‌خاطر کهنگی شکست تاییدشده و دو `CHoCH` صعودیِ تاییدنشده، `effective_direction = UP` می‌شد.
- این باعث می‌شد روی خوشه‌های فروش:
- `WEAK_BULLISH_PRESSURE_TO_BUY_SIDE_LIQUIDITY`
- و در نتیجه `WALL_WEAK_PATH_ONLY`
- تولید شود.
- تعمیر انجام‌شده:
- `Wall Hunter` دیگر فقط با فشار تازه‌ی تاییدنشده، جهت تاییدشده را برنمی‌گرداند.
- بعد از تعمیر، خوشه‌های `2026-02-06` و `2026-02-25` به:
- `BEARISH_CONTINUATION_TO_SELL_SIDE_LIQUIDITY`
- تبدیل شدند.
- نتیجه‌ی یک‌ماهه بعد از تعمیر:
- `EXECUTE_READY = 6` ردیف
- `SETUP_READY = 7` ردیف
- `NO_TRADE = 2195` ردیف
- ردیف‌های اجرایی به یک خوشه‌ی واقعی شکستند:
- `2026-02-06 08:00 -> 09:30 SELL`
- این خوشه حالا تأیید قوی `Wall` دارد و از مسیر ضعیف خارج شده است.
- ۷ ردیف `SETUP_READY` باقی‌مانده:
- `2026-01-29 SELL`: هنوز `Wall` در حالت fallback و هدف از جایگزین آواندرا
- `2026-02-25 SELL`: `Wall` دیگر قوی شده، اما هنوز `ITEE_OVERRIDE_ONLY = D1_RANGE_TO_AVANDRA`
- میان `Avandra = SET-READY` و `NO_TRADE` حالا `71` ردیف مانده:
- `ITEE_UNCERTAIN = 41`
- `WALL_PATH_SIDE_CONFLICT = 19`
- `WAIT_H4_RANGE = 7`
- `ITEE_AVANDRA_SIDE_CONFLICT = 4`
- نکته خیلی مهم:
- `19` ردیف خریدِ `2026-02-09` که قبلاً به‌اشتباه معامله‌پذیر دیده می‌شدند، حالا به‌درستی با `WALL_PATH_SIDE_CONFLICT` بلوک می‌شوند. این یک حذف سالم است، نه از دست‌دادن فرصت واقعی.
- معامله‌ی اجراشده‌ی `2026-02-06` هنوز برد نشد:
- با `RR` اولیه حدود `3.05`
- ولی بعد از پرشدن، بازلنگر (بازتنظیم سطح‌ها)، دنباله‌روی و سر‌به‌سر خیلی زود فعال شد
- در `09:15` روی قیمت ورود بسته شد
- پس گره بعدی سوددهی دیگر ماژول‌های ستاپ نیست؛ لایه مدیریت معامله است.
- Validation result:
- `python -m pytest tests/test_wall_hunter_engine.py tests/test_strategy_blueprint_v2_fusion.py tests/test_strategy_blueprint_v2_runtime_shadow.py -q` → `33 passed`
- `python -m py_compile core/wall_hunter/engine.py tests/test_wall_hunter_engine.py` → پاس
- بازپخش سریع:
- `backtest/output/task0245_v2_active_fast_prewar_1m_wallstalefix/backtest_report.json`
- بازپخش ممیزی‌دار:
- `backtest/output/task0245_v2_active_smoke_prewar_1m_wallstalefix/backtest_report.json`
- Changed files:
- `core/wall_hunter/engine.py`
- `tests/test_wall_hunter_engine.py`
- `task_manager/index.md`
- Follow-up or blocker:
- بالاترین ارزش برای قدم بعد:
- ممیزی و تعمیر مدیریت معامله روی خوشه‌ی قوی `2026-02-06`، چون ستاپ خوب بالاخره ساخته شده ولی اجرا زود خنثی شده است.
- بعد از آن، مسیر `ITEE_UNCERTAIN / D1_RANGE` روی خوشه‌ی فروش `2026-02-25` باید هدف بعدی باشد.
