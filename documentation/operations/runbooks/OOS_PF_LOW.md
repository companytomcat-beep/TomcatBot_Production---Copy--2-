# Runbook: OOS_PF_LOW

1. خروجی `tools/check_oos_walk_forward.py` را بررسی کن.
2. اگر `mean_test_expectancy` منفی است، تغییرات اخیر را rollback کن.
3. پروفایل نماد را بازبینی کن و دوباره روی پنجره‌های ثابت baseline اجرا بگیر.
