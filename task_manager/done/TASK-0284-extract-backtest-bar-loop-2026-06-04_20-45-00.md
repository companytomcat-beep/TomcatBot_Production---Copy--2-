# TASK-0284 — استخراج حلقه شبیه‌سازی بک‌تست

- ID: TASK-0284
- Title: extract backtest bar simulation loop
- Status: done
- Priority: high
- Dependencies: [TASK-0283]
- Created At: 2026-06-04 20:45:00
- Updated At: 2026-06-04 20:45:00

## Summary
حلقه اصلی شبیه‌سازی (~۱۳۰۰ خط) از run_backtest به bar_loop منتقل شد.

## خروجی
- backtest/engine/bar_loop.py (~۱۴۰۰ خط)
- backtest/engine/runtime_config.py
- backtest/engine/sim_env.py
- backtest/engine/backtest_helpers.py
- backtest/engine/blueprint_stats.py
- run_backtest.py ~۲۰۰۰ خط (قبلاً ~۳۴۰۰)

## گزارش نهایی
362 تست سبز. گام بعدی: باریک‌تر کردن run_backtest (گزارش/خروجی)، بنچمارک، مستندات استراتژی، اختیاری execution_pipeline زنده.
