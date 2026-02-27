# AVANDRA v9.1 — مستند فنی (نسخه ماژول تحلیلی)

## هدف
این ماژول فقط تحلیل «تله‌های نقدینگی نهادی» را انجام می‌دهد و خروجی استاندارد می‌سازد.  
در این فاز هیچ تغییری در منطق اجرای معامله‌ی ربات ایجاد نمی‌کند.

## ورودی
- سه تایم‌فریم بسته‌شده: (H4)، (H1)، (M15)
- هر کندل:
  - `timestamp_utc_sec`
  - `open/high/low/close`
  - `volume`
  - `delta` (اختیاری؛ برای دلتا فلیپ لازم است)
- همه‌ی محاسبات فقط روی کندل بسته انجام می‌شود.

## خروجی
خروجی با مدل `AvandraResult` تولید می‌شود و شامل این بخش‌ها است:
- `asset`
- `timestamp_tehran`
- `bias`
- `killzone`
- `trap_info`
- `levels`
- `execution`
- `metrics`
- `flags`

## زمان و سشن‌ها
- منطقه زمانی تهران با آفست ثابت: `UTC+03:30`
- سشن‌ها:
  - `ASIA` : 03:30 تا 09:00
  - `LONDON` : 11:30 تا 16:00
  - `PRE_NY` : 16:30 تا 18:00
  - `NY` : 18:00 تا 20:30

## Asia Liquidity Core
- روی کندل‌های (M15) همان روز جاری تهران در بازه 03:30 تا 09:00
- `CoreHigh = P85(closes)`
- `CoreLow = P15(closes)`
- `CoreMid = (CoreHigh + CoreLow)/2`
- `AsiaHigh = max(high)`
- `AsiaLow = min(low)`
- اگر تعداد کندل کافی نباشد، وضعیت خروجی `OBSERVATION` می‌شود.

## اندیکاتورها
- `ATR14` با (True Range)
- `SMA(volume,20)`
- `STD(delta,20)`
- `vol_mult = volume / SMA(volume,20)`

## ساختار و ناحیه (H4)
- سوینگ با الگوی 5 کندلی (دو کندل قبل/بعد)
- محدوده:
  - `RangeHigh` و `RangeLow` از سوینگ آخر (یا fallback)
  - `Midpoint`
- ناحیه قیمت:
  - `PREMIUM` اگر قیمت بالاتر از `Mid + 0.05*Range`
  - `DISCOUNT` اگر پایین‌تر از `Mid - 0.05*Range`
  - `EQUILIBRIUM` در غیر این صورت

## Sweep (M15)
- `epsilon = 0.1 * ATR14`
- سوییپ فروش:
  - `high > ref_high + epsilon`
  - و `close < ref_high`
- سوییپ خرید:
  - `low < ref_low - epsilon`
  - و `close > ref_low`
- `ref_high = max(AsiaHigh, CoreHigh)`
- `ref_low = min(AsiaLow, CoreLow)`

### EQH/EQL Bonus
- اگر سطح‌های مساوی دیده شود (تلرانس `0.05*ATR`) بونس به کامپوننت Sweep اضافه می‌شود.

## Displacement (M15)
کندل تریگر باید همزمان این سه شرط را پاس کند:
- `body_ratio >= 0.60`
- `body_size >= 1.2 * ATR14`
- `vol_mult > 1.4`

## Delta Flip (M15)
- تغییر علامت بین `delta_t` و `delta_{t-1}`
- و `abs(delta_t) > 1.5 * std(delta,20)`
- اگر دلتا موجود نباشد: `MISSING`

## POI (H1/M15)
- اجزا:
  - `OB`
  - `FVG`
  - `BREAKER` (نسخه حداقلی)
- اولویت انتخاب:
  1. `OB_FVG`
  2. `BREAKER`
  3. `OB`
  4. `FVG`

## امتیازدهی
کامپوننت‌ها:
- `Killzone` : 15
- `HTF Bias` : 20
- `Sweep` : 20 (+ بونس EQH/EQL)
- `Displacement` : 25
- `Delta Flip` : 10
- `MTF POI confluence` : تا 10

نمره نهایی:
- `score = clamp(sum(components), 0..100)`
- `confidence_score = round(score)`
- `probability_pct = confidence_score`

## وضعیت اجرا
- `score >= 90` → `SET-READY`
- `70 <= score < 90` → `SET-READY` با `risk_mode=50%`
- پایین‌تر از آن → `OBSERVATION`

قانون تضاد:
- اگر H4 بولیش و H1 بریش باشد → `CONDITIONAL` و `size_factor=0.5`

## Entry/SL/TP
- ورود از میدل زون (POI)
- `SL`:
  - فروش: بالای sweep high + epsilon
  - خرید: پایین sweep low - epsilon
- `TP2` = midpoint محدوده H4
- `TP1` و `TP3` بر اساس نقدینگی داخلی/HTF
- `RR` نسبت TP1 به فاصله ریسک

## Feature Flag
کلیدهای کانفیگ:
- `avandra.enabled` (پیش‌فرض خاموش)
- `avandra.tehran_offset_minutes`
- `avandra.dump_json`
- `avandra.dump_path`
- `avandra.require_delta`
- `avandra.exclude_last_candle`
- `avandra.recommended_candles`

## Done Criteria
- بسته `core/avandra_v9/` کامل باشد.
- تست‌های AVANDRA پاس شوند.
- اتصال به مسیرهای (live/dry/backtest) فقط در حالت `enabled=true` فعال شود.
- در حالت پیش‌فرض (`enabled=false`) هیچ اثری روی رفتار ترید نداشته باشد.

## اجرای تست‌ها
```bash
python -m pytest -q tests/test_avandra_sessions_asia_core.py tests/test_avandra_indicators.py tests/test_avandra_sweep_displacement_delta.py tests/test_avandra_poi_priority.py tests/test_avandra_scoring.py tests/test_avandra_golden_fixture.py
```

