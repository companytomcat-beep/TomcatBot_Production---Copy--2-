# TASK-0283 — تکمیل فاز ۴ (تجزیه بک‌تست) و بخشی از فاز ۵

- ID: TASK-0283
- Title: backtest engine split (phase 4) + test rename (phase 5)
- Status: done
- Priority: high
- Dependencies: [TASK-0282, refactor commit 601c1eb]
- Created At: 2026-06-04 12:39:35
- Updated At: 2026-06-04 12:39:35

## Summary
ادامه پلن معماری پس از توقف کاربر: فاز ۰–۳ قبلاً تمام بود؛ فاز ۴ فقط بهینه‌سازی داشت. استخراج `backtest/engine/` و rename تست‌های fusion انجام شد.

## معیار اتمام
- [x] `backtest/engine/broker.py` با `BacktestBroker` و `PendingOrder`
- [x] `backtest/engine/loader.py` + `metrics.py`
- [x] re-export از `run_backtest` برای سازگاری تست‌ها
- [x] 361 تست سبز
- [x] rename `test_strategy_blueprint_v2_*` → `test_strategy_blueprint_fusion_*`
- [ ] `timeline.py` / `simulator.py` — عمداً به تسک بعدی موکول شد

## خروجی / فایل‌های تغییرکرده
- `backtest/engine/broker.py`, `loader.py`, `metrics.py`, `__init__.py`
- `backtest/run_backtest.py` (~۳۵۰۰ خط، از ~۴۸۰۰)
- `tools/extract_backtest_broker.py`, `tools/extract_backtest_loader.py`
- `tests/test_strategy_blueprint_fusion*.py` (rename)
- `documentation/project/cleanup-inventory.md`

## گزارش نهایی
**وضعیت فازها:** ۰–۳ کامل؛ ۴ تا حد broker/loader/metrics کامل؛ حلقه شبیه‌سازی و گزارش هنوز در `run_backtest.py`. فاز ۵: rename تست انجام شد؛ به‌روزرسانی عمیق `documentation/strategy/11-*.md` و `14-*.md` باقی است.

**بررسی:** `python -m pytest tests -q` → 361 passed؛ `import main` → OK.

**گام بعدی:** استخراج `timeline.py` (ساخت `time_index`) و `simulator.py` (حلقه اصلی)؛ اختیاری `live/execution_pipeline.py`؛ بنچمارک قبل/بعد در `pipeline-benchmarks.md`.
