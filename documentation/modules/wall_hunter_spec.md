# مستند ماژول Wall Hunter (نسخه قطعی)

## هدف
ماژول `Wall Hunter` یک تحلیل‌گر قطعی (Deterministic) برای شکار نقدینگی در تایم‌فریم `H4` است.
این ماژول فقط تحلیل تولید می‌کند و تا وقتی `enabled=false` باشد، هیچ اثر مستقیمی روی تصمیم معامله ندارد.

## ورودی
- آرایه کندل‌های `H4` با فیلدهای:
  - `timestamp`
  - `open`
  - `high`
  - `low`
  - `close`
  - `volume`
- حداقل داده قابل قبول: `>= 300` کندل (اگر بیشتر باشد، آخرین 300 کندل استفاده می‌شود).
- `pip_size` اجباری است.

## خروجی
شیء `WallHunterResult` شامل:
- شاخص‌ها: `ATR14`, `SMA(vol,20)`
- پیوت‌ها (N=3)
- استخرهای نقدینگی (`BSL/SSL`) با امتیاز
- رخدادهای ساختار (`BOS/CHoCH`)
- ناحیه‌های `Order Block`
- ناحیه‌های `FVG`
- رخدادهای `Sweep/Reclaim`
- مسیر هدف (`projected_path`) + منطق واکنش (`reaction_logic`)
- متادیتا (روند، جهت تاییدشده، تعداد کندل استفاده‌شده)

## پارامترهای پیش‌فرض (قابل تنظیم)
- `N = 3`
- `atr_period = 14`
- `vol_sma_period = 20`
- `pivot_range_min = 0.5 * ATR`
- `bos_buffer = 0.1 * ATR`
- `fvg_merge_gap = 0.2 * ATR`
- `displacement_body_sum_lookahead = 3`
- `displacement_body_sum_min = 2.0 * ATR`
- `ob_body_ratio_min = 0.25`
- `volume_gate_mult = 1.5 * SMA(vol,20)`
- `allow_equal_sweep = false`
- `atr_mode = "TR"` (گزینه دیگر: `"HL"`)

## فرمول‌ها
### ATR
- حالت `TR`:
  - `TR = max(high-low, abs(high-prev_close), abs(low-prev_close))`
  - `ATR14 = SMA(TR,14)`
- حالت `HL`:
  - `ATR14 = SMA(high-low,14)`

### پیوت N=3
- پیوت سقف در `i` وقتی:
  - `high[i]` از تمام `high`های `i-1..i-3` و `i+1..i+3` بزرگ‌تر باشد.
- پیوت کف در `i` وقتی:
  - `low[i]` از تمام `low`های `i-1..i-3` و `i+1..i+3` کوچک‌تر باشد.
- فیلتر اعتبار پیوت:
  - `candle_range >= 0.5 * ATR14[i]`

### امتیاز نقدینگی
- `Touches`: تعداد برخوردهای قیمتی در تلورانس `pip_size`
- `Age`: فاصله از پیوت تا کندل جاری
- `Score = Touches*2 + Age/10`

### BOS / CHoCH
- فقط با `close` و بافر:
  - `buffer = 0.1 * ATR`
- BOS صعودی:
  - `close > swing_high + buffer`
- BOS نزولی:
  - `close < swing_low - buffer`
- CHoCH:
  - شکست خلاف روند تاییدشده قبلی

### تایید نهادی (Volume Gate)
- `institutional_confirmed = volume >= 1.5 * SMA(vol,20)`
- اگر تایید نشود، رخداد ساختار ثبت می‌شود، اما `OB/FVG` از آن رخداد ساخته نمی‌شود.

### Sweep (strict)
- جاروب سمت خرید (`BUY_SIDE`) روی سقف:
  - `high > pivot_high + pip_size` (در حالت strict)
  - `close < pivot_high - buffer`
- جاروب سمت فروش (`SELL_SIDE`) روی کف:
  - `low < pivot_low - pip_size` (در حالت strict)
  - `close > pivot_low + buffer`

## چرخه وضعیت FVG
- `UNMITIGATED`
- `PARTIAL`
- `MITIGATED`
- `INVALIDATED`

## چرخه وضعیت OB
- `ACTIVE`
- `INVALIDATED`
- رخدادهای `mitigation` جداگانه ثبت می‌شوند.

## تنظیمات کانفیگ
```yaml
wall_hunter:
  enabled: false
  pip_size: null
  pip_size_by_symbol: {}
  atr_mode: TR
  top_k_liquidity: 10
  pivot_range_min: 0.5
  bos_buffer: 0.1
  fvg_merge_gap: 0.2
  displacement_body_sum_lookahead: 3
  displacement_body_sum_min: 2.0
  ob_body_ratio_min: 0.25
  volume_gate_mult: 1.5
  allow_equal_sweep: false
  dump_json: false
  dump_path: backtest/output
  recommended_candles: 320
```

## تله‌متری (Telemetry)
- خلاصه لاگ:
  - روند فعلی
  - آخرین رخداد ساختار
  - تعداد OB/FVG فعال
  - آخرین Sweep
  - سطح هدف
- خروجی JSON (اختیاری) در:
  - `backtest/output/wall_hunter/*.json` یا مسیر تنظیم‌شده

## هوک اجرایی
این ماژول به مسیرهای `live`, `dry-run`, `backtest` وصل شده است، اما فقط در حالت زیر اجرا می‌شود:
- `wall_hunter.enabled = true`

## چک‌لیست پیاده‌سازی
- [x] مدل‌های داده و قرارداد خروجی
- [x] ATR/SMA با تست
- [x] پیوت N=3 + tie-break + فیلتر ATR
- [x] BOS/CHoCH close-only + volume gate
- [x] OB/FVG lifecycle
- [x] Sweep strict + allow_equal_sweep
- [x] Orchestrator + projected path + reaction logic
- [x] Telemetry + JSON dump
- [x] Integration hook با feature flag خاموش پیش‌فرض
- [x] Golden fixture test

## تعریف Done
- تست‌های واحد Wall Hunter سبز
- `enabled=false` رفتار معامله را تغییر ندهد
- خروجی JSON/لاگ در حالت فعال تولید شود
- در `live/dry/backtest` بدون خطا قابل اجرا باشد

## اجرای تست‌ها
```bash
python -m pytest -q tests/test_wall_hunter_indicators.py tests/test_wall_hunter_pivots.py tests/test_wall_hunter_structure.py tests/test_wall_hunter_ob_fvg.py tests/test_wall_hunter_sweeps.py tests/test_wall_hunter_golden_fixture.py
```

