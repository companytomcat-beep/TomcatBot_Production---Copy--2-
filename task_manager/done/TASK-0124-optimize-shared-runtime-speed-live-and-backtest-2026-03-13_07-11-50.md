- ID: TASK-0124
- Title: Optimize shared runtime speed across live engine and backtest
- Status: done
- Priority: high
- Dependencies: [TASK-0122, TASK-0123]
- Created At: 2026-03-13 07:11:49
- Updated At: 2026-03-13 08:25:40

## Summary
Optimize the shared hot paths that are used by live runtime, dry-run pipeline, and backtest without changing trading decisions. The focus is on repeated dataframe copies, repeated multi-timeframe slicing, repeated indicator recomputation, and heavy optional diagnostics around the same execution path.

## Done Criteria
- [x] Record baseline speed measurements before any optimization.
- [x] Measure live-cycle timing on representative symbols and active configuration.
- [x] Measure backtest timing on at least one short window and one realistic window.
- [x] Identify the slowest shared code paths with timing evidence.
- [x] Implement only safe speed optimizations that do not change decision logic.
- [x] Compare speed before and after optimization and record the delta.
- [x] Verify that signal detection quality does not degrade after optimization.
- [x] Verify that scheduling, order filtering, and trade-management behavior do not change unexpectedly.
- [x] Confirm that backtest summary metrics remain equal or within an explicitly accepted tolerance.
- [x] Confirm that live runtime decisions on the same frozen input remain equal before and after optimization.
- [x] Write a short validation note that states optimization did not reduce execution quality.

## Output / Changed Files
- core/strategy_blueprint/runtime_bridge.py
- main.py
- main_dry_run_pipeline.py
- backtest/run_backtest.py
- tests/test_strategy_blueprint_runtime_bridge.py
- docs/task0124_shared_runtime_speed_validation.md
- backtest/output/benchmarks/speed_baseline_pre.json
- backtest/output/benchmarks/speed_baseline_post.json
- backtest/output/benchmarks/task0124_compare.json
- backtest/output/benchmarks/task0124_run_metrics.json

## Execution Notes
- Scope اجرا شد روی مسیر مشترک `main.py`، `main_dry_run_pipeline.py` و `backtest/run_backtest.py`.
- هات‌اسپات‌ها: برش تکراری داده چندتایم‌فریم، نرمال‌سازی تکراری ستون زمان، و استخراج تکراری تنظیمات ثابت نماد در حلقه داغ بک‌تست.
- بهینه‌سازی‌ها صرفاً روی کش و مسیر داده اعمال شد؛ منطق سیگنال/فیلتر/اجرا تغییر نکرد.
- اعتبارسنجی:
- `python -m pytest -q` => `355 passed`
- مقایسه سرعت قبل/بعد در `backtest/output/benchmarks/*`
- یادداشت نهایی: `docs/task0124_shared_runtime_speed_validation.md`

