# اسکوربرد آمادگی پول واقعی

## هدف
این اسکوربرد یک معیار عددی `0..100` می‌دهد تا تصمیم ارتقا از حالت تست به حالت پول واقعی، سلیقه‌ای نباشد.

## باندهای آمادگی
- کمتر از `70`: `NOT_READY`
- از `70` تا `84.99`: `SHADOW_OR_EXTENDED_DEMO`
- از `85` تا `99.99`: `DEMO_PROMOTION_CANDIDATE`
- `100`: `READY_REAL_MONEY`

## وزن‌ها (جمع = 100)
- `40` امتیاز: کیفیت بسته اعتبارسنجی آماری (`validation_pack`)
- `20` امتیاز: تاب‌آوری عملکرد بعد از اعمال هزینه اجرا (`execution_cost_resilience`)
- `20` امتیاز: یکپارچگی اجرای معامله (`execution_integrity`)
- `20` امتیاز: سلامت قرارداد کانفیگ و هشدارهای تضاد (`config_governance`)

## ورودی‌های ابزار
- `runtime/reports/*_decision.json` (نتیجه بسته اعتبارسنجی)
- `runtime/reports/*cost_delta*.csv` (دلتا حالت بدون هزینه و کالیبره)
- `runtime/reports/execution_audit_digest_latest.csv`
- `config/config.yaml`

## خروجی
- `runtime/reports/readiness_score_latest.json`

## سیاست حاکمیتی GO/NO_GO
برای `GO_DEMO_PROMOTION` باید همزمان برقرار باشد:
1. تصمیم اعتبارسنجی آماری = `GO`
2. امتیاز `execution_cost_resilience` حداقل `12` از `20`
3. هشدار بحرانی کانفیگ صفر باشد
4. امتیاز کل آمادگی حداقل `85`

در غیر این صورت: `NO_GO`

## اجرای ابزار
```bash
python tools/update_readiness_score.py
```

برای مسیرهای خاص:
```bash
python tools/update_readiness_score.py \
  --validation-decision runtime/reports/task0116_validation_v1_decision.json \
  --cost-delta runtime/reports/task0117_cost_delta_7d.csv \
  --execution-audit runtime/reports/execution_audit_digest_latest.csv \
  --config-path config/config.yaml \
  --output runtime/reports/readiness_score_latest.json
```

## نکته عملیاتی
این ابزار بک‌تست اجرا نمی‌کند و فقط از خروجی‌های موجود استفاده می‌کند؛ بنابراین سریع است و برای پایش روزانه مناسب است.
