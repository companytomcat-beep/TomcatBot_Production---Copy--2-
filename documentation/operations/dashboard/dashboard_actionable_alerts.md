# Dashboard Actionable Alerts

هشدار باید فقط نمایش نباشد؛ باید «اقدام بعدی» و لینک راهنما داشته باشد.

## اجزا
- قوانین هشدار: `config/profiles/dashboard_alert_rules.yaml`
- سازنده اسنپ‌شات هشدار: `tools/build_alert_snapshot.py`
- خروجی:
  - `runtime/reports/dashboard_alert_snapshot.json`
  - `runtime/reports/dashboard_alert_snapshot.md`

## اجرا
```bash
python tools/build_alert_snapshot.py --report backtest/output/<RUN_ID>/backtest_report.json
```

## لینک راهنما
- هر هشدار یک `runbook` دارد تا اقدام پیشنهادی واضح باشد.

