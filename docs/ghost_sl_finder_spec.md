# مستند ماژول Ghost v4.0 (پروتکل 9 گیت حد ضرر)

## هدف
این ماژول یک سیستم قطعی (Deterministic) برای محاسبه حد ضرر (SL) است.
ورودی: داده کندلی بسته‌شده H4/H1/M15 + قیمت ورود.
خروجی: بسته SL برای هر تایم‌فریم + لاگ گیت‌ها + هش تایید.

## قرارداد ورودی
- H4 حداقل 9 کندل بسته
- H1 حداقل 12 کندل بسته
- M15 حداقل 16 کندل بسته
- هر کندل: `timestamp, open, high, low, close, volume`
- زمان باید UTC باشد.
- کندل در حال تشکیل از محاسبات حذف می‌شود.
- `tick_size` لازم است.

## قرارداد خروجی
`GhostSLResult` شامل:
- `signal_id`, `timestamp`
- `H4/H1/M15`: برای هرکدام `sl_price, status, anchor_type, gate_failed`
- `verification_hash`
- `invalidation_criteria = Price close beyond Anchor level`
- `execution_mode = Ghost_v4.0`
- `risk_dist_pct`, `risk_status`
- `audit_log` (رخداد همه گیت‌ها)

## نقشه 9 گیت

### G0: ScaleLock
- `tick_size` باید معتبر باشد.
- قیمت‌ها با `tick_size` سازگار باشند.
- سازگاری ساختاری کندل: `high >= max(open, close)` و `low <= min(open, close)`.
- خطا: `ERR_SCALELOCK`.

### G1: Sandbox
- برش آخر کندل‌ها:
  - M15: آخرین 16
  - H1: آخرین 12
  - H4: آخرین 9
- اگر تعداد کافی نباشد: `ERR_INCOMPLETE_DATA`
- اگر داخل برش، فاصله زمانی بیش از 1 کندل باشد: `ERR_INCOMPLETE_DATA`

### G2: Catalog
- ساخت کاندیدها:
  - OB
  - FVG
  - Swing (N=1)
- اگر هیچ انکری پیدا نشود: `FAILED_NO_ANCHOR`

### G3: Bias
- تشخیص بایاس با BOS/CHoCH (فقط با close)
- اگر خنثی باشد: `FAILED_NEUTRAL`

### G4: Coherence
- H4 بایاس مادر است.
- فقط هم‌جهتی کامل H4/H1/M15 پاس می‌شود.
- حالت‌های تضاد: `FAILED_COHERENCE`

### G5: Selection
- اولویت انتخاب: `A > B > C`
- خرید: انکرهای زیر Entry
- فروش: انکرهای بالای Entry
- در تساوی، نزدیک‌ترین انکر به Entry انتخاب می‌شود.
- اگر هیچ انکر معتبر نماند: `FAILED_NULL_SELECTION`

### G6: Side Law
- بایاس صعودی: SL باید زیر انکر باشد.
- بایاس نزولی: SL باید بالای انکر باشد.
- نقض: `ERR_LOGIC_VIOLATION`

### G7: Calibration
- `ATR14` با True Range
- `Buffer = 0.5 * ATR14`
- خرید:
  - `SL = min(anchor_low, nearest_swing_low) - Buffer`
- فروش:
  - `SL = max(anchor_high, nearest_swing_high) + Buffer`
- قانون EQH/EQL:
  - برابری سطح اگر `abs(L1-L2)/Price < 0.0005`
  - اگر SL روی سطح EQH/EQL نشست (تلورانس `2*tick_size`)، به S2 منتقل می‌شود.
  - بعد از انتقال به S2، Buffer دوباره اعمال می‌شود.

### G8: Localize
- خرید: SL رو به پایین گرد می‌شود.
- فروش: SL رو به بالا گرد می‌شود.
- اگر عدد نامعتبر باشد: `ERR_MATH_NAN`

## فرمول‌های کلیدی
- TR:
  - `max(high-low, abs(high-prev_close), abs(low-prev_close))`
- ATR14:
  - `SMA(TR, 14)`
- Volume Spike:
  - `vol_current > 1.25 * SMA(volume, 20)`
- Displacement برای OB:
  - `sum(abs(C-O) سه کندل بعدی) > 1.8 * ATR14`
- ریسک:
  - `risk_pct = abs(entry - sl) / entry * 100`
  - اگر `risk_pct > 2` => `WARNING_HIGH_EXPOSURE`

## هش تایید (Verification Hash)
فرمت:
`[TF]-[BIAS]-[ANCHOR]-[PRICE]-[CHK]`
- `CHK` سه کاراکتر اول SHA256 از پیشوند است.

## مثال BUY (خلاصه)
- ATR14 = 2.0
- Anchor Low = 2510.8
- SL اولیه = 2509.8
- برخورد با EQL => انتقال به S2 = 2505
- SL نهایی = 2504.0

## Feature Flag (خاموش پیش‌فرض)
در `config.yaml`:
```yaml
ghost_sl:
  enabled: false
  tick_size: null
  dump_json: false
  dump_path: backtest/output
  exclude_last_candle: true
  recommended_candles: 120
```

## تعریف Done
- ماژول مستقل و بدون اثر روی رفتار ترید (وقتی `enabled=false`)
- تست‌های واحد پاس
- خروجی JSON و summary log فعال در حالت observer

## اجرای تست‌ها
```bash
python -m pytest -q tests/test_ghost_indicators.py tests/test_ghost_pivots_bias.py tests/test_ghost_anchors_grades.py tests/test_ghost_eq_levels.py tests/test_ghost_protocol_gates.py tests/test_ghost_golden_fixture.py
```
