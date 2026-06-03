# TASK-0276

- ID: TASK-0276
- Title: سطح ۱ آرشیو کانفیگ و مستندات legacy
- Status: done
- Priority: high
- Dependencies: [TASK-0275]
- Created At: 2026-06-03 12:30:00
- Updated At: 2026-06-03 12:35:00

## Summary
- انتقال بکاپ‌های config و پروفایل‌های آزمایشی به `config/archive/`؛ انتقال مستندات منسوخ به `documentation/archive/legacy/`.

## Done Criteria
- [x] ۱۳ snapshot از `config.yaml.*` به `config/archive/config_snapshots/`
- [x] `config/backups/` به `config/archive/backups/`
- [x] `profiles/tuning/` و `profiles/institutional/` آرشیو شد
- [x] ۲۰ پروفایل YAML پراکنده آرشیو؛ ۱۳ پروفایل فعال باقی ماند
- [x] `BOT_ARCHITECTURE.md` و `STRATEGY_GUIDE.md` آرشیو شد
- [x] README راهنما در `config/` و `documentation/`

## Final Report
- Outcome summary: سطح ۱ تکمیل شد؛ `config/profiles/` از ~۵۰+ فایل به ۱۳ فایل فعال کاهش یافت؛ ۳۶ فایل YAML در آرشیو.
- Main findings: ابزارها به `baseline_pack`, `release_gate`, `oos_gate`, `blueprint_tune_control`, `dashboard_alert_rules`, `symbol_profiles_suggested` وابسته‌اند — نگه داشته شدند.
- Validation result: مسیرهای پیش‌فرض tools دست‌نخورده؛ نیاز به pytest پس از ساخت venv.
- Changed files: جابجایی/آرشیو config و documentation؛ READMEهای جدید؛ task_manager.
- Follow-up: سطح ۲ (task_manager in_progress قدیمی، ai_engine خالی)؛ به‌روز کردن `docs/*.md` که به پروفایل آرشیوشده اشاره می‌کنند (اختیاری).
- Incident: `config.yaml` briefly moved to archive by mistake; restored to `config/config.yaml` immediately.
