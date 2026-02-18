# Scoring System Discovery Report (TomcatBot)

## SECTION 1 — Entry Points

### A) Core scoring entry
- `signal_layers/signal_generator.py:146` — `generate_signals(symbol, df)`
  - نقطه شروع عملی امتیازدهی سیگنال (ساخت کاندید BUY/SELL + محاسبه Technical Score).
- `ai_engine/scoring_matrix.py:37` — `apply_contextual_scoring(...)`
  - مرحله دوم امتیازدهی (Context/Macro + تصمیم `allowed`).

### B) Supporting scoring/gating functions
- `ai_engine/scoring_matrix.py:5` — `_weighted_technical_score(...)`
- `ai_engine/context_processor.py:148` — `compute_dxy_context_adjustment(...)`
- `ai_engine/volatility_analyzer.py:5` — `analyze_volatility(...)`
- `signal_layers/entry_validator.py:6` — `calculate_displacement_velocity(...)`
- `signal_layers/sweep_detector.py:82` — `check_liquidity_sweep(...)`
- `signal_layers/sweep_detector.py:172` — `collect_sweep_candidates(...)`
- `signal_layers/time_filters.py:6` — `is_trading_allowed(...)`
- `core/economic_calendar.py:251` — `evaluate_news_filter(...)`
- `core/mtf_utils.py:841` — `filter_signals_by_trend(...)`
- `core/signal_dedup.py:111` — `apply_signal_dedup(...)`

### C) Runtime call-sites (real execution path)
- Live: `main.py:644` → `generate_signals(...)`
- Live: `main.py:645` → `filter_signals_by_trend(...)`
- Live: `main.py:649` → `apply_signal_dedup(...)`
- Dry-run: `main_dry_run_pipeline.py:77` → `generate_signals(...)`
- Dry-run: `main_dry_run_pipeline.py:78` → `filter_signals_by_trend(...)`
- Backtest: `backtest/run_backtest.py:1632` → `generate_signals(...)`
- Backtest: `backtest/run_backtest.py:1772` → `filter_signals_by_trend(...)`
- Backtest: `backtest/run_backtest.py:1776` → `apply_signal_dedup(...)`

---

## SECTION 2 — Execution Flow

### Flow from signal creation to ACCEPT/REJECT
1. `generate_signals(...)` starts in `signal_layers/signal_generator.py:146`.
2. Early hard gates before scoring:
   - News gate: `evaluate_news_filter(...)` in `signal_layers/signal_generator.py:458`.
   - Time-session gate: `is_trading_allowed()` in `signal_layers/signal_generator.py:497`.
   - If blocked => returns empty signal list immediately (`signal_layers/signal_generator.py:494`, `signal_layers/signal_generator.py:499`).
3. Market context preparation:
   - Structure/swings: `identify_swings`, `detect_structure` (`signal_layers/signal_generator.py:434-435`).
   - Volatility regime: `analyze_volatility(...)` (`signal_layers/signal_generator.py:515`).
   - Liquidity pools: `find_equal_levels(...)` (`signal_layers/signal_generator.py:529`).
   - FVG ranking: `gap_engine.rank_fvgs(...)` (`signal_layers/signal_generator.py:538`).
4. Sweep candidate generation:
   - BUY side: `collect_sweep_candidates(... direction='bearish')` (`signal_layers/signal_generator.py:583`).
   - SELL side: `collect_sweep_candidates(... direction='bullish')` (`signal_layers/signal_generator.py:865`).
5. Per-candidate technical scoring (BUY and SELL symmetric):
   - Base score + feature increments (`signal_layers/signal_generator.py:643-679` for BUY, `signal_layers/signal_generator.py:927-963` for SELL).
6. Local threshold gate:
   - Reject if `score < score_threshold` (`signal_layers/signal_generator.py:697`, `signal_layers/signal_generator.py:981`).
7. Contextual scoring:
   - `apply_contextual_scoring(...)` (`signal_layers/signal_generator.py:720` BUY, `signal_layers/signal_generator.py:1004` SELL).
   - Accept only if `ctx.allowed == True`, else `AI_CONTEXT_REJECTED`.
8. Final signal object append (local ACCEPT):
   - BUY append: `signal_layers/signal_generator.py:771` and fallback path `signal_layers/signal_generator.py:808`.
   - SELL append: `signal_layers/signal_generator.py:1056` and fallback path `signal_layers/signal_generator.py:1093`.
9. Post-score upstream filters in pipeline:
   - MTF trend/entry/liquidity gate: `core/mtf_utils.py:841`.
   - Dedup cooldown gate: `core/signal_dedup.py:111`.
10. Only remaining signals continue toward execution-level checks (validation/risk/execution).

---

## SECTION 3 — Scoring Factors Table

| Factor Name | File | Function | Score Range | Description |
|---|---|---|---|---|
| Base Sweep Score | `signal_layers/signal_generator.py` | `generate_signals` | `+40` ثابت | امتیاز پایه برای کاندید sweep. |
| Volume Confirmation | `signal_layers/signal_generator.py` + `signal_layers/sweep_detector.py` | `generate_signals` / `volume_confirmation` | `+20` یا `0` | اگر حجم sweep/return >= `1.2 * MA20(volume)` باشد. |
| Displacement Velocity | `signal_layers/signal_generator.py` + `signal_layers/entry_validator.py` | `generate_signals` / `calculate_displacement_velocity` | `+25` یا `0` | اگر نسبت بدنه کندل برگشتی به میانگین بدنه >= `1.5` باشد. |
| FVG Overlap | `signal_layers/signal_generator.py` + `analytic_layers/gap_engine.py` | `generate_signals` / `rank_fvgs` | `+15` یا `0` | همپوشانی با FVG هم‌جهت. |
| Volume-Price Divergence | `signal_layers/signal_generator.py` + `signal_layers/sweep_detector.py` | `generate_signals` / `analyze_volume_price_divergence` | `+5` یا `0` | اگر `divergence_score >= 0.75` باشد. |
| Inducement Swept (local bonus) | `signal_layers/signal_generator.py` | `generate_signals` | `+10` یا `0` | اگر inducement قبل از sweep اصلی گرفته شده باشد. |
| Dynamic Weighted Technical | `ai_engine/scoring_matrix.py` | `_weighted_technical_score` | تقریبی `0..100+` | ترکیب وزنی فاکتورهای `trend/volume/liquidity`؛ خروجی هیچ‌وقت کمتر از `fallback_score` نمی‌شود (`max`). |
| DXY Context Adjustment | `ai_engine/context_processor.py` + `ai_engine/scoring_matrix.py` | `compute_dxy_context_adjustment` / `apply_contextual_scoring` | `[-strength, +strength]` | بایاس DXY روی BUY/SELL جفت‌های USD (پیش‌فرض strength=5). |
| Inducement Context Boost | `ai_engine/scoring_matrix.py` | `apply_contextual_scoring` | `+15` یا `0` | تقویت context اگر `inducement_swept=True`. |
| Volatility Regime Influence | `ai_engine/volatility_analyzer.py` + `ai_engine/scoring_matrix.py` | `analyze_volatility` / `apply_contextual_scoring` | مستقیم امتیاز نمی‌دهد؛ threshold را تغییر می‌دهد | تعیین regime (`QUIET/NORMAL/VOLATILE`) و تغییر required score + SL buffer. |

### Notes on score scale
- Local technical score در `generate_signals` می‌تواند از 100 بیشتر شود (سقف سخت در همان تابع ندارد).
- سپس در Context Layer تصمیم نهایی با `required_score` گرفته می‌شود.

---

## SECTION 4 — Thresholds and Gates

### A) Scoring thresholds
- `strategy.score_threshold`
  - محل: `config/config.yaml:62` (فعال فعلی = `65`)
  - fallback در کد: `signal_layers/signal_generator.py:335-338` (fallback `60`, clamp به `0..100`)
  - اثر: اگر امتیاز تکنیکال کمتر باشد => رد (`SCORE_BELOW_THRESHOLD`).

- Context required score by regime
  - محل: `ai_engine/scoring_matrix.py:62-69`
  - مقادیر:
    - `QUIET => 70`
    - `NORMAL => 75`
    - `VOLATILE => 80`
  - اثر: شرط نهایی `allowed = final >= required_score` (`ai_engine/scoring_matrix.py:72`).

### B) Feature-level thresholds
- Volume confirmation multiplier: `1.2`
  - `signal_layers/sweep_detector.py:7`
- Displacement ratio threshold: `1.5`
  - `signal_layers/entry_validator.py:37`
- Divergence threshold: `0.75`
  - `signal_layers/sweep_detector.py:74`

### C) Non-score gates affecting acceptance
- News gate:
  - `strategy.news_filter_enabled` (`config/config.yaml:68`), `fail_mode` (`config/config.yaml:69`), `window` (`config/config.yaml:70`)
  - `core/economic_calendar.py:251` + block logic at `signal_layers/signal_generator.py:487-494`

- Time gate:
  - `signal_layers/time_filters.py:6`
  - با `trading_sessions.ignore_time_filters: true` در `config/config.yaml:107` عملاً bypass می‌شود.

- Sweep freshness gate:
  - `strategy.sweep_signal_max_age_bars: 6` (`config/config.yaml:49`)
  - stale rejection in `signal_layers/signal_generator.py:603-621` and `signal_layers/signal_generator.py:886-904`.

- MTF gate:
  - `core/mtf_utils.py:841`
  - رد با دلایل: `MTF_TREND_NEUTRAL`, `MTF_DIRECTION_MISMATCH`, `ENTRY_STRUCTURE_GATE_FAIL`, `LIQUIDITY_CONTEXT_GATE_FAIL`.

- Entry structure confirmation parameters:
  - `entry_structure_confirm_lookback_bars: 10` (`config/config.yaml:50`)
  - مصرف در `core/mtf_utils.py:591-611`, `core/mtf_utils.py:818-827`.

- Liquidity proximity gate:
  - `liquidity_proximity_atr_mult: 0.5` (`config/config.yaml:52`)
  - مصرف در `core/mtf_utils.py:622`, `core/mtf_utils.py:725-733`.

- Dedup gate:
  - `signal_dedup_enabled: false` (`config/config.yaml:63`)
  - اگر روشن شود: cooldown `12` bar (`config/config.yaml:64`, `core/signal_dedup.py:120`).

---

## SECTION 5 — Final Decision Logic

### 5.1 Local decision (inside scoring engine)
File: `signal_layers/signal_generator.py`

A candidate is ACCEPTED (as a `Signal` object) only if all below pass:
1. News gate passes.
2. Time gate passes.
3. Sweep candidate is not stale.
4. `technical_score >= score_threshold`.
5. SL/TP build succeeds (`_build_buy_levels` / `_build_sell_levels`).
6. If contextual scoring exists: `ctx.allowed == True`; otherwise technical-only fallback path accepts.

Append points (actual ACCEPT write):
- BUY: `signal_layers/signal_generator.py:771` or `signal_layers/signal_generator.py:808`
- SELL: `signal_layers/signal_generator.py:1056` or `signal_layers/signal_generator.py:1093`

### 5.2 Pipeline decision (post-score acceptance)
After `generate_signals`, signal can still be REJECTED upstream:
1. `filter_signals_by_trend(...)` in `core/mtf_utils.py:841`.
2. `apply_signal_dedup(...)` in `core/signal_dedup.py:111`.

Live path reference:
- `main.py:644` → generate
- `main.py:645` → MTF gate
- `main.py:649` → dedup

Backtest path reference:
- `backtest/run_backtest.py:1632` → generate
- `backtest/run_backtest.py:1772` → MTF gate
- `backtest/run_backtest.py:1776` → dedup

---

## SECTION 6 — Problems and Risks

1. **Dual-threshold ambiguity**
   - Local threshold (`score_threshold`) + contextual `required_score` both gate acceptance.
   - مسیر تصمیم نهایی پیچیده و برای تحلیل رفتار دشوار است.

2. **Fallback mismatch risk (60 vs 70 default)**
   - `StrategyConfig` default is `70` (`core/config_loader.py:31`),
   - but `generate_signals` fallback is `60` (`signal_layers/signal_generator.py:335-337`).
   - اگر config ناقص/نامعتبر شود، رفتار قابل‌انتظار ممکن است تغییر کند.

3. **Weighted scoring cannot penalize weak factors**
   - `_weighted_technical_score` از `max(fallback, weighted)` استفاده می‌کند (`ai_engine/scoring_matrix.py:34`).
   - یعنی وزن‌دهی پویا فقط می‌تواند بهتر کند، نه سخت‌گیرتر.

4. **Context failure becomes permissive fallback**
   - اگر `apply_contextual_scoring` exception بدهد، `ctx=None` و سیگنال با امتیاز تکنیکال پذیرفته می‌شود (`signal_layers/signal_generator.py:730-733`, `signal_layers/signal_generator.py:794-819`, `signal_layers/signal_generator.py:1014-1017`, `signal_layers/signal_generator.py:1079-1104`).

5. **Artificial liquidity fallback still active in current config**
   - fallback مصنوعی `1.01x/0.99x` در `signal_layers/signal_generator.py:420`, `signal_layers/signal_generator.py:430`.
   - و mode فعلی `LEGACY` است (`config/config.yaml:51`).

6. **Regime mismatch risk**
   - `volatility_analyzer` ممکن است `EXTREME` بدهد (`ai_engine/volatility_analyzer.py:32`)،
   - اما scoring_matrix فقط `QUIET/NORMAL/VOLATILE` را map می‌کند (`ai_engine/scoring_matrix.py:64-69`).

7. **Score normalization ambiguity**
   - technical score می‌تواند >100 شود ولی threshold local تا 100 clamp شده است؛ مقیاس نهایی کاملاً یکدست نیست.

8. **Broad exception catches in scoring path**
   - در چند نقطه با `except Exception` fallback انجام می‌شود؛ تحلیل ریشه‌ای رفتار سخت‌تر می‌شود.

9. **Time filter effectively bypassed by current config**
   - `ignore_time_filters=true` (`config/config.yaml:107`) باعث حذف یک گیت مهم زمانی شده است.

10. **Final signal acceptance spans multiple modules**
   - بخشی از rejectها بعد از scoring انجام می‌شود (MTF/dedup)، بنابراین فقط نگاه به `confidence_score` برای فهم نتیجه کافی نیست.

---

## 10-line Summary (Simple)
1. سیستم امتیازدهی فعلی چندمرحله‌ای است و فقط یک threshold ساده نیست.
2. مرحله اول در `generate_signals` امتیاز تکنیکال را از sweep/volume/displacement/FVG/divergence می‌سازد.
3. مرحله دوم در `apply_contextual_scoring` با DXY و regime تصمیم `allowed` می‌دهد.
4. بعد از این هم MTF gate و dedup می‌توانند سیگنال را رد کنند.
5. بنابراین ACCEPT نهایی در عمل حاصل چند گیت متوالی است.
6. از نظر قابلیت اطمینان، مسیر اجرا قابل رهگیری است ولی شفافیت تصمیم نهایی متوسط است.
7. بزرگ‌ترین ابهام، همزمان بودن threshold محلی و threshold کانتکست است.
8. fallback امتیاز 60 در خود signal_generator با default 70 مدل config ناهمخوان است.
9. در خطای context، سیستم به حالت permissive می‌رود و ممکن است سیگنال ضعیف‌تر عبور کند.
10. بزرگ‌ترین ضعف فعلی: منطق چندلایه + fallbackهای نرم که explainability را پایین می‌آورد.
