# Safe Rollback Protocol

برای هر تغییر بزرگ، قبل از شروع یک برچسب نسخه (checkpoint) بساز تا برگشت سریع ممکن باشد.

## ابزار
- `tools/create_checkpoint_tag.py`

## اجرای امن (بدون اعمال)
```bash
python tools/create_checkpoint_tag.py --message "before tuning round X"
```

## اجرای واقعی
```bash
python tools/create_checkpoint_tag.py --message "before tuning round X" --apply
```

## نکته
- حالت پیش‌فرض ابزار خشک (dry-run) است تا اشتباهی برچسب ثبت نشود.

