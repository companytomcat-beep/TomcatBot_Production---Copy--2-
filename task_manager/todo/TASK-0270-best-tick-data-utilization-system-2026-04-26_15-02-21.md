# Task

- ID: TASK-0270
- Title: Design the best hybrid tick-data utilization system for precise entry and low-drawdown open-trade management
- Status: todo
- Priority: critical
- Dependencies: [TASK-0189, TASK-0190, TASK-0246, TASK-0247, TASK-0268, TASK-0269]
- Created At: 2026-04-26 15:02:21
- Updated At: 2026-04-26 15:02:21

## Summary
- طراحی و پیاده‌سازی بهترین معماری ترکیبی برای استفاده از داده تیک (لحظه‌ای) در ربات، بدون بازنویسی کامل راهبرد.
- هدف اصلی این کار افزایش دقت ورود، بهبود تریلینگ (جابجایی حد ضرر)، کاهش بازپس‌دادن سود باز، و کنترل افت سرمایه است.
- این کار باید به‌صورت «مغز کندلی + ماشه ورود تیک‌محور + حفاظت سود تیک‌محور + ابطال ساختاری» انجام شود، نه با تبدیل کل ربات به یک سامانه کاملا تیک‌محور.

## Context
- وضعیت فعلی ربات این است که تحلیل و تولید سیگنال عمدتا بر پایه کندل بسته‌شده انجام می‌شود، اما اجرای سفارش و بخشی از مدیریت معامله از قیمت لحظه‌ای استفاده می‌کند.
- در [config/config.yaml](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/config/config.yaml:185) مقدار `signal_use_closed_bars_only: true` فعال است؛ بنابراین تصمیم ورود روی کندل بسته‌شده گرفته می‌شود.
- در [config/config.yaml](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/config/config.yaml:188) و [config/config.yaml](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/config/config.yaml:189) خوراک تیک فعال است و هر `0.5` ثانیه تازه‌سازی می‌شود.
- در [core/data_engine.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/data_engine.py:1288) تا [core/data_engine.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/data_engine.py:1297) اجرای سفارش خرید با `ask` و فروش با `bid` انجام می‌شود.
- در [core/orchestrator.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/orchestrator.py:80) تا [core/orchestrator.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/orchestrator.py:102) حلقه مدیریت معامله هر `1` ثانیه اجرا می‌شود.
- در [main.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/main.py:2118) تا [main.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/main.py:2122) داده مدیریت ساختاری همچنان با `closed_only=True` گرفته می‌شود.
- نتیجه این وضعیت: ربات در لایه اجرا از تیک استفاده می‌کند، اما هنوز در لایه تصمیم ورود و در لایه حفاظت سود باز، از تیک بهترین استفاده را نمی‌برد.
- هدف این تسک رفع همین شکاف است.

## Scope
- در محدوده:
- تعریف معماری هدف برای استفاده ترکیبی از داده کندلی و داده تیک.
- ساخت «پنجره اجرای مسلح» بعد از تایید ستاپ کندلی.
- افزودن فیلترهای ورود لحظه‌ای برای جلوگیری از ورود بد، تعقیب قیمت، و ورود هنگام اسپرد نامناسب.
- افزودن لایه حفاظت سود باز با منطق تیک‌محور در کنار تریلینگ ساختاری موجود.
- پویا کردن آهنگ پایش بازار بر اساس وضعیت نماد و وضعیت معامله.
- افزودن تله‌متری (داده‌برداری و گزارش‌گیری) برای سنجش واقعی اثر این تغییر.
- حفظ هم‌راستایی تا حد ممکن بین زنده، سایه‌ای و بک‌تست.
- به‌روزرسانی اسناد مرجع در `documentation/strategy_review`.
- خارج از محدوده:
- بازنویسی کامل چهار ماژول راهبردی `ITEE / AVANDRA / Ghost SL / Wall Hunter`.
- تبدیل کل موتور ربات به یک سامانه تمام‌تیک و رویدادمحور.
- افزودن مدل یادگیری ماشین یا سامانه کمی سبدسازی در این تسک.
- تغییر مستقیم درصد ریسک، حجم‌گذاری، یا منطق پایه سبد.
- حذف کامل حد سود بدون آزمون و اعتبارسنجی مستقل.

## Constraints
- خروجی تحلیلی چهار ماژول فعلی نباید به‌صورت خام دگرگون شود.
- هسته تصمیم‌گیری ساختاری باید کندلی بماند؛ داده تیک فقط باید نقش اجرای هوشمند و حفاظت سود را تقویت کند.
- هر قابلیت جدید باید با پرچم تنظیمی (ویژگی‌نما) روشن و خاموش‌پذیر باشد.
- نباید رفتار زنده و رفتار بک‌تست بدون پرچم شفاف از هم جدا شود.
- هیچ تغییر بی‌ثبت و بی‌سنجه‌ای در مسیر اجرای معامله مجاز نیست.
- همه تغییرات باید با داده ثبت‌شده قبل و بعد مقایسه شوند.
- فشار پردازشی نباید به‌صورت ثابت و کورکورانه روی همه نمادها بالا برود.
- وضعیت‌های گذار باید صریح، ثبت‌شونده، و قابل بازبینی باشند.

## Assumptions
- تعداد نمادهای فعال محدود است و می‌توان برای هر نماد وضعیت لحظه‌ای سبک نگه داشت.
- کارگزار از مسیر `mt5.symbol_info_tick` داده تیک قابل اتکا می‌دهد، اما سامانه خوراک تیک کامل تاریخی در دسترس نیست.
- چون بک‌تست بر پایه داده کندلی است، بخش‌هایی از منطق تیک‌محور باید یا شبیه‌سازی محافظه‌کارانه شوند یا فقط در حالت زنده/سایه‌ای اعتبارسنجی شوند.
- هدف اصلی کاربر در این مرحله بیشینه‌سازی افت سرمایه پایین و حفظ سود باز است، نه صرفا افزایش تعداد معاملات.
- بهترین معماری برای این پروژه، معماری ترکیبی است؛ نه سامانه کاملا کندلی و نه سامانه کاملا تیک‌محور.

## Done Criteria
- [ ] یک معماری ترکیبی روشن و مستند برای «تحلیل کندلی + ورود تیک‌محور + حفاظت سود تیک‌محور + ابطال ساختاری» پیاده شده باشد.
- [ ] برای هر سیگنال معتبر، حالت `armed` (مسلح) با تاریخ انقضا و دلیل خروج از حالت مسلح ثبت شود.
- [ ] ورود لحظه‌ای فقط در صورت عبور از فیلترهای صریح کیفیت اجرا انجام شود.
- [ ] تریلینگ موجود به دو لایه تقسیم شود:
- [ ] لایه ساختاری برای منطق اصلی فرضیه.
- [ ] لایه تیک‌محور برای قفل‌کردن سود و کاهش بازپس‌دادن سود باز.
- [ ] آهنگ پایش تیک و مدیریت معامله بر اساس وضعیت نماد پویا شود.
- [ ] گزارش‌های قبل و بعد برای معیارهای اجرای ورود، لغزش، حفظ سود، و افت سرمایه تولید شوند.
- [ ] رفتار پایه فعلی با پرچم خاموش‌کردن قابلیت جدید قابل بازگشت باشد.
- [ ] اسناد مرجع در `documentation/strategy_review` به‌روزرسانی شوند.

## Validation
- Required checks:
- اجرای سناریوی پایه با تنظیمات فعلی و ثبت گزارش مرجع.
- اجرای همان بازه با قابلیت جدید در حالت خاموش.
- اجرای همان بازه با قابلیت جدید در حالت روشن.
- مقایسه خروجی در بک‌تست، حالت سایه‌ای، و اگر امن بود در حالت زنده کنترل‌شده.
- Before/after comparison required: yes
- If yes, compare:
- نرخ لغزش ورود نسبت به لنگر سیگنال.
- نرخ ورودهای تعقیب‌شده.
- نرخ رد ورود به دلیل اسپرد یا فرار قیمت.
- نسبت `MFE` (بیشینه سود باز) به سود تحقق‌یافته.
- درصد معاملاتی که پس از سود مناسب دوباره با سود کم یا صفر بسته شده‌اند.
- زمان رسیدن به سر‌به‌سر.
- درصد فعال‌شدن تریلینگ.
- بیشینه افت سرمایه.
- ضریب سود.
- نسبت شارپ.
- بار پردازشی، تاخیر حلقه‌ها، و مصرف حافظه.
- Tests or commands to run:
- `pytest` روی آزمون‌های واحد جدید و آزمون‌های رگرسیون مسیر اجرا.
- اجرای بک‌تست ثابت روی بازه‌های مرجع هر نماد.
- اجرای حالت سایه‌ای با ثبت کامل تیک و تصمیمات ورود/مدیریت.
- در صورت وجود ابزار گزارش‌گیری، تولید گزارش اجرای ورود و مدیریت باز قبل/بعد.
- Behavior that must remain unchanged:
- اگر قابلیت جدید خاموش باشد، رفتار فعلی ربات نباید تغییر معنادار کند.
- منطق خام تولید سیگنال چهار ماژول نباید بدون دلیل مستقل دگرگون شود.
- قرارداد حد ضرر اولیه، حجم‌گذاری، و گیت‌های اصلی ریسک نباید ناخواسته بشکنند.

## Expected Output / Changed Files
- Files expected to change:
- [config/config.yaml](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/config/config.yaml)
- [main.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/main.py)
- [core/orchestrator.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/orchestrator.py)
- [core/data_engine.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/data_engine.py)
- [execution_layer/trade_guardian.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/execution_layer/trade_guardian.py)
- [execution_layer/time_management.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/execution_layer/time_management.py)
- [core/order_validation.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/order_validation.py)
- [documentation/strategy_review/README.md](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/documentation/strategy_review/README.md)
- [documentation/strategy_review/06-filters-risk-execution-and-trade-management.md](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/documentation/strategy_review/06-filters-risk-execution-and-trade-management.md)
- [documentation/strategy_review/07-live-vs-backtest.md](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/documentation/strategy_review/07-live-vs-backtest.md)
- Files expected to be created:
- `execution_layer/tick_entry_controller.py`
- `execution_layer/tick_profit_guard.py`
- `execution_layer/tick_scheduler.py`
- `core/tick_runtime_state.py`
- `core/tick_telemetry.py`
- `tests/test_tick_entry_controller.py`
- `tests/test_tick_profit_guard.py`
- `tests/test_tick_scheduler.py`
- `docs/` یا `documentation/strategy_review/` برای گزارش مقایسه قبل/بعد
- Files that must remain unchanged:
- منطق خام ماژول‌های `ITEE / AVANDRA / Ghost SL / Wall Hunter` مگر اینکه اجرای این تسک ناچار به سازگاری جزئی ثبت‌شده باشد.

## Risks / Regression Watch
- Possible failure modes:
- ورودهای بیش‌ازحد به‌خاطر نویز لحظه‌ای.
- دیر شدن ورود به‌خاطر سخت‌گیری بیش‌ازحد پنجره اجرای تیک‌محور.
- افزایش اختلاف بین بک‌تست و زنده به دلیل نبود تاریخچه کامل تیک.
- بالا رفتن مصرف پردازنده یا قفل‌شدن حلقه‌های پایش.
- شکستن هماهنگی بین قیمت سیگنال، قیمت پرشدن، و لنگر حد ضرر/حد سود.
- تنگ شدن بیش‌ازحد تریلینگ و خفه‌شدن برنده‌ها.
- تبدیل سیستم به دنبال‌کننده قیمت به‌جای شکار ورود باکیفیت.
- Sensitive logic that needs extra review:
- قرارداد قیمت ورود در خرید و فروش.
- منطق `re-anchor` بعد از پرشدن سفارش.
- گیت اسپرد و فاصله مجاز از لنگر سیگنال.
- محاسبه نسبت سود به ریسک روی قیمت تیک در برابر قیمت کندلی.
- منطق جابه‌جایی به سر‌به‌سر و حفاظت سود.
- Rollback or containment note:
- کل قابلیت جدید باید پشت پرچم‌های مستقل و قابل خاموش‌سازی بماند.
- باید حالت «سایه‌ای فقط ثبت کن و وارد نشو» برای همه اجزای جدید موجود باشد.

## Execution Notes
- Suggested implementation path:
- فاز 0: سنجه‌گذاری پایه
- پیش از هر تغییر، خط مبنا از رفتار فعلی ثبت شود.
- برای هر معامله، این داده‌ها ثبت شوند: قیمت سیگنال، قیمت واقعی پرشدن، بهترین قیمت در چند ثانیه نخست بعد از سیگنال، بدترین قیمت در همان بازه، اسپرد لحظه‌ای، زمان بین سیگنال و اجرا، و سود باز بیشینه/کمینه.
- اگر داده کافی برای این سنجه‌ها در گزارش فعلی نیست، اول فقط تله‌متری اضافه شود و هیچ منطق اجرایی تغییر نکند.
- فاز 1: ساخت وضعیت `armed` برای ورود
- پس از تایید کندلی، ربات نباید فوری سفارش بازار بفرستد.
- باید یک «ستاپ مسلح» با فیلدهای زیر ساخته شود:
- نماد
- جهت
- زمان فعال‌سازی
- زمان انقضا
- لنگر ورود
- بازه مجاز ورود
- حداکثر تعقیب قیمت
- سقف مجاز اسپرد
- حالت اعتبار فرضیه
- دلیل لغو احتمالی
- انقضای `armed` باید صریح باشد؛ مثلا با عبور از زمان، شکست ساختار معکوس، فرار قیمت، یا باز شدن بیش‌ازحد اسپرد.
- فاز 2: کنترل‌گر ورود تیک‌محور
- کنترل‌گر ورود باید فقط وقتی سفارش بدهد که همه شروط زیر برقرار باشند:
- قیمت هنوز داخل ناحیه مجاز ورود باشد.
- قیمت از سقف تعقیب مجاز عبور نکرده باشد.
- اسپرد از سقف مجاز نماد و ستاپ بیشتر نباشد.
- حرکت لحظه‌ای ضد جهت در چند تیک اخیر غیرعادی نباشد.
- اگر ورود نیازمند لمس یا بازپس‌گیری ناحیه است، آن رویداد رخ داده باشد.
- اگر قیمت خیلی سریع از ناحیه فرار کرد، ورود حذف شود نه اینکه با تعقیب انجام شود.
- این کنترل‌گر باید سه حالت حداقلی پشتیبانی کند:
- `touch_and_go`
- `reclaim_and_hold`
- `micro_break_confirm`
- حالت فعال هر نماد باید از تنظیمات و پروفایل قابل کنترل باشد.
- فاز 3: کنترل‌گر حفاظت سود تیک‌محور
- بعد از باز شدن معامله، تریلینگ فعلی نباید حذف شود؛ باید یک لایه سبک روی آن قرار بگیرد.
- این لایه باید برای هدف‌های زیر استفاده شود:
- فعال‌سازی زودتر سر‌به‌سر وقتی سود باز معنی‌دار ولی شکننده است.
- قفل‌کردن بخشی از سود وقتی `MFE` بالا رفته اما نشانه کاهش فشار دیده می‌شود.
- جلوگیری از بازگشت کامل معامله از سود خوب به خروج ناچیز.
- این لایه نباید جایگزین ابطال ساختاری شود؛ فقط باید حفاظت سود را سریع‌تر کند.
- منطق پیشنهادی:
- تا قبل از رسیدن به آستانه سود، فقط حد ضرر ساختاری معتبر باشد.
- بعد از رسیدن به سود اولیه، حالت `protect` فعال شود.
- در حالت `protect`، اگر بازپس‌دادن سود از آستانه مشخص گذشت، حد ضرر به‌صورت تیک‌محور نزدیک‌تر شود.
- اگر ساختار همچنان سالم بود ولی بازار مومنتوم کوتاه‌مدت را از دست داد، خروج محافظه‌کارانه مجاز باشد.
- فاز 4: زمان‌بندی پویا
- همه نمادها نباید همیشه با یک آهنگ یکسان پایش شوند.
- باید زمان‌بندی بر اساس وضعیت نماد انجام شود:
- بدون ستاپ: سبک
- ستاپ نزدیک: متوسط
- `armed`: سریع
- معامله باز: سریع
- معامله سوددار در حالت `protect`: سریع‌ترین
- معامله راکد و کم‌اهمیت: بازگشت به حالت سبک
- اگر معماری فعلی اجازه نداد حلقه اصلی این رفتار را تمیز مدیریت کند، یک زمان‌بند سبک جدا برای تیک ساخته شود.
- فاز 5: قرارداد بک‌تست و حالت سایه‌ای
- چون داده تیک کامل تاریخی موجود نیست، باید قرارداد شفاف تعریف شود:
- چه بخش‌هایی در بک‌تست واقعا شبیه‌سازی می‌شوند.
- چه بخش‌هایی فقط به‌صورت تقریبی شبیه‌سازی می‌شوند.
- چه بخش‌هایی فقط در حالت سایه‌ای/زنده معتبرند.
- اگر لازم شد، برای بک‌تست یک حالت محافظه‌کارانه تعریف شود که از داده‌های داخل کندل برای تقریب رفتار تیک استفاده کند، ولی این تقریب باید در سند ریسک صریح ثبت شود.
- فاز 6: گزارش‌گیری و مستندسازی
- همه حالت‌های `armed`, `entered`, `expired`, `protected`, `trailed`, `exited` باید دلیل‌دار ثبت شوند.
- گزارش نهایی باید به زبان تحلیلی جواب این پرسش‌ها را بدهد:
- آیا ورودها بهتر شدند؟
- آیا تعقیب قیمت کمتر شد؟
- آیا سودهای باز کمتر پس داده شدند؟
- آیا افت سرمایه کمتر شد؟
- آیا بار پردازشی قابل قبول ماند؟

## Code areas to inspect first
- [main.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/main.py)
- [core/orchestrator.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/orchestrator.py)
- [core/data_engine.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/data_engine.py)
- [execution_layer/trade_guardian.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/execution_layer/trade_guardian.py)
- [execution_layer/time_management.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/execution_layer/time_management.py)
- [core/order_validation.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/order_validation.py)
- [documentation/strategy_review/00-active-config-map.md](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/documentation/strategy_review/00-active-config-map.md)
- [documentation/strategy_review/06-filters-risk-execution-and-trade-management.md](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/documentation/strategy_review/06-filters-risk-execution-and-trade-management.md)
- [documentation/strategy_review/07-live-vs-backtest.md](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/documentation/strategy_review/07-live-vs-backtest.md)

## Important references
- TASK-0189: Quantify blueprint entry-fill contract mismatch
- TASK-0190: Add explicit blueprint entry-anchor mode
- TASK-0246: Audit trade management on first strong USDJPY cluster
- TASK-0247: Audit strong cluster stall TP source and entry-fill drift
- TASK-0268: Write deep ITEE module documentation and confidence guide
- TASK-0269: Write deep docs for Avandra Ghost and Wall

## Handoff Notes
- این تسک از گفت‌وگوی برنامه‌ریزی استخراج شده و فعلا فقط برای اجرا در آینده ثبت می‌شود.
- هدف این تسک «بهترین استفاده مفید و امن از تیک برای معماری فعلی» است، نه نمایش پیچیدگی فنی یا افزودن فشار پردازشی بی‌هدف.
- اگر مجری در هنگام اجرا بین «ورود تیک‌محور کامل» و «معماری ترکیبی» مردد شد، اولویت با معماری ترکیبی است.
- اگر مجری نتوانست برابری منطقی بک‌تست و زنده را حفظ کند، باید قابلیت را ابتدا فقط در حالت سایه‌ای فعال کند.

## Final Report
- Outcome summary: این فایل فقط به‌عنوان تسک اجرایی آینده ثبت شده و هیچ پیاده‌سازی فنی در این مرحله انجام نشده است.
- Main findings: بهترین مسیر برای این پروژه استفاده ترکیبی از داده کندلی و داده تیک است؛ نه ماندن کامل روی رفتار کندلی و نه بازنویسی کامل به رفتار تمام‌تیک.
- Validation result: اعتبارسنجی فنی اجرا نشده؛ فقط مرز کار، ریسک‌ها، مسیر پیاده‌سازی، و معیارهای سنجش ثبت شده‌اند.
- Changed files: `task_manager/todo/TASK-0270-best-tick-data-utilization-system-2026-04-26_15-02-21.md`
- Follow-up or blocker: اجرای واقعی این تسک باید در نوبت بعدی با حالت مرحله‌ای، پرچم‌های روشن/خاموش، و گزارش قبل/بعد انجام شود.
