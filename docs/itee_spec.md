# مشخصات ماژول ITEE (Institutional Trend Exhaustion Engine)

## هدف
ماژول `ITEE` یک تحلیل‌گر قطعی (Deterministic) برای سنجش «فرسودگی روند» است و فقط خروجی تحلیلی تولید می‌کند.  
این ماژول در حالت پیش‌فرض خاموش است و به تصمیم‌گیری معامله دست نمی‌زند.

## قرارداد ورودی
- ورودی شامل سه تایم‌فریم است: `D1`, `H4`, `H1`
- هر کندل:
  - `timestamp` (ثانیه یونیکس UTC)
  - `open`, `high`, `low`, `close`, `volume`
- حداقل کندل:
  - پیش‌فرض: `200`
  - پیشنهادی: `500`
- کندل جاری/باز:
  - با `itee.exclude_last_candle=true` حذف می‌شود.

## هم‌ترازی و کیفیت داده
- نرمال‌سازی زمانی روی UTC انجام می‌شود.
- گپ‌های کوچک:
  - اگر تعداد کندل گمشده کمتر از 3 باشد، کندل مصنوعی ساخته می‌شود:
  - `O=H=L=C=prev_close` و `volume=0`
- گپ بزرگ:
  - اگر گپ بزرگ‌تر از 3 کندل باشد، `data_error=True`.
- هم‌ترازی بالا به پایین:
  - هر `D1` باید با `6` کندل `H4` و `24` کندل `H1` (بر اساس open-time) سازگار باشد.

## اندیکاتورها
- `EMA20(close)`
- `ATR14` با فرمول:
  - `TR = max(high-low, abs(high-prev_close), abs(low-prev_close))`
  - `ATR14 = SMA(TR,14)`
- `SMA50(close)`
- `SMA_ATR50 = SMA(ATR14,50)`
- `SMA_vol20` و `STD_vol20`
- `z_vol = (vol - SMA_vol20) / STD_vol20`

## پیوت و ساختار
- پیوت اصلی: فرکتال `N=2` (پنجره 5 کندلی)
- پیوت فرعی: فرکتال `N=1` (پنجره 3 کندلی)
- شکست ساختار فقط با `close` معتبر است (wick-only معتبر نیست).

## موتورهای امتیاز

### MID
- شیب `EMA20` با رگرسیون خطی روی 10 نقطه آخر.
- `slope_norm = slope / ATR14`
- نگاشت امتیاز:
  - `>0.5` => بازه `0..20` (روند قوی)
  - `0.1..0.5` => بازه `20..60` (تضعیف)
  - `<0.1` => بازه `60..100` (فرسودگی)

### VEFF
- واگرایی حجم در دو قله/دره متوالی (با پیوت اصلی).
- اگر:
  - `z_vol(peak2) <= z_vol(peak1) - 1.0` => امتیاز `100`
- حالت جزئی:
  - اختلاف `0..1` به‌صورت خطی به `0..100` نگاشت می‌شود.

### STEM
- `extension = abs(close - SMA_close50) / ATR14`
- `extension >= 3` => `100`
- `extension <= 1` => `0`
- بین این دو: نگاشت خطی.

### VRSD
- `R_vol = ATR14 / SMA_ATR50`
- امتیاز:
  - `R_vol <= 0.5` => `100`
  - `0.5 < R_vol < 1.5` => `100 * (1.5 - R_vol)`
  - `R_vol >= 1.5` => `0`
- وضعیت‌ها:
  - `Normal Expansion`: `R_vol >= 1.0`
  - `Compression`: `0.7 <= R_vol < 1.0`
  - `Extreme Compression`: `R_vol < 0.7`

### MSE
ماشین حالت ساختاری:
- `BOS` => `10`
- `Fatigue` => `40`
- `Internal Break` مخالف روند => `70`
- `CHoCH` => `100`
- اولویت:
  - `CHoCH` از همه بالاتر است.

## امتیاز نهایی TES
```
TES = MID*0.40 + VRSD*0.20 + VEFF*0.20 + MSE*0.10 + STEM*0.10
```
- `exhaustion_probability` فعلاً برابر `TES` است.

## برچسب روند هر تایم‌فریم
- `UP`: وقتی `MSE < 70` و `slope_norm > 0.1`
- `DOWN`: وقتی `MSE < 70` و `slope_norm < -0.1`
- `RANGE`: وقتی `MSE >= 70` یا `abs(slope_norm) <= 0.1`

## ترکیب بایاس چندتایم‌فریم
- `UP + UP => Bullish_Trend`
- `UP + DOWN => Bullish_Pullback`
- `DOWN + DOWN => Bearish_Trend`
- `DOWN + UP => Bearish_Pullback`
- `D1=RANGE => Choppy_Wait`
- غیر از این => `Conflict`

نقش `H1`:
- در `Bullish_Pullback` تا وقتی `H1=UP` نشود ورود آماده نیست.
- در `Bearish_Pullback` تا وقتی `H1=DOWN` نشود ورود آماده نیست.

## پرچم‌ها
- `data_error`
- `no_trade`
- `uncertain` (وقتی `50 <= TES <= 70`)
- `choppy` (اگر در `H4` پنج کندل پیاپی نسبت body به wick کمتر از `0.3` باشد)

## یکپارچه‌سازی (Feature-Flag)
- کلیدها در کانفیگ:
  - `itee.enabled`
  - `itee.min_candles`
  - `itee.recommended_candles`
  - `itee.dump_json`
  - `itee.dump_path`
  - `itee.exclude_last_candle`
  - `itee.analysis_window`
- پیش‌فرض خاموش است و در مسیر معامله اثری ندارد.

## تعریف Done
- تمام تست‌های ITEE پاس شوند.
- خروجی `ITEEResult` شامل:
  - `per_tf`
  - `mtf_bias`
  - `trend_exhaustion_score`
  - `trend_phase`
  - `flags`
- در حالت `enabled=false` رفتار معاملاتی تغییر نکند.

## اجرای تست
```bash
python -m pytest -q tests/test_itee_alignment.py tests/test_itee_indicators.py tests/test_itee_pivots_structure.py tests/test_itee_mid_veff_stem_vrsd_mse.py tests/test_itee_mtf_bias.py tests/test_itee_golden_fixture.py
python -m pytest -q
```
