# موجودی پاک‌سازی نهایی (مرحله ۴)

تاریخ بررسی: 2026-06-03  
شاخه: `cursor` — مسیر فعال فقط blueprint v2 (`v2_active`)

## وضعیت کد اجرایی

| بررسی | نتیجه |
|--------|--------|
| import به `signal_layers` / `analytic_layers` / `strategy_blueprint_v2` | **هیچ** در `.py` فعال |
| فایل‌های v1 blueprint (`orchestrator`, `conflict_rules`, `state_machine`) | **حذف شده** |
| `pytest tests` | 357 passed (پیش از تست‌های ساختاری جدید) |
| import زنده `main` + blueprint | OK |

---

## پوشه‌ها — نگه دار / آرشیو / حذف پیشنهادی

### فعال (نگه دار)

| پوشه | نقش |
|------|-----|
| `core/` | موتور، ماژول‌ها، blueprint fusion |
| `execution_layer/` | guardian، زمان، dry executor |
| `backtest/` | شبیه‌سازی |
| `config/` + `config/profiles/` | تنظیمات |
| `data_layers/` | `market_fetcher` |
| `dashboard/` | پنل وب |
| `tests/` | رگرسیون |
| `tools/` | گیت، ممیزی، گزارش (بدون `tools/archive` در اجرای روزانه) |
| `documentation/operations/` | گیت، runbook، baseline، پروتکل |
| `documentation/strategy/` | مستند راهبرد فارسی (مسیر فعال) |
| `utils/`, `typings/` | کمکی / stub MT5 |

### آرشیو (نگه دار، بدون حذف)

| پوشه | نقش |
|------|-----|
| `config/archive/` | پروفایل و اسنپ‌شات قدیمی |
| `documentation/archive/` | legacy، گزارش‌ها، taskboard، phase |
| `tools/archive/` | ابزار shadow gap v1 vs v2 |
| `task_manager/done/` | تاریخچه تسک (متادیتا) |

### محلی / تولیدی (gitignore — حذف از دیسک اختیاری)

| پوشه | توصیه |
|------|--------|
| `backtest/output/`, `logs/`, `venv/` | نگه در gitignore؛ پاک محلی OK |
| `data_history/` (~105 فایل) | داده تاریخی؛ نگه اگر بک‌تست آفلاین لازم است |
| `runtime/` (~42 فایل) | state و گزارش محلی — **پیشنهاد:** گسترش `.gitignore` به کل `runtime/` |
| `.pytest_cache/`, `.obsidian/` | کش / IDE — ignore و حذف از track |

### حذف‌شده (دیگر برنگردان)

- `signal_layers/`, `analytic_layers/`, `core/strategy_blueprint_v2/`, `ai_engine/`

### مشکوک / کهنه در مستندات (نه در کد)

| مورد | اقدام پیشنهادی |
|------|----------------|
| `documentation/PROJECT_CLEANUP.md` | آرشیو یا بازنویسی (ساختار 2026-02) |
| `documentation/strategy/03-blueprint-orchestrator-and-state-machine.md` | برچسب «تاریخی»؛ مرجع فعال: `03-blueprint-fusion-runtime.md` |
| `documentation/strategy/11-*.md`, `14-*.md` | به‌روز مسیر fusion |
| `documentation/project/feature-catalog.md` | workflow واقعی v2 |
| `helpers/`, `scripts/`, `reports/` در PROJECT_CLEANUP | وجود ندارند — فقط اصلاح doc |

---

## ماژول‌های کد — مرده یا قطع سیم

| ماژول | استفاده در live/backtest | توصیه مرحله ۴ |
|--------|---------------------------|----------------|
| `core/economic_calendar.py` | فقط `tests/test_news_filter_fail_modes.py` | حذف یا اتصال به `main` اگر فیلتر خبر لازم است |
| `data_engine.is_news_blocking` | **بدون فراخوانی** از `main.py` | با تصمیم محصول: wire یا حذف API |
| `execution_layer/risk_manager.py` | فقط `tests/test_risk_manager.py`؛ live از `position_sizing` | آرشیو یا حذف |
| `utils/logger_setup.py` | بدون import | حذف |
| `tools/debug_signal.py`, `debug_velocity.py` | دستی | `tools/archive/` یا README کوتاه |

**باگ ساختاری (رفتاری):** `config.yaml` کلید `news_filter_enabled` دارد ولی `main.py` فیلتر خبر را صدا نمی‌زند — ربات بدون گیت خبر اقتصادی live اجرا می‌شود (مگر جای دیگر).

---

## هم‌پوشانی (عمدی — حذف نکن بدون طراحی)

| موضوع | توضیح |
|--------|--------|
| `telemetry.py` vs `fusion_telemetry.py` | audit شمعی vs snapshot سیگنال |
| `market_structure` (blueprint) vs `wall_hunter/structure` | MTF/guardian vs Wall module |
| `core/orchestrator.py` | حلقه اسکن — **نه** blueprint v1 |

---

## باگ ساختاری: UTF-8 BOM

چند فایل در `core/` (از جمله `data_bundle.py` و کل `sl_finder_ghost/`) با **BOM** ذخیره شده بودند — `ast.parse` و بعضی ابزارها را می‌شکند. تست `test_no_utf8_bom_in_core_python_sources` این را قفل می‌کند؛ BOMها strip شدند.

---

## تست‌های ساختاری اضافه‌شده

فایل: `tests/test_project_structure_hygiene.py`

- اسکن نبود import legacy در درخت کد فعال
- import ماژول‌های اصلی blueprint
- نگاشت `v1` / `v2_shadow` → `v2_active`
- کش `data_bundle` (رگرسیون باگ `_bundle_tf_cache_get`)
- عدم import دایره‌ای `__init__` → `fusion_runtime`

---

## اولویت اجرای مرحله ۴ — انجام شد (2026-06-04)

1. [x] `.gitignore`: `.obsidian/`, `runtime/*` (به‌جز `runtime/README.md`)؛ untrack از git
2. [x] به‌روزرسانی `documentation/strategy` و `documentation/project/feature-catalog.md`
5. [x] ادغام `docs/` + `documentation/` → درخت واحد `documentation/` (2026-06-04)
3. [x] آرشیو `economic_calendar`، `risk_manager`؛ حذف API خبر تکراری از `data_engine`؛ حذف تست‌های یتیم
4. [x] آرشیو `tools/debug_*`؛ حذف `utils/logger_setup.py`
5. [x] rename تست‌های `test_strategy_blueprint_v2_*` → `test_strategy_blueprint_fusion_*`
