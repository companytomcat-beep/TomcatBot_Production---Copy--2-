# Continuous Execution Audit

این ابزار وضعیت فیزیک اجرای معامله را به‌صورت تجمعی از چند اجرای بک‌تست خلاصه می‌کند.

## ابزار
- `tools/build_execution_audit_digest.py`

## اجرا
```bash
python tools/build_execution_audit_digest.py --runs 20
```

## خروجی
- `runtime/reports/execution_audit_digest_latest.csv`
- `runtime/reports/execution_audit_digest_latest.md`

## هدف
- پایش پیوسته فاصله حدضرر، نسبت اسپرد به حدضرر، و الگوهای خطای تکرارشونده.

