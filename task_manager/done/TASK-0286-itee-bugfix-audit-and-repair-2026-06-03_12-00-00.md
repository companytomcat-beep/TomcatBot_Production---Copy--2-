# TASK-0286 — ITEE Bug Fix Audit and Repair

- ID: TASK-0286
- Title: ITEE bug fix audit and repair (B1–B6, M1–M8)
- Status: done
- Priority: critical
- Dependencies: [TASK-0285]
- Created At: 2026-06-03 12:00:00
- Updated At: 2026-06-03 14:30:00

## Summary
رفع باگ‌های اساسی و جزئی ماژول ITEE و اتصال آن به فیوژن طبق پلن تأییدشده.

## Done Criteria
- [x] B1–B6 رفع شده
- [x] M1–M8 رفع یا مستند
- [x] pytest سبز (78 تست مرتبط)
- [x] گزارش نهایی

## Final Report

### Outcome summary
همه باگ‌های شناسایی‌شده در پلن ITEE رفع شدند. منطق جهت، choppy، TES، hint آواندرا و کیفیت داده یکدست شد.

### Main findings
- **B1/B4:** `resolve_direction_side` حالا از `combined_bias` استفاده می‌کند؛ روند و پول‌بک جهت D1/H4 می‌دهند.
- **B2:** choppy → `BLOCKED` / `ITEE_CHOPPY`.
- **B3:** override ساختاری در پول‌بک حذف شد.
- **B5:** TES = D1 40% + H4 40% + H1 20%.
- **B6:** hint آواندرا فقط با `entry_ready` و دلیل مجاز.
- **M1–M8:** synthetic flag، alignment نرم‌تر، choppy 4/5، کانفیگ `analysis_window`، `reversal_zones` در context.

### Validation result
- `pytest` مرتبط: **78 passed** (test_itee_*, fusion, blueprint_contracts)
- بک‌تست ۷ روزه: **ناموفق** — خطای موجود `NameError: _normalize_setup_type` در `bar_loop.py` (خارج از محدوده این تسک)

### Changed files
- `core/itee/mtf.py`
- `core/itee/engine.py`
- `core/itee/models.py`
- `core/itee/alignment.py`
- `core/itee/indicators.py`
- `core/strategy_blueprint/adapters.py`
- `core/strategy_blueprint/fusion_contracts.py`
- `core/strategy_blueprint/fusion_runtime.py`
- `tests/test_itee_mtf_bias.py`
- `tests/test_itee_golden_fixture.py`
- `tests/test_strategy_blueprint_fusion.py`
- `tests/test_strategy_blueprint_fusion_runtime_shadow.py`
- `documentation/strategy/15-itee-deep-dive.md`

### Follow-up or blocker
- رفع `bar_loop._normalize_setup_type` برای بک‌تست sanity (تسک جدا)
