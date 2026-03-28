- ID: TASK-0221
- Title: Run blueprint v2 lab scenarios one by one
- Status: done
- Priority: critical
- Dependencies: [TASK-0219, TASK-0220]
- Created At: 2026-03-27 09:46:18
- Updated At: 2026-03-27 09:51:23

## Summary
- Feed the synthetic scenario pack into the v2 strategy lab one by one, record the behavior of each component and the final decision, and judge whether the behavior is defensible before further backtests.

## Context
- The user correctly pointed out that the synthetic pack must be used as a lab gate before relying on backtest conclusions.
- `TASK-0219` created the scenario pack and `TASK-0220` showed that `v2` collapses to `NO_TRADE` on real windows.
- The next step is a scenario-by-scenario lab audit of the fused strategy behavior and component responsibilities.

## Scope
- In scope:
- create a lab audit tool/report for the v2 synthetic scenarios
- run each scenario and record component outputs plus final decision
- summarize whether each scenario is defensible or reveals a contract bug
- Out of scope:
- tuning historical performance
- changing live/backtest configuration

## Constraints
- Keep the lab focused on `v2` synthetic scenarios.
- No blind strategy tuning during the audit.

## Assumptions
- The existing scenario pack represents the minimum acceptable laboratory baseline for `v2`.

## Done Criteria
- [x] A repeatable lab audit runner exists.
- [x] Synthetic scenarios were executed one by one.
- [x] A readable report was produced with component-level observations.
- [x] Task manager was updated with findings and blockers.

## Validation
- Required checks:
- run the lab audit tool
- test the tool output shape
- Before/after comparison required: no

## Findings
- ابزار آزمایشگاه ساخته شد:
- `tools/blueprint_v2_lab_audit.py`
- این ابزار سناریوهای مصنوعی `v2` را دانه‌به‌دانه اجرا می‌کند و برای هر سناریو وضعیت نهایی، دلیل‌ها، و رفتار چهار جزء را ثبت می‌کند.
- آزمون ابزار و بسته سناریویی پاس شد: `14 passed`.
- خروجی آزمایشگاه تولید شد:
- `backtest/output/task0221_blueprint_v2_lab_audit/blueprint_v2_lab_audit.json`
- `backtest/output/task0221_blueprint_v2_lab_audit/blueprint_v2_lab_audit.csv`
- `backtest/output/task0221_blueprint_v2_lab_audit/blueprint_v2_lab_audit.md`
- نتیجه اصلی:
- `30` ردیف سناریو/واریانت اجرا شد.
- `30/30` رفتار قابل‌دفاع ثبت شد.
- `0` رفتار بی‌دفاع ثبت شد.

## Behavioral Judgment
- بله، این بار داده‌های شبیه‌سازی‌شده عملاً به خود استراتژی `v2` داده شد و رفتار مرحله‌ای آن دانه‌به‌دانه بررسی شد.
- از روی آزمایشگاه، مسئولیت اجزا قابل‌دفاع است:
- `ITEE` در تعارض جهت و بلاک‌های رژیمی درست رفتار می‌کند.
- `AVANDRA` در `NO_TRIGGER` و `NO_DELTA` به‌درستی جلوی اجرا را می‌گیرد.
- `Ghost` در اولویت `M15 -> H1 -> H4` و در حالت خرابی داده درست عمل می‌کند.
- `Wall Hunter` در هدف‌گذاری چندمرحله‌ای و مسیر قوی درست مصرف می‌شود.
- نتیجه مهم‌تر:
- مشکل فعلی `v2` در بک‌تست تاریخی، از سناریوهای پایه و قرارداد آزمایشگاهی‌اش نیامد.
- پس شکاف اصلی به احتمال زیاد در یکی از این سه لایه است:
- تبدیل خروجی واقعی ماژول‌ها به همان قرارداد آزمایشگاهی
- داده و پنجره‌های واقعی، مخصوصاً `ASIA_WINDOW_INSUFFICIENT_CANDLES`
- شدت بلاک‌های واقعی مثل `ITEE_UNCERTAIN` و `D1_RANGE` در داده تاریخی

## Validation Results
- `python -m pytest tests/test_blueprint_v2_lab_audit_tool.py tests/test_strategy_blueprint_v2_fusion.py tests/test_strategy_blueprint_v2_runtime_shadow.py tests/test_strategy_blueprint_v2_scenario_pack.py`
- نتیجه: `14 passed`
- `python tools/blueprint_v2_lab_audit.py --output-dir backtest/output/task0221_blueprint_v2_lab_audit`
- نتیجه: `30` ردیف، `30` قابل‌دفاع، `0` غیرقابل‌دفاع

## Expected Output / Changed Files
- Files changed:
- `tools/blueprint_v2_lab_audit.py`
- `tests/test_blueprint_v2_lab_audit_tool.py`
- `task_manager/index.md`
- this task file
- Files created:
- `backtest/output/task0221_blueprint_v2_lab_audit/blueprint_v2_lab_audit.json`
- `backtest/output/task0221_blueprint_v2_lab_audit/blueprint_v2_lab_audit.csv`
- `backtest/output/task0221_blueprint_v2_lab_audit/blueprint_v2_lab_audit.md`

## Handoff Notes
- آزمایشگاه می‌گوید منطق پایه `v2` روی سناریوهای کنترل‌شده سالم است.
- پس مرحله بعدی باید مستقیم روی «شکاف بین آزمایشگاه و داده تاریخی» برود، نه روی بازنویسی کور خود قواعد ترکیب.
