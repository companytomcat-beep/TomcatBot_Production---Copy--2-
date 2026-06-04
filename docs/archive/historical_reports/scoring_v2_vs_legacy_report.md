# Scoring V2 vs Legacy Backtest Report

## Dataset (same as previous run)
- Source dataset reference: `backtest/output/20260218_091531/backtest_report.json`
- Months: `1`
- Timeframe: `H4`
- Symbols: `EURUSD, GBPUSD, XAUUSD`

## Compared runs
- Legacy run: `backtest/output/20260218_092118`
- V2 Production run: `backtest/output/20260218_092125`
- Summary CSV: `backtest/output/20260218_092132_v2_vs_legacy/scoring_v2_vs_legacy_summary.csv`

## Key metrics

| Metric | Legacy | V2 Production |
|---|---:|---:|
| Total signals generated | 67 | 52 |
| Total trades | 11 | 11 |
| Profit factor | 0.0563 | 0.0561 |
| Win rate % | 27.27 | 27.27 |
| Max drawdown % | 6.4345 | 6.4345 |

## Interpretation
- آیا V2 تعداد معاملات را کم کرده؟
  - خیر، تعداد معاملات نهایی یکسان ماند (`11` در هر دو).
  - اما تعداد سیگنال‌های عبوری کمتر شد (`67 -> 52`) که نشان می‌دهد V2 در انتخاب upstream سخت‌گیرتر بوده است.
- آیا winrate بهتر شده؟
  - خیر، winrate تغییری نکرد (`27.27%`).
- آیا drawdown کمتر شده؟
  - خیر، drawdown عملا بدون تغییر ماند (`6.4345%`).

## Practical conclusion
- در این دیتاست 1 ماهه، فعال‌سازی V2 در production باعث کاهش سیگنال شد ولی خروجی معاملاتی نهایی (تعداد معاملات، winrate، drawdown) بهبود معنادار نشان نداد.
- برای ارزیابی قوی‌تر، نیاز به بک‌تست روی بازه طولانی‌تر و/یا مجموعه نماد بزرگ‌تر است تا اثر انتخاب V2 روی کیفیت معاملات واضح‌تر شود.
