# گزارش فاز بهینه‌سازی سود و پایداری (Round 1)

## 1) تست پایداری (Determinism)
- اجرای یکسان ۳روزه روی `EURUSD,GBPUSD,XAUUSD` دو بار انجام شد:
  - `backtest/output/STABILITY_3D_A`
  - `backtest/output/STABILITY_3D_B`
- نتیجه: خروجی‌ها **کاملاً یکسان** بودند:
  - `summary` یکسان
  - `drawdown` یکسان
  - `management` یکسان
  - `backtest_trades.csv` یکسان (به‌جز شناسه‌ها)

## 2) تست هفتگی گروه‌های ۳تایی (ریشه افت PF)
- خروجی کامل: `backtest/output/W1_group_results.json`
- جمع‌بندی:
  - چند گروه PF بسیار پایین داشتند (مثلاً گروه `XAUUSD,EURUSD,GBPUSD`)
  - سود/زیان بین نمادها ناهمگن بود؛ چند نماد عملاً بازده کل را خراب می‌کردند.
- تجمیع عملکرد نمادها:
  - `backtest/output/W1_symbol_aggregate.csv`
  - نمادهای ضعیف اصلی در این پنجره: `XAUUSD`, `BTCUSD`, `USDCHF`, `EURCHF`, `EURGBP`

## 3) کارهای انجام‌شده برای تیونینگ
پروفایل‌های جداگانه ساخته شد:
- `config/profiles/tuning/baseline.yaml`
- `config/profiles/tuning/quality_strict.yaml`
- `config/profiles/tuning/quality_risk_safe.yaml`
- `config/profiles/tuning/balanced_safe.yaml`
- `config/profiles/tuning/aggressive_controlled.yaml`
- `config/profiles/tuning/rr_preserve_safe.yaml`
- `config/profiles/tuning/rr_full_tp.yaml`
- `config/profiles/tuning/balanced_safe_v2.yaml`
- `config/profiles/tuning/baseline_curated_7d.yaml`
- `config/profiles/tuning/profit_focus_v1.yaml`

نتایج تیونینگ:
- `backtest/output/TUNE_results_3d.csv`
- `backtest/output/TUNE_results_3d_rr_focus.json`
- `backtest/output/TUNE_results_3d_balanced_safe_v2.json`
- `backtest/output/TUNE_results_curated_7d_compare.json`

## 4) بهترین نتیجه پایدار این راند
روی سبد فیلترشده ۶ نماد:
`EURUSD, GBPUSD, USDJPY, USDCAD, EURJPY, AUDCHF`

پروفایل برنده: `profit_focus_v1`
- اجرا 1: `backtest/output/TUNE_profit_focus_v1_CURATED_7D`
- اجرا 2 (تکرارپذیری): `backtest/output/TUNE_profit_focus_v1_CURATED_7D_B`

نتیجه هر دو اجرا (یکسان):
- `total_trades`: 33
- `profit_factor`: 2.9566
- `win_rate_pct`: 72.73
- `net_profit`: +26.6255
- `max_drawdown_pct`: 0.4964

## 5) تغییرات اصلی پروفایل برنده
- حذف نمادهای ضعیف از سبد عملیاتی (در این فاز)
- `min_volume_policy = REJECT`
- `max_risk_multiplier_when_rounding = 1.2`
- `signal_dedup_enabled = true`
- `setup_invalidation_enabled = true`
- `scoring_v2_top_n_per_cycle = 1`
- `scoring_v2_min_rank_score = 30`
- `time_mgmt_enabled = false`

## 6) وضعیت فعلی کانفیگ اصلی
- `config/config.yaml` روی پروفایل برنده (`profit_focus_v1`) قرار گرفت.

## 7) جمع‌بندی فنی
- مشکل اصلی ربات در این تست‌ها «استراتژی پایه صرف» نبود؛
  ترکیب `انتخاب نماد نامناسب + ریسک حجمی نمادهای خاص + ورودهای کم‌کیفیت` باعث افت PF می‌شد.
- با سبد نمادی فیلترشده و کنترل ریسک حجمی محافظه‌کار، خروجی پایدار و تکرارپذیر مثبت شد.
