# Single Variable Protocol (قانون یک متغیر در هر دور)

برای اینکه علت نتیجه هر دور آزمایش روشن باشد، در هر تکرار فقط یک متغیر از کانفیگ باید تغییر کند.

## ابزار
- `tools/check_single_variable_change.py`

## اجرا
```bash
python tools/check_single_variable_change.py \
  --base config/profiles/baseline_current.yaml \
  --candidate config/profiles/demo_balanced.yaml
```

## تفسیر نتیجه
- کد خروج `0`: مجاز (صفر یا یک تغییر)
- کد خروج `2`: غیرمجاز (بیش از یک تغییر)

