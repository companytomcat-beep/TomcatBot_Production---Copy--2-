# TASK-0280 — ادغام پکیج v2، حذف لایه‌های قدیمی، به‌روزرسانی مستندات

- ID: TASK-0280
- Title: Merge blueprint v2 into strategy_blueprint; remove signal/analytic layers
- Status: done
- Priority: critical
- Dependencies: [TASK-0279]
- Created At: 2026-06-03 23:15:00
- Updated At: 2026-06-03 23:15:00

## Summary
ادغام `strategy_blueprint_v2` در `core/strategy_blueprint`، حذف `signal_layers` و `analytic_layers`، انتقال توابع موردنیاز MTF/guardian به ماژول‌های blueprint، به‌روزرسانی مستندات fusion.

## Validation
- `python -m pytest tests -q` → **357 passed**
- `import main` + `generate_runtime_signals` / `generate_blueprint_signals_v2` → OK

## گزارش نهایی

### ادغام پکیج
- فایل‌های v2 به `core/strategy_blueprint/`: `fusion_runtime.py`, `fusion_contracts.py`, `fusion_telemetry.py`, `fusion.py`, `adapters.py`, `scenario_pack.py`, `raw_scenario_pack.py`
- پوشه `core/strategy_blueprint_v2/` حذف شد
- importها در تست‌ها، ابزارها و `runtime_bridge` به‌روز شد

### حذف لایه‌های legacy
- حذف `signal_layers/` و `analytic_layers/`
- جایگزین: `market_structure.py`, `liquidity_levels.py`, `liquidity_sweep.py`
- به‌روزرسانی: `core/mtf_utils.py`, `execution_layer/trade_guardian.py`

### مستندات
- `documentation/strategy_review/03-blueprint-fusion-runtime.md` (جدید)
- `PROJECT_MAP.md`, `documentation/strategy_review/README.md`, `main.py` docstring

### تست‌ها
- `test_liquidity.py` فقط EQH/EQL (تست FVG legacy حذف شد — ۲ تست کمتر، کل مجموعه سبز)
