# گزارش بهینه‌سازی قیف بلوپرینت (TASK-0115)

## هدف
- تشخیص نقطه‌های افت در قیف:
  `detected -> accepted -> scheduled -> executed -> outcomes`
- ایجاد پروفایل‌های تنظیمی کنترل‌شده و مقایسه روی پنجره یکسان.

## خروجی‌های تولیدشده
- ابزار تحلیل قیف:
  - `tools/blueprint_funnel_report.py`
- گزارش قیف نمادبه‌نماد:
  - `runtime/reports/blueprint_funnel_task0115_control_3d_20260312.csv`
  - `runtime/reports/blueprint_funnel_task0115_relaxed70_3d_20260312.csv`
- ران‌بوک دلایل رد:
  - `runtime/reports/blueprint_funnel_runbook_task0115_control_3d_20260312.md`
  - `runtime/reports/blueprint_funnel_runbook_task0115_relaxed70_3d_20260312.md`
- پروفایل‌های کنترل‌شده:
  - `config/profiles/blueprint_tune_control.yaml`
  - `config/profiles/blueprint_tune_relaxed_state.yaml`

## تنظیمات مقایسه
- پنجره یکسان: ۳ روز
- نماد یکسان: `EURUSD, GBPUSD, USDJPY`
- تنها تغییر پروفایل relaxed:
  - `strategy_blueprint.state_soft_entry_allowed_states: [ARMED, OBSERVATION]`
  - `strategy_blueprint.state_soft_entry_min_avandra_score: 70`

## نتیجه مقایسه (۳ روز)

| شاخص | control | relaxed70 |
|---|---:|---:|
| blueprint_detected_count | 864 | 864 |
| blueprint_accepted_count | 23 | 24 |
| signals_generated | 23 | 24 |
| signals_scheduled | 6 | 6 |
| orders_executed | 6 | 6 |
| duplicate_signal_blocks | 17 | 18 |
| profit_factor | 1.7828 | 1.9913 |
| net_profit | 5.0002 | 5.7965 |
| win_rate_pct | 16.67 | 33.33 |

## تحلیل
- تنگنای اصلی هنوز `STATE_NOT_EXECUTE_READY` است (دلیل غالب رد).
- نرم‌سازی انجام‌شده نرخ پذیرش را کمی بالا برد (`23 -> 24`) اما throughput اجرایی (`scheduled/executed`) تغییر نکرد.
- دلیل اصلی عدم رشد اجرا در این پنجره:
  - `duplicate_signal_blocks` بالا است و بخش مهمی از سیگنال‌های پذیرفته‌شده قبل از زمان‌بندی حذف می‌شود.

## نگاشت دلیل رد به کلید تنظیم
- ران‌بوک خودکار در فایل‌های `runtime/reports/blueprint_funnel_runbook_*.md` تولید می‌شود.
- نگاشت مستقیم شامل این دلایل است:
  - `STATE_NOT_EXECUTE_READY`
  - `WAIT_H4_RANGE`
  - `D1_RANGE`
  - `WAIT_H1_BULLISH_FLIP`
  - `WAIT_H1_BEARISH_FLIP`
  - `GHOST_COHERENCE_FAILED`

## جمع‌بندی
- قیف نمادبه‌نماد و ران‌بوک تنظیمات آماده شد.
- پروفایل کنترل‌شده دوم کیفیت خروجی را بهتر کرد (PF/WinRate/NetProfit بهتر شد) اما throughput اجرایی را بالا نبرد.
- برای افزایش واقعی اجرای معامله، گام بعدی باید روی منطق بلوک تکراری (`duplicate_signal_blocks`) و سیاست هم‌جهتی پوزیشن باز متمرکز باشد.

---

## تکرار بعدی: کنترل گلوگاه duplicate و تست Scale-in

### تغییر فنی
- در `backtest/run_backtest.py` آمار دقیق اضافه شد:
  - `duplicate_signal_block_reasons`
  - `duplicate_signal_blocks_by_symbol`
  - `orders_skipped_duplicate_open_reasons`
  - `orders_skipped_duplicate_open_by_symbol`
- کلیدهای تنظیم جدید:
  - `strategy.max_same_symbol_side_positions`
  - `strategy.max_pending_same_symbol_side_orders`
  - `strategy.scale_in_min_confidence`
  - `strategy.scale_in_min_bars_since_last_entry`

### یافته کلیدی
- در baseline جدید، بلوک تکراری عمدتاً روی یک نماد متمرکز است (مثلاً `USDJPY`).
- باز کردن `scale-in` بدون گارد (یا با گارد بسیار باز) throughput را بالا می‌برد، ولی افت کیفیت شدید می‌دهد.

### مقایسه ۱ روزه (همان ۳ نماد)

| پروفایل | trades | executed | duplicate_blocks | net_profit |
|---|---:|---:|---:|---:|
| control (`task0115_control1d_v4_20260313`) | 4 | 4 | 14 | -11.7526 |
| scalein-open (`task0115_scalein2open0_1d_v5_20260313`) | 8 | 8 | 0 | -22.2779 |

نتیجه:
- throughput بهتر شد (`executed: 4 -> 8`)
- اما کیفیت/بازده به شکل معنادار بدتر شد (`net_profit` بدتر شد)
- بنابراین شرط «افزایش throughput بدون افت معنادار کیفیت» هنوز پاس نشده است.

---

## تکرار نهایی: Scale-in فقط وقتی پوزیشن قبلی واقعاً جلو رفته

### سیاست جدید
- اجازه‌ی `scale-in` فقط وقتی پوزیشن هم‌جهت باز، حداقل در سود `R` مشخص باشد.
- کلیدهای جدید:
  - `strategy.scale_in_require_existing_profit`
  - `strategy.scale_in_min_unrealized_r`
- پروفایل:
  - `config/profiles/blueprint_tune_scalein2_profit.yaml`

### مقایسه ۳روزه (پنجره/نماد یکسان)

| شاخص | control | scalein_profit |
|---|---:|---:|
| detected | 864 | 864 |
| accepted | 29 | 29 |
| scheduled | 6 | 8 |
| executed | 6 | 7 |
| execute/accept | 20.69% | 24.14% |
| execute/detected | 0.694% | 0.810% |
| duplicate blocks | 23 | 21 |
| profit factor | 0.9290 | 2.3838 |
| win rate | 16.67% | 28.57% |
| net profit | -0.8719 | +16.9909 |

### نتیجه نهایی TASK-0115
- throughput واقعاً بهتر شد.
- کیفیت افت نکرد، بلکه بهتر شد (PF/WinRate/NetProfit بهتر).
- شرط‌های تسک پاس شد.
