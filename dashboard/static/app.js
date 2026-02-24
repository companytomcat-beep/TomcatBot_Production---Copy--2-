const el = (id) => document.getElementById(id);

let robotControlEnabled = null;
let robotProcessRunning = null;
let robotControlMode = "live";
let historyRange = "daily";
let historyChartRows = [];
let historyResizeTimer = null;
let logEventSource = null;
let logBuffer = [];
let logRenderScheduled = false;
let uiLang = "fa";
let overviewPayloadCache = null;
let robotControlStateCache = null;
let openTradesCache = null;
let signalsCache = null;
let historySummaryCache = null;
let logSourceCache = { source: null, sourcePath: null };
let configFormPayloadCache = null;
let configTabMode = "form";
let pageTabMode = "home";
let backtestOptionsCache = null;
let backtestRunsCache = [];
let backtestStatusCache = null;
let selectedBacktestRunId = "";
let backtestLastCompletionToken = "";

const MAX_LOG_BUFFER = 1200;
const LOG_SOURCE = "robot";

const I18N = {
  fa: {
    app_title: "داشبورد عملیاتی تامکت‌بات",
    subtitle: "مانیتورینگ لایه‌به‌لایه + تنظیم امن کانفیگ",
    page_tab_home: "هوم",
    page_tab_settings: "تنظیمات",
    page_tab_backtest: "بک‌تست",
    mode_live: "لایو",
    mode_shadow: "سایه",
    refresh: "به‌روزرسانی",
    reload: "به‌روزرسانی",
    logs_title: "خطاها و لاگ‌های اخیر",
    log_source: "منبع لاگ",
    open_trades_title: "معاملات باز",
    signals_title: "سیگنال‌های اخیر",
    history_title: "تاریخچه معاملات",
    range_daily: "روزانه",
    range_three_day: "۳ روزه",
    range_weekly: "هفتگی",
    range_monthly: "ماهانه",
    range_three_month: "۳ ماهه",
    history_loading: "در حال دریافت تاریخچه از متاتریدر...",
    history_chart_hint_init: "نمودار پس از دریافت تاریخچه نمایش داده می‌شود",
    config_title: "ویرایش کانفیگ",
    config_hint: "بعد از ذخیره، ربات را ری‌لود کن",
    config_tab_form: "تنظیمات سریع",
    config_tab_yaml: "YAML",
    load_form: "بارگذاری فرم",
    save_form: "ذخیره فرم",
    config_form_empty: "فیلد قابل ویرایش پیدا نشد",
    config_form_meta: "تعداد فیلد: {count} | سکشن: {sections}",
    config_form_section: "بخش: {name}",
    config_form_save_ok: "فرم ذخیره شد | بکاپ",
    config_form_load_err: "خطا در بارگذاری فرم",
    config_form_save_err: "خطا در ذخیره فرم",
    write_token_label: "توکن نوشتن (اختیاری)",
    write_token_placeholder: "اگر DASHBOARD_WRITE_TOKEN ست شده",
    load_config: "بارگذاری کانفیگ",
    save_config: "ذخیره کانفیگ",
    health_title: "سلامت سیستم",
    account_title: "حساب معاملاتی",
    market_session_title: "سشن بازار",
    live_prices_title: "قیمت لحظه‌ای نمادها",
    data_layer_title: "لایه داده",
    signal_layer_title: "لایه سیگنال",
    execution_layer_title: "لایه اجرا",
    lbl_last_heartbeat: "آخرین ضربان",
    lbl_heartbeat_age: "سن ضربان",
    lbl_last_log: "آخرین لاگ",
    th_symbol: "نماد",
    th_volume: "حجم",
    th_entry: "ورود",
    th_sl: "حد ضرر (SL)",
    th_tp: "حد سود (TP)",
    th_status: "وضعیت",
    th_time: "زمان",
    th_direction: "جهت",
    th_timeframe: "تایم‌فریم",
    th_price: "قیمت",
    th_profit: "سود/زیان",
    th_bid: "قیمت خرید",
    th_ask: "قیمت فروش",
    th_spread_points: "اسپرد (پوینت)",
    th_confidence: "اعتماد",
    th_exit_price: "قیمت خروج",
    th_net_pnl: "سود/زیان خالص",
    th_close_time: "زمان خروج",
    health_ok: "سالم",
    health_warn: "هشدار",
    health_error: "خرابی بحرانی",
    sec: "ثانیه",
    last_update: "آخرین به‌روزرسانی",
    mode_state_live: "حالت: لایو (ارسال معامله فعال)",
    mode_state_shadow: "حالت: سایه (بدون ارسال معامله)",
    robot_enabled_running: "وضعیت ربات: فعال و در حال اجرا ({mode})",
    robot_enabled_not_running: "وضعیت ربات: فعال است ولی اجرا نشده ({mode})",
    robot_disabled_running: "وضعیت ربات: غیرفعال (پردازه باز است | {mode})",
    robot_disabled: "وضعیت ربات: غیرفعال",
    btn_disable_robot: "غیرفعال کردن ربات",
    btn_run_robot: "اجرای ربات",
    btn_enable_robot: "فعال کردن ربات",
    apply_robot_state: "در حال اعمال وضعیت ربات...",
    robot_started: "ربات در حالت {mode} فعال و اجرا شد.",
    robot_enabled_only: "ربات در حالت {mode} فعال شد ولی اجرا تایید نشد. لاگ را چک کن.",
    robot_stopped: "ربات غیرفعال شد.",
    robot_control_error: "خطا در کنترل ربات",
    saving: "در حال ذخیره...",
    save_ok: "ذخیره شد | بکاپ",
    save_err: "خطا",
    dashboard_load_err: "خطا در بارگذاری داشبورد",
    log_stream_status: "[جریان-لاگ] {msg}",
    log_stream_err: "[خطا-جریان-لاگ] {msg}",
    log_stream_source_changed: "[جریان-لاگ] منبع تغییر کرد -> {src}",
    log_stream_retry: "[جریان-لاگ] اتصال قطع شد، تلاش مجدد...",
    data_summary: "{symbols} نماد | کمبود={missing} | کهنگی={stale}",
    signal_summary: "کاندید={detected} | قبول={accepted} | رد={rejected}",
    exec_summary: "حالت={mode} | باز بروکر={broker} | باز محلی={local} | باز دیتابیس={db} | اختلاف={stale}",
    yes: "بله",
    no: "خیر",
    enabled: "فعال",
    disabled: "غیرفعال",
    chip_data_ok: "سالم",
    chip_data_missing: "کمبود",
    chip_data_stale: "کهنه",
    chip_exec_broker_open: "معامله باز بروکر",
    chip_exec_local_cache: "کش محلی باز",
    chip_exec_db_open: "باز دیتابیس",
    chip_exec_local_gap: "اختلاف محلی",
    chip_exec_closed_24h: "بسته ۲۴ساعت",
    chip_exec_pnl_24h: "سود ۲۴ساعت",
    chip_exec_broker_conn: "اتصال بروکر",
    acc_login: "شماره حساب",
    acc_server: "سرور",
    acc_company: "بروکر",
    acc_currency: "ارز",
    acc_leverage: "اهرم",
    acc_balance: "بالانس",
    acc_equity: "اکوییتی",
    acc_profit: "سود شناور",
    acc_margin: "مارجین",
    acc_free_margin: "فری مارجین",
    acc_margin_level: "سطح مارجین %",
    market_open: "باز",
    market_closed: "بسته",
    market_active_sessions: "سشن‌های فعال",
    market_next_open: "زمان بازگشایی بعدی",
    market_next_close: "زمان بسته‌شدن بعدی",
    market_server_time: "زمان فعلی (UTC)",
    market_weekend: "وضعیت تعطیلی آخر هفته",
    live_prices_summary: "نماد دارای قیمت: {count} از {requested}",
    none: "ندارد",
    session_sydney: "سیدنی",
    session_tokyo: "توکیو",
    session_london: "لندن",
    session_new_york: "نیویورک",
    signal_detected: "کاندید سیگنال",
    signal_accepted: "سیگنال قبول",
    signal_rejected: "سیگنال رد",
    errors: "خطا",
    risk_rejects: "رد مدیریت سرمایه",
    invalid_levels_rejects: "رد سطوح نامعتبر",
    history_source_ok: "تاریخچه واقعی متاتریدر | بازه {range}",
    history_source_err: "خطا در دریافت تاریخچه متاتریدر: {error}",
    hist_total_closed: "کل معاملات بسته",
    hist_wins: "برد",
    hist_losses: "باخت",
    hist_gross_profit: "سود ناخالص",
    hist_gross_loss: "زیان ناخالص",
    hist_net_profit: "سود خالص",
    hist_pf: "پرافیت فکتور",
    hist_win_rate: "نرخ برد %",
    hist_expectancy: "امید ریاضی هر معامله",
    hist_avg_win: "میانگین برد",
    hist_avg_loss: "میانگین باخت",
    chart_no_data: "برای این بازه داده‌ای وجود ندارد",
    chart_empty_hint: "نمودار برای بازه انتخابی خالی است",
    chart_title: "روند سود خالص تجمعی",
    chart_last: "آخرین",
    chart_hint: "تعداد معاملات: {count} | سود خالص تجمعی: {net}",
    status_broker_open: "باز (بروکر)",
    status_open: "باز",
    status_active: "فعال",
    status_closed: "بسته",
    status_unknown: "نامشخص",
    connected: "وصل",
    disconnected: "قطع",
    dir_buy: "خرید",
    dir_sell: "فروش",
    auto_source: "خودکار",
    ok_short: "سالم",
    missing_short: "کمبود",
    stale_short: "کهنه",
    mode_switch_aria: "انتخاب حالت اجرا",
    theme_switch_title: "تغییر تم",
    theme_switch_aria: "تغییر حالت روشن و تاریک",
    lang_switch_title: "تغییر زبان",
    lang_switch_aria: "تغییر زبان رابط کاربری",
    history_range_aria: "انتخاب بازه تاریخچه",
    robot_toggle_title: "فعال/غیرفعال کردن ربات",
    control_update_failed: "خطا در اعمال وضعیت کنترل",
    save_failed: "خطا در ذخیره",
    lang_fa: "فارسی",
    lang_en: "انگلیسی",
    loading: "در حال دریافت...",
    backtest_title: "مرکز بک‌تست",
    backtest_runs_title: "تاریخچه بک‌تست‌ها",
    backtest_result_title: "نتیجه اجرای انتخاب‌شده",
    bt_range_value_label: "مقدار بازه",
    bt_range_unit_label: "واحد بازه",
    bt_range_unit_day: "روز",
    bt_range_unit_month: "ماه",
    bt_timeframe_label: "تایم‌فریم اجرا",
    bt_initial_balance_label: "بالانس شروع (اختیاری)",
    bt_all_symbols_label: "همه نمادها",
    bt_symbols_label: "نمادهای انتخابی",
    bt_symbols_meta: "نماد انتخابی: {selected} از {total}",
    bt_select_all_symbols: "انتخاب همه",
    bt_clear_symbols: "پاک‌کردن",
    bt_reload_runs: "به‌روزرسانی تاریخچه",
    bt_start: "شروع بک‌تست",
    bt_cancel: "توقف بک‌تست",
    bt_progress: "پیشرفت",
    bt_stage: "مرحله",
    bt_stage_idle: "آماده",
    bt_stage_queued: "در صف",
    bt_stage_init: "آماده‌سازی",
    bt_stage_fetch: "دریافت داده",
    bt_stage_simulate: "شبیه‌سازی",
    bt_stage_write_outputs: "ثبت خروجی",
    bt_stage_completed: "تمام شد",
    bt_stage_failed: "خطا",
    bt_run_id: "شناسه اجرا",
    bt_generated: "زمان اجرا",
    bt_range: "بازه",
    bt_tf: "تایم‌فریم",
    bt_symbols: "نمادها",
    bt_trades: "تعداد معامله",
    bt_net: "سود خالص",
    bt_net_pct: "درصد سود",
    bt_pf: "پرافیت فکتور",
    bt_winrate: "نرخ برد",
    bt_dd: "افت سرمایه",
    bt_expectancy: "امید ریاضی",
    bt_final_balance: "بالانس نهایی",
    bt_sym: "نماد",
    bt_sym_trades: "معامله",
    bt_sym_wins: "برد",
    bt_sym_losses: "باخت",
    bt_sym_winrate: "نرخ برد",
    bt_sym_net: "سود خالص",
    bt_sym_gross_profit: "سود ناخالص",
    bt_sym_gross_loss: "زیان ناخالص",
    bt_sym_pf: "پرافیت فکتور",
    bt_sym_avg_pnl: "میانگین سود",
    bt_sym_avg_rr: "میانگین R",
    bt_sym_avg_duration: "میانگین زمان (ساعت)",
    bt_sym_volume: "حجم کل",
    bt_rehab_title: "وضعیت فیلتر بازتوانی خرید",
    bt_rehab_rejects: "ردهای بازتوانی خرید",
    bt_rehab_distinct: "تعداد دلیل یکتا",
    bt_rehab_reason: "دلیل رد",
    bt_rehab_count: "تعداد",
    bt_rehab_no_rows: "برای این اجرا دلیل رد بازتوانی خرید ثبت نشده",
    bt_rehab_reason_local_state_not_bullish: "ساختار محلی صعودی نبود",
    bt_rehab_reason_volume_required: "تایید حجم اجباری پاس نشد",
    bt_rehab_reason_displacement_required: "جابجایی قیمت اجباری پاس نشد",
    bt_rehab_reason_displacement_ratio_too_low: "نسبت جابجایی کمتر از حداقل بود",
    bt_rehab_reason_context_score_too_low: "امتیاز زمینه کمتر از حداقل بود",
    bt_no_symbol_rows: "داده عملکرد نماد برای این اجرا موجود نیست",
    bt_no_runs: "هنوز بک‌تستی ثبت نشده",
    bt_select_run_hint: "برای مشاهده جزئیات، یک اجرا را انتخاب کن",
    bt_starting: "در حال شروع بک‌تست...",
    bt_start_ok: "بک‌تست شروع شد",
    bt_start_err: "شروع بک‌تست ناموفق",
    bt_cancel_ok: "درخواست توقف ارسال شد",
    bt_cancel_err: "توقف بک‌تست ناموفق",
    bt_status_running: "در حال اجرا",
    bt_status_done: "تکمیل شد",
    bt_status_failed: "ناموفق",
    bt_select_symbols_alert: "حداقل یک نماد انتخاب کن",
    bt_job_meta: "شناسه: {run_id} | بازه: {months} | نماد: {symbols}",
    bt_details_loaded: "جزئیات بارگذاری شد",
    parse_failed: "خطا در تجزیه پاسخ",
  },
  en: {
    app_title: "TomcatBot Operations Dashboard",
    subtitle: "Layer-by-layer monitoring + safe config control",
    page_tab_home: "Home",
    page_tab_settings: "Settings",
    page_tab_backtest: "Backtest",
    mode_live: "Live",
    mode_shadow: "Shadow",
    refresh: "Refresh",
    reload: "Reload",
    logs_title: "Recent Errors and Logs",
    log_source: "Log Source",
    open_trades_title: "Open Trades",
    signals_title: "Recent Signals",
    history_title: "Trade History",
    range_daily: "Daily",
    range_three_day: "3 Days",
    range_weekly: "Weekly",
    range_monthly: "Monthly",
    range_three_month: "3 Months",
    history_loading: "Loading trade history from MetaTrader...",
    history_chart_hint_init: "Chart will appear after history is loaded",
    config_title: "Config Editor",
    config_hint: "Reload the robot after saving",
    config_tab_form: "Quick Settings",
    config_tab_yaml: "YAML",
    load_form: "Load Form",
    save_form: "Save Form",
    config_form_empty: "No editable fields found",
    config_form_meta: "Fields: {count} | Sections: {sections}",
    config_form_section: "Section: {name}",
    config_form_save_ok: "Form saved | Backup",
    config_form_load_err: "Failed to load form",
    config_form_save_err: "Failed to save form",
    write_token_label: "Write Token (Optional)",
    write_token_placeholder: "If DASHBOARD_WRITE_TOKEN is set",
    load_config: "Load Config",
    save_config: "Save Config",
    health_title: "System Health",
    account_title: "Trading Account",
    market_session_title: "Market Sessions",
    live_prices_title: "Live Symbol Prices",
    data_layer_title: "Data Layer",
    signal_layer_title: "Signal Layer",
    execution_layer_title: "Execution Layer",
    lbl_last_heartbeat: "Last Heartbeat",
    lbl_heartbeat_age: "Heartbeat Age",
    lbl_last_log: "Last Log",
    th_symbol: "Symbol",
    th_volume: "Volume",
    th_entry: "Entry",
    th_sl: "Stop Loss (SL)",
    th_tp: "Take Profit (TP)",
    th_status: "Status",
    th_time: "Time",
    th_direction: "Direction",
    th_timeframe: "Timeframe",
    th_price: "Price",
    th_profit: "P/L",
    th_bid: "Bid",
    th_ask: "Ask",
    th_spread_points: "Spread (points)",
    th_confidence: "Confidence",
    th_exit_price: "Exit Price",
    th_net_pnl: "Net P/L",
    th_close_time: "Close Time",
    health_ok: "Healthy",
    health_warn: "Warning",
    health_error: "Critical",
    sec: "sec",
    last_update: "Last update",
    mode_state_live: "Mode: Live (order sending enabled)",
    mode_state_shadow: "Mode: Shadow (no order sending)",
    robot_enabled_running: "Robot: enabled and running ({mode})",
    robot_enabled_not_running: "Robot: enabled but not running ({mode})",
    robot_disabled_running: "Robot: disabled (process still running | {mode})",
    robot_disabled: "Robot: disabled",
    btn_disable_robot: "Disable Robot",
    btn_run_robot: "Run Robot",
    btn_enable_robot: "Enable Robot",
    apply_robot_state: "Applying robot state...",
    robot_started: "Robot started in {mode} mode.",
    robot_enabled_only: "Robot enabled in {mode} mode but run is not confirmed. Check logs.",
    robot_stopped: "Robot disabled.",
    robot_control_error: "Robot control error",
    saving: "Saving...",
    save_ok: "Saved | Backup",
    save_err: "Error",
    dashboard_load_err: "Dashboard load error",
    log_stream_status: "[LOG-STREAM] {msg}",
    log_stream_err: "[LOG-STREAM-ERROR] {msg}",
    log_stream_source_changed: "[LOG-STREAM] source changed -> {src}",
    log_stream_retry: "[LOG-STREAM] connection interrupted, retrying...",
    data_summary: "{symbols} symbols | missing={missing} | stale={stale}",
    signal_summary: "detected={detected} | accepted={accepted} | rejected={rejected}",
    exec_summary: "mode={mode} | broker_open={broker} | local_open={local} | db_open={db} | local_gap={stale}",
    yes: "Yes",
    no: "No",
    enabled: "Enabled",
    disabled: "Disabled",
    chip_data_ok: "ok",
    chip_data_missing: "missing",
    chip_data_stale: "stale",
    chip_exec_broker_open: "Broker open",
    chip_exec_local_cache: "Local cache open",
    chip_exec_db_open: "DB open",
    chip_exec_local_gap: "Local gap",
    chip_exec_closed_24h: "Closed 24h",
    chip_exec_pnl_24h: "P/L 24h",
    chip_exec_broker_conn: "Broker connection",
    acc_login: "Login",
    acc_server: "Server",
    acc_company: "Broker",
    acc_currency: "Currency",
    acc_leverage: "Leverage",
    acc_balance: "Balance",
    acc_equity: "Equity",
    acc_profit: "Floating P/L",
    acc_margin: "Margin",
    acc_free_margin: "Free margin",
    acc_margin_level: "Margin level %",
    market_open: "Open",
    market_closed: "Closed",
    market_active_sessions: "Active sessions",
    market_next_open: "Next open time",
    market_next_close: "Next close time",
    market_server_time: "Current time (UTC)",
    market_weekend: "Weekend status",
    live_prices_summary: "Symbols with live prices: {count} of {requested}",
    none: "None",
    session_sydney: "Sydney",
    session_tokyo: "Tokyo",
    session_london: "London",
    session_new_york: "New York",
    signal_detected: "Signals detected",
    signal_accepted: "Signals accepted",
    signal_rejected: "Signals rejected",
    errors: "Errors",
    risk_rejects: "Risk rejects",
    invalid_levels_rejects: "Invalid levels rejects",
    history_source_ok: "Real MetaTrader history | range {range}",
    history_source_err: "MetaTrader history error: {error}",
    hist_total_closed: "Total closed",
    hist_wins: "Wins",
    hist_losses: "Losses",
    hist_gross_profit: "Gross profit",
    hist_gross_loss: "Gross loss",
    hist_net_profit: "Net profit",
    hist_pf: "Profit factor",
    hist_win_rate: "Win rate %",
    hist_expectancy: "Expectancy per trade",
    hist_avg_win: "Average win",
    hist_avg_loss: "Average loss",
    chart_no_data: "No data available for this range",
    chart_empty_hint: "Chart is empty for selected range",
    chart_title: "Cumulative Net Profit Trend",
    chart_last: "Last",
    chart_hint: "Trades: {count} | Cumulative net: {net}",
    status_broker_open: "Open (broker)",
    status_open: "Open",
    status_active: "Active",
    status_closed: "Closed",
    status_unknown: "Unknown",
    connected: "Connected",
    disconnected: "Disconnected",
    dir_buy: "Buy",
    dir_sell: "Sell",
    auto_source: "auto",
    ok_short: "ok",
    missing_short: "missing",
    stale_short: "stale",
    mode_switch_aria: "Execution mode selector",
    theme_switch_title: "Theme switch",
    theme_switch_aria: "Toggle light and dark mode",
    lang_switch_title: "Language switch",
    lang_switch_aria: "Toggle interface language",
    history_range_aria: "History range selector",
    robot_toggle_title: "Enable or disable robot",
    control_update_failed: "Control update failed",
    save_failed: "Save failed",
    lang_fa: "Persian",
    lang_en: "English",
    loading: "Loading...",
    backtest_title: "Backtest Center",
    backtest_runs_title: "Backtest Runs",
    backtest_result_title: "Selected Run Result",
    bt_range_value_label: "Range value",
    bt_range_unit_label: "Range unit",
    bt_range_unit_day: "Day",
    bt_range_unit_month: "Month",
    bt_timeframe_label: "Execution timeframe",
    bt_initial_balance_label: "Initial balance (optional)",
    bt_all_symbols_label: "All symbols",
    bt_symbols_label: "Selected symbols",
    bt_symbols_meta: "Selected symbols: {selected} of {total}",
    bt_select_all_symbols: "Select All",
    bt_clear_symbols: "Clear",
    bt_reload_runs: "Reload History",
    bt_start: "Start Backtest",
    bt_cancel: "Cancel Backtest",
    bt_progress: "Progress",
    bt_stage: "Stage",
    bt_stage_idle: "Idle",
    bt_stage_queued: "Queued",
    bt_stage_init: "Init",
    bt_stage_fetch: "Data Fetch",
    bt_stage_simulate: "Simulation",
    bt_stage_write_outputs: "Writing Outputs",
    bt_stage_completed: "Completed",
    bt_stage_failed: "Failed",
    bt_run_id: "Run ID",
    bt_generated: "Run Time",
    bt_range: "Range",
    bt_tf: "Timeframes",
    bt_symbols: "Symbols",
    bt_trades: "Trades",
    bt_net: "Net PnL",
    bt_net_pct: "Net %",
    bt_pf: "Profit Factor",
    bt_winrate: "Win Rate",
    bt_dd: "Max DD %",
    bt_expectancy: "Expectancy",
    bt_final_balance: "Final Balance",
    bt_sym: "Symbol",
    bt_sym_trades: "Trades",
    bt_sym_wins: "Wins",
    bt_sym_losses: "Losses",
    bt_sym_winrate: "Win Rate",
    bt_sym_net: "Net PnL",
    bt_sym_gross_profit: "Gross Profit",
    bt_sym_gross_loss: "Gross Loss",
    bt_sym_pf: "Profit Factor",
    bt_sym_avg_pnl: "Avg PnL",
    bt_sym_avg_rr: "Avg R",
    bt_sym_avg_duration: "Avg Duration (h)",
    bt_sym_volume: "Total Volume",
    bt_rehab_title: "BUY Rehab Filter Status",
    bt_rehab_rejects: "BUY rehab rejects",
    bt_rehab_distinct: "Distinct reason count",
    bt_rehab_reason: "Reject reason",
    bt_rehab_count: "Count",
    bt_rehab_no_rows: "No BUY rehab reject reasons were recorded for this run",
    bt_rehab_reason_local_state_not_bullish: "Local structure was not bullish",
    bt_rehab_reason_volume_required: "Required volume confirmation failed",
    bt_rehab_reason_displacement_required: "Required displacement failed",
    bt_rehab_reason_displacement_ratio_too_low: "Displacement ratio was below minimum",
    bt_rehab_reason_context_score_too_low: "Context score was below minimum",
    bt_no_symbol_rows: "No symbol performance rows available for this run",
    bt_no_runs: "No backtest run yet",
    bt_select_run_hint: "Select a run to view details",
    bt_starting: "Starting backtest...",
    bt_start_ok: "Backtest started",
    bt_start_err: "Failed to start backtest",
    bt_cancel_ok: "Cancel signal sent",
    bt_cancel_err: "Failed to cancel backtest",
    bt_status_running: "Running",
    bt_status_done: "Completed",
    bt_status_failed: "Failed",
    bt_select_symbols_alert: "Select at least one symbol",
    bt_job_meta: "Run: {run_id} | Period: {months} | Symbols: {symbols}",
    bt_details_loaded: "Details loaded",
    parse_failed: "Failed to parse response",
  },
};

function currentLang() {
  return String(document.documentElement.getAttribute("lang") || "fa").toLowerCase() === "en" ? "en" : "fa";
}

function tr(key, vars = {}) {
  const bundle = I18N[uiLang] || I18N.fa;
  const fallback = I18N.fa[key] ?? key;
  let out = bundle[key] ?? fallback;
  Object.entries(vars || {}).forEach(([k, v]) => {
    out = String(out).replaceAll(`{${k}}`, String(v));
  });
  return out;
}

function currentTheme() {
  return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
}

function applyTheme(theme) {
  const next = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", next);
  try {
    localStorage.setItem("dashboardTheme", next);
  } catch (_) {}
  setTimeout(() => drawHistoryChart(historyChartRows), 20);
}

function applyLanguage(langRaw) {
  const next = String(langRaw || "fa").toLowerCase() === "en" ? "en" : "fa";
  uiLang = next;
  document.documentElement.setAttribute("lang", next);
  document.documentElement.setAttribute("dir", next === "en" ? "ltr" : "rtl");
  try {
    localStorage.setItem("dashboardLang", next);
  } catch (_) {}
  const langToggle = el("langToggle");
  if (langToggle) langToggle.checked = next === "en";
  const langWrap = el("langSwitchWrap");
  if (langWrap) {
    if (next === "en") langWrap.classList.add("en");
    else langWrap.classList.remove("en");
  }
  renderStaticTexts();
  if (overviewPayloadCache) renderOverview(overviewPayloadCache);
  if (robotControlStateCache) setRobotControlUI(robotControlStateCache);
  if (openTradesCache) renderOpenTrades(openTradesCache);
  if (signalsCache) renderSignals(signalsCache);
  if (historySummaryCache) renderHistorySummary(historySummaryCache);
  if (backtestStatusCache) renderBacktestStatus(backtestStatusCache);
  if (backtestRunsCache.length) renderBacktestRuns(backtestRunsCache);
  setTimeout(() => drawHistoryChart(historyChartRows), 20);
}

function esc(v) {
  return String(v ?? "-")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function fmtNum(v, digits = 2) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "-";
  return Number(v).toFixed(digits);
}

function fmtProfitFactor(valueRaw, infiniteRaw = false) {
  if (infiniteRaw) return "∞";
  const num = Number(valueRaw);
  if (Number.isFinite(num)) return fmtNum(num, 2);
  return "-";
}

function finiteNumOrNull(valueRaw) {
  const num = Number(valueRaw);
  return Number.isFinite(num) ? num : null;
}

function resolveBacktestExpectancy(row) {
  const direct = finiteNumOrNull(row?.expectancy_per_trade);
  if (direct !== null) return direct;
  const fallback = finiteNumOrNull(row?.expectancy ?? row?.avg_trade_pnl);
  if (fallback !== null) return fallback;
  return 0;
}

function resolveBacktestFinalBalance(row) {
  const direct = finiteNumOrNull(row?.final_balance);
  if (direct !== null) return direct;
  const initial = finiteNumOrNull(row?.initial_balance);
  const net = finiteNumOrNull(row?.net_profit);
  if (initial !== null && net !== null) return initial + net;
  if (net !== null) return net;
  return 0;
}

function resolveBacktestDrawdownPct(row) {
  const direct = finiteNumOrNull(row?.max_drawdown_pct);
  if (direct !== null) return direct;
  const fallback = finiteNumOrNull(row?.drawdown_pct ?? row?.max_dd_pct ?? row?.max_drawdown);
  if (fallback !== null) return fallback;
  return 0;
}

function fmtDate(v) {
  if (!v) return "-";
  try {
    const d = new Date(v);
    if (Number.isNaN(d.getTime())) return String(v);
    const locale = uiLang === "en" ? "en-US-u-ca-persian-nu-latn" : "fa-IR-u-ca-persian";
    return d.toLocaleString(locale, {
      timeZone: "Asia/Tehran",
      hour12: false,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return String(v);
  }
}

function setStatusChip(node, status, text) {
  if (!node) return;
  node.classList.remove("ok", "warn", "error");
  if (status === "ok") node.classList.add("ok");
  else if (status === "error") node.classList.add("error");
  else node.classList.add("warn");
  node.textContent = text;
}

function normalizeMode(raw) {
  const m = String(raw || "live").trim().toLowerCase();
  return m === "shadow" ? "shadow" : "live";
}

function normalizeHistoryRange(raw) {
  const key = String(raw || "").trim().toLowerCase();
  if (key === "daily" || key === "day" || key === "1d") return "daily";
  if (key === "three_day" || key === "3d" || key === "3day") return "three_day";
  if (key === "weekly" || key === "week" || key === "7d") return "weekly";
  if (key === "monthly" || key === "month" || key === "30d") return "monthly";
  if (key === "three_month" || key === "3m" || key === "90d" || key === "quarterly") return "three_month";
  return "daily";
}

function rangeLabel(key) {
  const k = normalizeHistoryRange(key);
  if (k === "three_day") return tr("range_three_day");
  if (k === "weekly") return tr("range_weekly");
  if (k === "monthly") return tr("range_monthly");
  if (k === "three_month") return tr("range_three_month");
  return tr("range_daily");
}

function modeLabel(mode) {
  return normalizeMode(mode) === "shadow" ? tr("mode_shadow") : tr("mode_live");
}

function mapSignalCounterKey(k) {
  const key = String(k || "").toLowerCase();
  if (I18N[uiLang][key] || I18N.fa[key]) return tr(key);
  return key;
}

function mapOpenTradeStatus(statusRaw) {
  const key = String(statusRaw || "").trim().toLowerCase();
  if (key.includes("broker_open")) return tr("status_broker_open");
  if (key.includes("active")) return tr("status_active");
  if (key.includes("closed")) return tr("status_closed");
  if (key.includes("open")) return tr("status_open");
  return statusRaw ? String(statusRaw) : tr("status_unknown");
}

function mapDirectionLabel(directionRaw) {
  const side = String(directionRaw || "").trim().toUpperCase();
  if (side.startsWith("B")) return tr("dir_buy");
  if (side.startsWith("S")) return tr("dir_sell");
  return side || tr("status_unknown");
}

function mapBuyRehabReasonLabel(reasonRaw) {
  const code = String(reasonRaw || "").trim().toUpperCase();
  if (code === "BUY_REHAB_LOCAL_STATE_NOT_BULLISH") return tr("bt_rehab_reason_local_state_not_bullish");
  if (code === "BUY_REHAB_VOLUME_REQUIRED") return tr("bt_rehab_reason_volume_required");
  if (code === "BUY_REHAB_DISPLACEMENT_REQUIRED") return tr("bt_rehab_reason_displacement_required");
  if (code === "BUY_REHAB_DISPLACEMENT_RATIO_TOO_LOW") return tr("bt_rehab_reason_displacement_ratio_too_low");
  if (code === "BUY_REHAB_CONTEXT_SCORE_TOO_LOW") return tr("bt_rehab_reason_context_score_too_low");
  return code || tr("status_unknown");
}

function mapSessionName(nameRaw) {
  const key = String(nameRaw || "").trim().toLowerCase();
  if (key === "sydney") return tr("session_sydney");
  if (key === "tokyo") return tr("session_tokyo");
  if (key === "london") return tr("session_london");
  if (key === "newyork" || key === "new_york") return tr("session_new_york");
  return String(nameRaw || "");
}

function renderStaticTexts() {
  document.title = tr("app_title");
  const setText = (id, value) => {
    const node = el(id);
    if (node) node.textContent = value;
  };
  setText("dashboardTitle", tr("app_title"));
  setText("dashboardSubtitle", tr("subtitle"));
  setText("pageTabHome", tr("page_tab_home"));
  setText("pageTabSettings", tr("page_tab_settings"));
  setText("pageTabBacktest", tr("page_tab_backtest"));
  setText("modeBtnLive", tr("mode_live"));
  setText("modeBtnShadow", tr("mode_shadow"));
  setText("langFaLabel", tr("lang_fa"));
  setText("langEnLabel", tr("lang_en"));
  setText("refreshBtn", tr("refresh"));
  setText("logsTitle", tr("logs_title"));
  setText("reloadLogsBtn", tr("reload"));
  setText("openTradesTitle", tr("open_trades_title"));
  setText("reloadOpenTradesBtn", tr("reload"));
  setText("signalsTitle", tr("signals_title"));
  setText("reloadSignalsBtn", tr("reload"));
  setText("historyTitle", tr("history_title"));
  setText("reloadHistoryBtn", tr("reload"));
  setText("rangeDaily", tr("range_daily"));
  setText("rangeThreeDay", tr("range_three_day"));
  setText("rangeWeekly", tr("range_weekly"));
  setText("rangeMonthly", tr("range_monthly"));
  setText("rangeThreeMonth", tr("range_three_month"));
  setText("historyStatus", tr("history_loading"));
  setText("historyChartHint", tr("history_chart_hint_init"));
  setText("thOpenSymbol", tr("th_symbol"));
  setText("thOpenDirection", tr("th_direction"));
  setText("thOpenVolume", tr("th_volume"));
  setText("thOpenEntry", tr("th_entry"));
  setText("thOpenSl", tr("th_sl"));
  setText("thOpenTp", tr("th_tp"));
  setText("thOpenProfit", tr("th_profit"));
  setText("thOpenStatus", tr("th_status"));
  setText("thOpenTime", tr("th_time"));
  setText("thSigSymbol", tr("th_symbol"));
  setText("thSigDirection", tr("th_direction"));
  setText("thSigTf", tr("th_timeframe"));
  setText("thSigPrice", tr("th_price"));
  setText("thSigConfidence", tr("th_confidence"));
  setText("thSigTime", tr("th_time"));
  setText("thHistSymbol", tr("th_symbol"));
  setText("thHistDirection", tr("th_direction"));
  setText("thHistVolume", tr("th_volume"));
  setText("thHistExitPrice", tr("th_exit_price"));
  setText("thHistNetPnl", tr("th_net_pnl"));
  setText("thHistCloseTime", tr("th_close_time"));
  setText("configTitle", tr("config_title"));
  setText("configHint", tr("config_hint"));
  setText("configTabForm", tr("config_tab_form"));
  setText("configTabYaml", tr("config_tab_yaml"));
  setText("reloadConfigFormBtn", tr("load_form"));
  setText("saveConfigFormBtn", tr("save_form"));
  setText("writeTokenLabel", tr("write_token_label"));
  setText("reloadConfigBtn", tr("load_config"));
  setText("saveConfigBtn", tr("save_config"));
  setText("healthTitle", tr("health_title"));
  setText("accountTitle", tr("account_title"));
  setText("marketSessionTitle", tr("market_session_title"));
  setText("livePricesTitle", tr("live_prices_title"));
  setText("reloadLivePricesBtn", tr("reload"));
  setText("thLiveSymbol", tr("th_symbol"));
  setText("thLiveBid", tr("th_bid"));
  setText("thLiveAsk", tr("th_ask"));
  setText("thLiveSpread", tr("th_spread_points"));
  setText("thLiveTime", tr("th_time"));
  setText("labelLastHeartbeat", tr("lbl_last_heartbeat"));
  setText("labelHeartbeatAge", tr("lbl_heartbeat_age"));
  setText("labelLastLog", tr("lbl_last_log"));
  setText("dataLayerTitle", tr("data_layer_title"));
  setText("signalLayerTitle", tr("signal_layer_title"));
  setText("executionLayerTitle", tr("execution_layer_title"));
  setText("backtestTitle", tr("backtest_title"));
  setText("backtestRunsTitle", tr("backtest_runs_title"));
  setText("backtestResultTitle", tr("backtest_result_title"));
  setText("btRangeValueLabel", tr("bt_range_value_label"));
  setText("btRangeUnitLabel", tr("bt_range_unit_label"));
  setText("btTimeframeLabel", tr("bt_timeframe_label"));
  setText("btInitialBalanceLabel", tr("bt_initial_balance_label"));
  setText("btAllSymbolsLabel", tr("bt_all_symbols_label"));
  setText("btSymbolsLabel", tr("bt_symbols_label"));
  setText("btSelectAllSymbolsBtn", tr("bt_select_all_symbols"));
  setText("btClearSymbolsBtn", tr("bt_clear_symbols"));
  setText("reloadBacktestRunsBtn", tr("bt_reload_runs"));
  setText("startBacktestBtn", tr("bt_start"));
  setText("cancelBacktestBtn", tr("bt_cancel"));
  setText("thBtRunId", tr("bt_run_id"));
  setText("thBtGenerated", tr("bt_generated"));
  setText("thBtRange", tr("bt_range"));
  setText("thBtTf", tr("bt_tf"));
  setText("thBtSymbols", tr("bt_symbols"));
  setText("thBtTrades", tr("bt_trades"));
  setText("thBtNet", tr("bt_net"));
  setText("thBtNetPct", tr("bt_net_pct"));
  setText("thBtPf", tr("bt_pf"));
  setText("thBtWinrate", tr("bt_winrate"));
  setText("thBtDd", tr("bt_dd"));
  setText("thBtExpectancy", tr("bt_expectancy"));
  setText("thBtFinalBalance", tr("bt_final_balance"));
  setText("thBtSym", tr("bt_sym"));
  setText("thBtSymTrades", tr("bt_sym_trades"));
  setText("thBtSymWins", tr("bt_sym_wins"));
  setText("thBtSymLosses", tr("bt_sym_losses"));
  setText("thBtSymWinrate", tr("bt_sym_winrate"));
  setText("thBtSymNet", tr("bt_sym_net"));
  setText("thBtSymGrossProfit", tr("bt_sym_gross_profit"));
  setText("thBtSymGrossLoss", tr("bt_sym_gross_loss"));
  setText("thBtSymPf", tr("bt_sym_pf"));
  setText("thBtSymAvgPnl", tr("bt_sym_avg_pnl"));
  setText("thBtSymAvgRr", tr("bt_sym_avg_rr"));
  setText("thBtSymAvgDuration", tr("bt_sym_avg_duration"));
  setText("thBtSymVolume", tr("bt_sym_volume"));
  setText("backtestRehabTitle", tr("bt_rehab_title"));
  setText("thBtRehabReason", tr("bt_rehab_reason"));
  setText("thBtRehabCount", tr("bt_rehab_count"));
  setText("backtestProgressLabel", `${tr("bt_progress")}: 0%`);
  setText("backtestProgressStage", `${tr("bt_stage")}: ${tr("bt_stage_idle")}`);
  const btSymMeta = el("backtestSymbolsMeta");
  if (btSymMeta) btSymMeta.textContent = tr("bt_symbols_meta", { selected: 0, total: 0 });
  const btRangeUnit = el("backtestRangeUnit");
  if (btRangeUnit) {
    const dayOpt = btRangeUnit.querySelector('option[value="day"]');
    const monthOpt = btRangeUnit.querySelector('option[value="month"]');
    if (dayOpt) dayOpt.textContent = tr("bt_range_unit_day");
    if (monthOpt) monthOpt.textContent = tr("bt_range_unit_month");
  }

  const tokenNode = el("writeToken");
  if (tokenNode) tokenNode.setAttribute("placeholder", tr("write_token_placeholder"));
  const modeWrap = el("robotModeSwitch");
  if (modeWrap) modeWrap.setAttribute("aria-label", tr("mode_switch_aria"));
  const rangeWrap = el("historyRangeSwitch");
  if (rangeWrap) rangeWrap.setAttribute("aria-label", tr("history_range_aria"));
  const robotToggle = el("robotToggleBtn");
  if (robotToggle) robotToggle.setAttribute("title", tr("robot_toggle_title"));
  const themeWrap = el("themeSwitchWrap");
  if (themeWrap) themeWrap.setAttribute("title", tr("theme_switch_title"));
  const themeToggle = el("themeToggle");
  if (themeToggle) themeToggle.setAttribute("aria-label", tr("theme_switch_aria"));
  const langWrap = el("langSwitchWrap");
  if (langWrap) langWrap.setAttribute("title", tr("lang_switch_title"));
  const langToggle = el("langToggle");
  if (langToggle) langToggle.setAttribute("aria-label", tr("lang_switch_aria"));
  const logSourceNode = el("logSourceLabel");
  if (logSourceNode && (!String(logSourceNode.textContent || "").includes("|"))) {
    logSourceNode.textContent = `${tr("log_source")}: -`;
  }
  const healthNode = el("healthStatus");
  if (healthNode && !overviewPayloadCache) setStatusChip(healthNode, "warn", tr("loading"));
  const robotToggleText = el("robotToggleBtn");
  if (robotToggleText && !robotControlStateCache) robotToggleText.textContent = tr("loading");
  if (!robotControlStateCache) {
    const robotState = el("robotControlState");
    if (robotState) setStatusChip(robotState, "warn", tr("loading"));
    const modeState = el("robotModeState");
    if (modeState) setStatusChip(modeState, "warn", tr("loading"));
  }
  if (!overviewPayloadCache) {
    const accStatus = el("accountStatus");
    if (accStatus) setStatusChip(accStatus, "warn", tr("loading"));
    const sessStatus = el("marketSessionStatus");
    if (sessStatus) setStatusChip(sessStatus, "warn", tr("loading"));
    const liveSummary = el("livePricesSummary");
    if (liveSummary) liveSummary.textContent = tr("loading");
  }
  if (configFormPayloadCache) {
    renderConfigForm(configFormPayloadCache);
  }
  setLogSourceLabel(logSourceCache.source, logSourceCache.sourcePath);
}

function cssVar(name, fallback = "") {
  try {
    const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return v || fallback;
  } catch {
    return fallback;
  }
}

function drawHistoryChart(rows) {
  const canvas = el("historyChart");
  const hint = el("historyChartHint");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const rect = canvas.getBoundingClientRect();
  const width = Math.max(320, Math.floor(rect.width || canvas.clientWidth || 640));
  const height = Math.max(180, Math.floor(rect.height || canvas.clientHeight || 230));
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.floor(width * dpr);
  canvas.height = Math.floor(height * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, width, height);

  const stroke = cssVar("--stroke", "rgba(34,127,153,0.2)");
  const ink = cssVar("--ink-1", "#2f424b");
  const muted = cssVar("--muted", "#5f7884");
  const buy = cssVar("--siemens-green", "#00b27f");
  const sell = cssVar("--err", "#e24662");
  const teal = cssVar("--teal", "#13b9b7");
  const sky = cssVar("--sky", "#4eb6ff");

  const sourceRows = Array.isArray(rows) ? rows : [];
  const sorted = sourceRows
    .filter((r) => Number.isFinite(Number(r?.net_profit)))
    .slice()
    .sort((a, b) => new Date(a?.closed_at || 0).getTime() - new Date(b?.closed_at || 0).getTime());

  if (!sorted.length) {
    ctx.fillStyle = muted;
    ctx.font = "13px Vazirmatn, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(tr("chart_no_data"), width / 2, height / 2);
    if (hint) hint.textContent = tr("chart_empty_hint");
    return;
  }

  const pnl = sorted.map((r) => Number(r.net_profit || 0));
  const cumulative = [];
  let run = 0;
  for (let i = 0; i < pnl.length; i += 1) {
    run += pnl[i];
    cumulative.push(run);
  }

  const padLeft = 48;
  const padRight = 14;
  const padTop = 14;
  const padBottom = 18;
  const chartGap = 12;
  const upperHeight = Math.max(94, Math.floor((height - padTop - padBottom - chartGap) * 0.67));
  const topRect = {
    x: padLeft,
    y: padTop,
    w: Math.max(120, width - padLeft - padRight),
    h: upperHeight,
  };
  const bottomRect = {
    x: padLeft,
    y: topRect.y + topRect.h + chartGap,
    w: topRect.w,
    h: Math.max(48, height - (topRect.y + topRect.h + chartGap) - padBottom),
  };

  let minCum = Math.min(...cumulative, 0);
  let maxCum = Math.max(...cumulative, 0);
  if (Math.abs(maxCum - minCum) < 1e-9) {
    minCum -= 1;
    maxCum += 1;
  }
  const cumMargin = (maxCum - minCum) * 0.12;
  minCum -= cumMargin;
  maxCum += cumMargin;

  const xStep = sorted.length > 1 ? topRect.w / (sorted.length - 1) : 0;
  const xAt = (idx) => topRect.x + (sorted.length === 1 ? topRect.w / 2 : idx * xStep);
  const yCum = (v) => topRect.y + ((maxCum - v) / (maxCum - minCum)) * topRect.h;

  ctx.strokeStyle = stroke;
  ctx.lineWidth = 1;
  ctx.fillStyle = muted;
  ctx.font = "11px Vazirmatn, sans-serif";
  ctx.textAlign = "right";
  for (let i = 0; i <= 4; i += 1) {
    const y = topRect.y + (topRect.h / 4) * i;
    const val = maxCum - ((maxCum - minCum) / 4) * i;
    ctx.beginPath();
    ctx.moveTo(topRect.x, y);
    ctx.lineTo(topRect.x + topRect.w, y);
    ctx.stroke();
    ctx.fillText(fmtNum(val, 2), topRect.x - 6, y + 3);
  }

  if (minCum <= 0 && maxCum >= 0) {
    const yZero = yCum(0);
    ctx.save();
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = "rgba(245,166,35,0.7)";
    ctx.beginPath();
    ctx.moveTo(topRect.x, yZero);
    ctx.lineTo(topRect.x + topRect.w, yZero);
    ctx.stroke();
    ctx.restore();
  }

  ctx.beginPath();
  cumulative.forEach((v, i) => {
    const x = xAt(i);
    const y = yCum(v);
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });

  const areaGradient = ctx.createLinearGradient(0, topRect.y, 0, topRect.y + topRect.h);
  areaGradient.addColorStop(0, "rgba(78,182,255,0.28)");
  areaGradient.addColorStop(1, "rgba(78,182,255,0.02)");
  ctx.lineTo(xAt(cumulative.length - 1), topRect.y + topRect.h);
  ctx.lineTo(xAt(0), topRect.y + topRect.h);
  ctx.closePath();
  ctx.fillStyle = areaGradient;
  ctx.fill();

  ctx.beginPath();
  cumulative.forEach((v, i) => {
    const x = xAt(i);
    const y = yCum(v);
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  const lineGradient = ctx.createLinearGradient(topRect.x, 0, topRect.x + topRect.w, 0);
  lineGradient.addColorStop(0, teal);
  lineGradient.addColorStop(1, sky);
  ctx.strokeStyle = lineGradient;
  ctx.lineWidth = 2.4;
  ctx.stroke();

  for (let i = 0; i < cumulative.length; i += 1) {
    const x = xAt(i);
    const y = yCum(cumulative[i]);
    const dotColor = pnl[i] >= 0 ? buy : sell;
    ctx.beginPath();
    ctx.arc(x, y, 3.2, 0, Math.PI * 2);
    ctx.fillStyle = dotColor;
    ctx.fill();
    ctx.strokeStyle = "rgba(255,255,255,0.85)";
    ctx.lineWidth = 1;
    ctx.stroke();
  }

  const maxAbsPnl = Math.max(...pnl.map((v) => Math.abs(v)), 1e-9);
  const yZeroBars = bottomRect.y + bottomRect.h / 2;
  ctx.strokeStyle = stroke;
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(bottomRect.x, yZeroBars);
  ctx.lineTo(bottomRect.x + bottomRect.w, yZeroBars);
  ctx.stroke();

  const barWidth = Math.max(2, Math.min(10, bottomRect.w / Math.max(18, pnl.length * 1.9)));
  for (let i = 0; i < pnl.length; i += 1) {
    const v = pnl[i];
    const h = (Math.abs(v) / maxAbsPnl) * (bottomRect.h / 2 - 3);
    const x = xAt(i) - barWidth / 2;
    const y = v >= 0 ? yZeroBars - h : yZeroBars;
    ctx.fillStyle = v >= 0 ? "rgba(15,177,120,0.55)" : "rgba(226,70,98,0.55)";
    ctx.fillRect(x, y, barWidth, h);
  }

  ctx.fillStyle = ink;
  ctx.font = "12px Vazirmatn, sans-serif";
  ctx.textAlign = "left";
  ctx.fillText(tr("chart_title"), topRect.x + 4, topRect.y + 14);
  ctx.textAlign = "right";
  ctx.fillText(
    `${tr("chart_last")}: ${fmtNum(cumulative[cumulative.length - 1], 2)}`,
    topRect.x + topRect.w - 4,
    topRect.y + 14
  );

  if (hint) {
    const last = cumulative[cumulative.length - 1];
    hint.textContent = tr("chart_hint", { count: sorted.length, net: fmtNum(last, 2) });
  }
}

function setHistoryRangeUI(nextRange) {
  historyRange = normalizeHistoryRange(nextRange);
  const wrap = el("historyRangeSwitch");
  if (!wrap) return;
  const btns = wrap.querySelectorAll(".range-btn");
  btns.forEach((btn) => {
    const btnRange = normalizeHistoryRange(btn.dataset.range);
    btn.classList.remove("active");
    if (btnRange === historyRange) btn.classList.add("active");
  });
}

function setRobotModeUI(modeRaw) {
  const mode = normalizeMode(modeRaw);
  robotControlMode = mode;
  const modeState = el("robotModeState");
  if (modeState) {
    if (mode === "shadow") setStatusChip(modeState, "warn", tr("mode_state_shadow"));
    else setStatusChip(modeState, "ok", tr("mode_state_live"));
  }
  const wrap = el("robotModeSwitch");
  if (!wrap) return;
  const btns = wrap.querySelectorAll(".mode-btn");
  btns.forEach((btn) => {
    const btnMode = normalizeMode(btn.dataset.mode);
    btn.classList.remove("active-live", "active-shadow");
    if (btnMode === mode) {
      btn.classList.add(mode === "shadow" ? "active-shadow" : "active-live");
    }
  });
}

function getSelectedModeFromUI() {
  const wrap = el("robotModeSwitch");
  if (!wrap) return robotControlMode || "live";
  const active = wrap.querySelector(".mode-btn.active-live, .mode-btn.active-shadow");
  if (!active) return robotControlMode || "live";
  return normalizeMode(active.dataset.mode);
}

function renderLayerChips(container, mapObj, mapper) {
  if (!container) return;
  container.innerHTML = "";
  Object.entries(mapObj || {}).forEach(([key, value]) => {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.textContent = mapper(key, value);
    container.appendChild(chip);
  });
}

async function fetchJson(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`${res.status} - ${txt}`);
  }
  return await res.json();
}

function setRobotControlUI(state) {
  const statusNode = el("robotControlState");
  const btn = el("robotToggleBtn");
  if (!statusNode || !btn) return;
  robotControlStateCache = state || {};

  const enabled = !!state?.enabled;
  const running = !!(state?.process_running ?? state?.process?.process_running);
  const mode = normalizeMode(state?.mode);
  robotControlEnabled = enabled;
  robotProcessRunning = running;
  robotControlMode = mode;
  setRobotModeUI(mode);

  if (enabled && running) {
    setStatusChip(statusNode, "ok", tr("robot_enabled_running", { mode: modeLabel(mode) }));
    btn.textContent = tr("btn_disable_robot");
    btn.classList.add("running");
    btn.classList.remove("stopped");
    return;
  }

  if (enabled && !running) {
    setStatusChip(statusNode, "warn", tr("robot_enabled_not_running", { mode: modeLabel(mode) }));
    btn.textContent = tr("btn_run_robot");
    btn.classList.add("stopped");
    btn.classList.remove("running");
    return;
  }

  if (!enabled && running) {
    setStatusChip(statusNode, "warn", tr("robot_disabled_running", { mode: modeLabel(mode) }));
    btn.textContent = tr("btn_enable_robot");
    btn.classList.add("stopped");
    btn.classList.remove("running");
    return;
  }

  setStatusChip(statusNode, "error", tr("robot_disabled"));
  btn.textContent = tr("btn_enable_robot");
  btn.classList.add("stopped");
  btn.classList.remove("running");
}

async function loadRobotControlStatus() {
  const data = await fetchJson("/api/control/status");
  setRobotControlUI(data || {});
}

async function toggleRobotControl() {
  let nextEnabled = !(robotControlEnabled === true);
  if (robotControlEnabled === true && robotProcessRunning === false) {
    nextEnabled = true;
  }

  const token = el("writeToken")?.value || localStorage.getItem("dashboardWriteToken") || "";
  const headers = { "Content-Type": "application/json" };
  if (token) headers["X-Dashboard-Token"] = token;

  const selectedMode = getSelectedModeFromUI();
  const reason = nextEnabled
    ? (robotProcessRunning === false ? `enable_and_start_from_dashboard_${selectedMode}` : `enable_from_dashboard_${selectedMode}`)
    : "disable_from_dashboard";

  const res = await fetch("/api/control/set", {
    method: "POST",
    headers,
    body: JSON.stringify({ enabled: nextEnabled, mode: selectedMode, reason }),
  });

  const payload = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(payload?.detail || tr("control_update_failed"));
  }

  if (token) localStorage.setItem("dashboardWriteToken", token);
  setRobotControlUI(payload);
  return payload;
}

function renderOpenTrades(rows) {
  const table = el("openTradesTable");
  if (!table) return;
  openTradesCache = Array.isArray(rows) ? rows.slice() : [];
  const tbody = table.querySelector("tbody");
  tbody.innerHTML = "";
  (openTradesCache || []).forEach((r) => {
    const row = document.createElement("tr");
    const side = String(r?.type || r?.direction || r?.side || "").toUpperCase();
    const sideClass = side.startsWith("B") ? "tag-buy" : side.startsWith("S") ? "tag-sell" : "";
    const profitNum = Number(r?.profit);
    const hasProfit = Number.isFinite(profitNum);
    const profitClass = hasProfit ? (profitNum > 0 ? "tag-buy" : profitNum < 0 ? "tag-sell" : "") : "";
    row.innerHTML = `
      <td>${esc(r.symbol)}</td>
      <td class="${sideClass}">${esc(mapDirectionLabel(side))}</td>
      <td>${esc(r.volume)}</td>
      <td>${fmtNum(r.entry, 5)}</td>
      <td>${fmtNum(r.sl, 5)}</td>
      <td>${fmtNum(r.tp, 5)}</td>
      <td class="${profitClass}">${hasProfit ? fmtNum(profitNum, 2) : "-"}</td>
      <td>${esc(mapOpenTradeStatus(r.status))}</td>
      <td>${fmtDate(r.opened_at)}</td>
    `;
    tbody.appendChild(row);
  });
}

function renderSignals(rows) {
  const table = el("signalsTable");
  if (!table) return;
  signalsCache = Array.isArray(rows) ? rows.slice() : [];
  const tbody = table.querySelector("tbody");
  tbody.innerHTML = "";
  (signalsCache || []).forEach((r) => {
    const side = String(r.side || "").toUpperCase();
    const sideClass = side.startsWith("B") ? "tag-buy" : side.startsWith("S") ? "tag-sell" : "";
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${esc(r.pair)}</td>
      <td class="${sideClass}">${esc(mapDirectionLabel(side))}</td>
      <td>${esc(r.timeframe)}</td>
      <td>${fmtNum(r.price, 5)}</td>
      <td>${fmtNum(r.confidence, 2)}</td>
      <td>${fmtDate(r.timestamp)}</td>
    `;
    tbody.appendChild(tr);
  });
}

function renderHistoryTrades(rows) {
  const table = el("historyTradesTable");
  if (!table) return;
  const tbody = table.querySelector("tbody");
  tbody.innerHTML = "";
  historyChartRows = Array.isArray(rows) ? rows.slice() : [];
  (rows || []).forEach((r) => {
    const side = String(r.direction || "").toUpperCase();
    const sideClass = side.startsWith("B") ? "tag-buy" : side.startsWith("S") ? "tag-sell" : "";
    const net = Number(r.net_profit ?? 0);
    const pnlClass = net > 0 ? "tag-buy" : net < 0 ? "tag-sell" : "";
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${esc(r.symbol)}</td>
      <td class="${sideClass}">${esc(mapDirectionLabel(side))}</td>
      <td>${fmtNum(r.volume, 2)}</td>
      <td>${fmtNum(r.exit_price, 5)}</td>
      <td class="${pnlClass}">${fmtNum(net, 2)}</td>
      <td>${fmtDate(r.closed_at)}</td>
    `;
    tbody.appendChild(tr);
  });
  drawHistoryChart(historyChartRows);
}

function renderHistorySummary(payload) {
  historySummaryCache = payload || {};
  const status = el("historyStatus");
  const chips = el("historySummaryChips");
  const summary = payload?.summary || {};
  const pf = fmtProfitFactor(summary?.profit_factor, summary?.profit_factor_infinite);

  if (status) {
    const label = rangeLabel(payload?.range);
    if (payload?.ok) {
      status.textContent = tr("history_source_ok", { range: label });
    } else {
      status.textContent = tr("history_source_err", { error: payload?.error || tr("status_unknown") });
    }
  }

  renderLayerChips(
    chips,
    {
      [tr("hist_total_closed")]: summary.total_closed ?? 0,
      [tr("hist_wins")]: summary.wins ?? 0,
      [tr("hist_losses")]: summary.losses ?? 0,
      [tr("hist_gross_profit")]: fmtNum(summary.gross_profit ?? 0, 2),
      [tr("hist_gross_loss")]: fmtNum(summary.gross_loss ?? 0, 2),
      [tr("hist_net_profit")]: fmtNum(summary.net_profit ?? 0, 2),
      [tr("hist_pf")]: pf,
      [tr("hist_win_rate")]: fmtNum(summary.win_rate_percent ?? 0, 1),
      [tr("hist_expectancy")]: fmtNum(summary.expectancy_per_trade ?? 0, 2),
      [tr("hist_avg_win")]: fmtNum(summary.avg_win ?? 0, 2),
      [tr("hist_avg_loss")]: fmtNum(summary.avg_loss ?? 0, 2),
    },
    (k, v) => `${k}: ${v}`
  );
}

function renderAccountCard(market) {
  const statusNode = el("accountStatus");
  const chips = el("accountChips");
  const connected = !!market?.connected;
  if (statusNode) {
    setStatusChip(statusNode, connected ? "ok" : "warn", connected ? tr("connected") : tr("disconnected"));
  }
  const account = market?.account || {};
  const leverage = Number(account?.leverage || 0) > 0 ? `1:${Number(account.leverage)}` : "-";
  renderLayerChips(
    chips,
    {
      [tr("acc_login")]: account?.login ?? "-",
      [tr("acc_server")]: account?.server ?? "-",
      [tr("acc_company")]: account?.company ?? "-",
      [tr("acc_currency")]: account?.currency ?? "-",
      [tr("acc_leverage")]: leverage,
      [tr("acc_balance")]: fmtNum(account?.balance, 2),
      [tr("acc_equity")]: fmtNum(account?.equity, 2),
      [tr("acc_profit")]: fmtNum(account?.profit, 2),
      [tr("acc_margin")]: fmtNum(account?.margin, 2),
      [tr("acc_free_margin")]: fmtNum(account?.margin_free, 2),
      [tr("acc_margin_level")]: fmtNum(account?.margin_level, 2),
    },
    (k, v) => `${k}: ${v}`
  );
}

function renderMarketSessionCard(market) {
  const statusNode = el("marketSessionStatus");
  const chips = el("marketSessionChips");
  const session = market?.session || {};
  const isOpen = !!session?.is_fx_open;
  if (statusNode) {
    setStatusChip(statusNode, isOpen ? "ok" : "warn", isOpen ? tr("market_open") : tr("market_closed"));
  }
  const activeSessions = Array.isArray(session?.active_sessions)
    ? session.active_sessions.map((s) => mapSessionName(s)).filter(Boolean)
    : [];
  const sessionSep = uiLang === "en" ? ", " : "، ";
  renderLayerChips(
    chips,
    {
      [tr("market_active_sessions")]: activeSessions.length ? activeSessions.join(sessionSep) : tr("none"),
      [tr("market_weekend")]: session?.is_weekend_now ? tr("yes") : tr("no"),
      [tr("market_server_time")]: fmtDate(session?.server_time_utc),
      [tr("market_next_open")]: fmtDate(session?.next_open_utc),
      [tr("market_next_close")]: fmtDate(session?.next_close_utc),
    },
    (k, v) => `${k}: ${v}`
  );
}

function renderLivePricesTable(market) {
  const summary = el("livePricesSummary");
  const table = el("livePricesTable");
  if (!table) return;
  const tbody = table.querySelector("tbody");
  if (!tbody) return;
  const rows = Array.isArray(market?.prices) ? market.prices : [];
  if (summary) {
    summary.textContent = tr("live_prices_summary", {
      count: Number(market?.price_count ?? rows.length ?? 0),
      requested: Number(market?.requested_symbol_count ?? rows.length ?? 0),
    });
  }
  tbody.innerHTML = "";
  rows.forEach((r) => {
    const row = document.createElement("tr");
    const digits = Number.isFinite(Number(r?.digits)) ? Number(r.digits) : 5;
    row.innerHTML = `
      <td>${esc(r?.symbol)}</td>
      <td>${fmtNum(r?.bid, digits)}</td>
      <td>${fmtNum(r?.ask, digits)}</td>
      <td>${fmtNum(r?.spread_points, 1)}</td>
      <td>${fmtDate(r?.tick_time)}</td>
    `;
    tbody.appendChild(row);
  });
}

function setLogSourceLabel(source, sourcePath) {
  const node = el("logSourceLabel");
  if (!node) return;
  logSourceCache = { source, sourcePath };
  const src = source || tr("auto_source");
  node.textContent = `${tr("log_source")}: ${src}${sourcePath ? ` | ${sourcePath}` : ""}`;
}

function setLogBuffer(lines) {
  logBuffer = Array.isArray(lines) ? lines.slice(-MAX_LOG_BUFFER) : [];
  scheduleLogRender();
}

function appendLogLine(line) {
  if (!line) return;
  logBuffer.push(String(line));
  if (logBuffer.length > MAX_LOG_BUFFER) {
    logBuffer = logBuffer.slice(-MAX_LOG_BUFFER);
  }
  scheduleLogRender();
}

function renderLogView() {
  const pre = el("logTail");
  if (!pre) {
    logRenderScheduled = false;
    return;
  }
  pre.textContent = logBuffer.join("\n");
  pre.scrollTop = pre.scrollHeight;
  logRenderScheduled = false;
}

function scheduleLogRender() {
  if (logRenderScheduled) return;
  logRenderScheduled = true;
  if (typeof window !== "undefined" && typeof window.requestAnimationFrame === "function") {
    window.requestAnimationFrame(renderLogView);
    return;
  }
  setTimeout(renderLogView, 0);
}

function stopLogStream() {
  if (!logEventSource) return;
  try {
    logEventSource.close();
  } catch (_) {}
  logEventSource = null;
}

function startLogStream() {
  stopLogStream();
  const streamUrl = `/api/logs/live?source=${encodeURIComponent(LOG_SOURCE)}`;
  logEventSource = new EventSource(streamUrl);

  logEventSource.onmessage = (ev) => {
    try {
      const payload = JSON.parse(ev.data || "{}");
      if (payload.source || payload.source_path) {
        setLogSourceLabel(payload.source, payload.source_path);
      }
      if (payload.type === "line") {
        appendLogLine(payload.line);
      } else if (payload.type === "status") {
        appendLogLine(tr("log_stream_status", { msg: payload.message || tr("status_unknown") }));
      } else if (payload.type === "error") {
        appendLogLine(tr("log_stream_err", { msg: payload.message || tr("status_unknown") }));
      } else if (payload.type === "source_changed") {
        appendLogLine(tr("log_stream_source_changed", { src: payload.source || "-" }));
      }
    } catch (err) {
      appendLogLine(tr("log_stream_err", { msg: `${tr("parse_failed")}: ${String(err)}` }));
    }
  };

  logEventSource.onerror = () => {
    appendLogLine(tr("log_stream_retry"));
  };
}

function renderOverview(data) {
  overviewPayloadCache = data || {};
  const health = overviewPayloadCache.health || {};
  const layers = Object.fromEntries((overviewPayloadCache.layers || []).map((x) => [x.name, x]));

  setStatusChip(
    el("healthStatus"),
    health.status || "warn",
    health.status === "ok" ? tr("health_ok") : health.status === "error" ? tr("health_error") : tr("health_warn")
  );

  el("lastHeartbeat").textContent = fmtDate(health.last_heartbeat_time);
  el("heartbeatAge").textContent =
    health.heartbeat_age_sec != null ? `${fmtNum(health.heartbeat_age_sec, 0)} ${tr("sec")}` : "-";
  el("lastLog").textContent = fmtDate(health.last_log_time);

  const dataLayer = layers.data_layer || {};
  const tfMap = dataLayer.details?.timeframes || {};
  const tfValues = Object.values(tfMap || {});
  const symbolsCount = tfValues.length ? Math.max(...tfValues.map((v) => Number(v?.symbols_total || 0))) : 0;
  const missing = tfValues.reduce((acc, v) => acc + Number(v?.missing || 0), 0);
  const stale = tfValues.reduce((acc, v) => acc + Number(v?.stale || 0), 0);
  el("dataSummary").textContent = tr("data_summary", { symbols: symbolsCount, missing, stale });
  renderLayerChips(el("dataTimeframes"), tfMap, (tf, v) => {
    return `${tf}: ${tr("ok_short")}=${v.files_ok} | ${tr("missing_short")}=${v.missing} | ${tr("stale_short")}=${v.stale}`;
  });

  const signalLayer = layers.signal_layer || {};
  const signalCounts = signalLayer.details?.log_counts || {};
  el("signalSummary").textContent = tr("signal_summary", {
    detected: Number(signalCounts.signal_detected || 0),
    accepted: Number(signalCounts.signal_accepted || 0),
    rejected: Number(signalCounts.signal_rejected || 0),
  });
  renderLayerChips(el("signalCounters"), signalCounts, (k, v) => `${mapSignalCounterKey(k)}: ${v}`);

  const execLayer = layers.execution_layer || {};
  const execDetails = execLayer.details || {};
  const modeText = modeLabel(execDetails.mode || "live");
  const brokerOpen = execDetails.open_trades_broker?.length ?? 0;
  const localOpen = execDetails.open_trades_state_db?.length ?? 0;
  const dbOpen = execDetails.open_trades_bot_db?.length ?? 0;
  const staleLocal = execDetails.stale_local_count ?? 0;
  el("executionSummary").textContent = tr("exec_summary", {
    mode: modeText,
    broker: brokerOpen,
    local: localOpen,
    db: dbOpen,
    stale: staleLocal,
  });
  renderLayerChips(
    el("executionCounters"),
    {
      [tr("chip_exec_broker_open")]: brokerOpen,
      [tr("chip_exec_local_cache")]: localOpen,
      [tr("chip_exec_db_open")]: dbOpen,
      [tr("chip_exec_local_gap")]: staleLocal,
      [tr("chip_exec_closed_24h")]: execDetails.closed_trades_24h ?? 0,
      [tr("chip_exec_pnl_24h")]: fmtNum(execDetails.pnl_24h ?? 0, 2),
      [tr("chip_exec_broker_conn")]: execDetails.broker_connected ? tr("connected") : tr("disconnected"),
    },
    (k, v) => `${k}: ${v}`
  );

  const market = overviewPayloadCache.market || {};
  renderAccountCard(market);
  renderMarketSessionCard(market);
  renderLivePricesTable(market);

  el("lastUpdate").textContent = `${tr("last_update")}: ${fmtDate(overviewPayloadCache.timestamp)}`;
}

async function loadOverview() {
  const data = await fetchJson("/api/overview");
  renderOverview(data);
}

async function loadOpenTrades() {
  const data = await fetchJson("/api/trades/open?limit=120");
  renderOpenTrades(data.rows || []);
}

async function loadSignals() {
  const data = await fetchJson("/api/signals?limit=120");
  renderSignals(data.rows || []);
}

async function loadTradeHistory(rangeOverride = null) {
  if (rangeOverride != null) {
    setHistoryRangeUI(rangeOverride);
  }
  const current = normalizeHistoryRange(historyRange);
  try {
    const data = await fetchJson(
      `/api/trades/history?range=${encodeURIComponent(current)}&limit=240`
    );
    historySummaryCache = data || {};
    renderHistorySummary(data || {});
    renderHistoryTrades(data.rows || []);
  } catch (err) {
    const fallbackPayload = {
      ok: false,
      range: current,
      error: String(err.message || err),
      summary: {},
    };
    historySummaryCache = fallbackPayload;
    renderHistorySummary(fallbackPayload);
    renderHistoryTrades([]);
  }
}

async function loadLogs() {
  const data = await fetchJson(`/api/logs/tail?lines=260&source=${encodeURIComponent(LOG_SOURCE)}`);
  setLogSourceLabel(data.source, data.source_path);
  setLogBuffer(data.rows || []);
}

async function loadConfigText() {
  const data = await fetchJson("/api/config/text");
  el("configEditor").value = data.yaml || "";
}

async function saveConfigText() {
  const token = el("writeToken")?.value || localStorage.getItem("dashboardWriteToken") || "";
  const yaml = el("configEditor")?.value || "";
  const headers = { "Content-Type": "application/json" };
  if (token) headers["X-Dashboard-Token"] = token;

  const res = await fetch("/api/config/text", {
    method: "PUT",
    headers,
    body: JSON.stringify({ yaml }),
  });

  const payload = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(payload?.detail || tr("save_failed"));
  }
  if (token) localStorage.setItem("dashboardWriteToken", token);
  return payload;
}

function normalizeConfigTab(raw) {
  return String(raw || "").toLowerCase() === "yaml" ? "yaml" : "form";
}

function normalizePageTab(raw) {
  const mode = String(raw || "").toLowerCase();
  if (mode === "settings") return "settings";
  if (mode === "backtest") return "backtest";
  return "home";
}

const CONFIG_SECTION_FA = {
  mt5: "متاتریدر",
  risk: "مدیریت ریسک",
  strategy: "استراتژی",
  execution: "اجرا",
  ai: "هوش مصنوعی",
  backtest: "بک‌تست",
  logging: "لاگ‌گیری",
  symbols: "نمادها",
  secrets: "کلیدهای محرمانه",
  trading_sessions: "سشن‌های معاملاتی",
  state_db: "پایگاه‌داده وضعیت",
};

const CONFIG_TOKEN_FA = {
  mt5: "متاتریدر",
  path: "مسیر",
  login: "ورود",
  password: "رمز",
  server: "سرور",
  risk: "ریسک",
  percent: "درصد",
  max: "حداکثر",
  min: "حداقل",
  open: "باز",
  trades: "معامله",
  trade: "معامله",
  total: "کل",
  symbol: "نماد",
  symbols: "نمادها",
  currency: "ارز",
  exposure: "اکسپوژر",
  allowlist: "فهرست مجاز",
  portfolio: "پرتفوی",
  assume: "فرض",
  missing: "ناموجود",
  correlation: "همبستگی",
  guard: "محافظ",
  enabled: "فعال",
  groups: "گروه‌ها",
  group: "گروه",
  policy: "سیاست",
  lot: "لات",
  cap: "سقف",
  spread: "اسپرد",
  points: "پوینت",
  pips: "پیپ",
  by: "بر اساس",
  sl: "حدضرر",
  tp: "حدسود",
  ratio: "نسبت",
  stop: "حد توقف",
  auto: "خودکار",
  adjust: "تنظیم",
  volume: "حجم",
  rounding: "گردکردن",
  multiplier: "ضریب",
  commission: "کمیسیون",
  per: "برای هر",
  side: "سمت",
  slippage: "لغزش",
  swap: "سواپ",
  buy: "خرید",
  sell: "فروش",
  strategy: "استراتژی",
  atr: "ای‌تی‌آر",
  window: "پنجره",
  swing: "سوئینگ",
  rr: "آرآر",
  target: "هدف",
  buffer: "بافر",
  mult: "ضریب",
  sweep: "سویپ",
  anchor: "لنگر",
  lookback: "نگاه‌به‌عقب",
  bars: "کندل",
  age: "سن",
  liquidity: "نقدینگی",
  cluster: "خوشه",
  distance: "فاصله",
  floor: "کف",
  session: "سشن",
  times: "زمان‌ها",
  score: "امتیاز",
  threshold: "آستانه",
  regime: "رژیم",
  gate: "گیت",
  direction: "جهت",
  mode: "حالت",
  allowed: "مجاز",
  directions: "جهت‌ها",
  scoring: "امتیازدهی",
  v2: "نسخه ۲",
  quality: "کیفیت",
  weights: "وزن‌ها",
  selection: "انتخاب",
  top: "برتر",
  n: "تعداد",
  cycle: "چرخه",
  confidence: "اطمینان",
  rank: "رتبه",
  tiebreaker: "شکستن تساوی",
  scope: "دامنه",
  fixed: "ثابت",
  sticky: "چسبنده",
  winner: "برنده",
  margin: "مارجین",
  production: "محصول",
  shadow: "سایه",
  fallback: "بازگشت",
  error: "خطا",
  kill: "خاموش",
  switch: "سوئیچ",
  monitoring: "پایش",
  local: "محلی",
  structure: "ساختار",
  skip: "ردکردن",
  context: "زمینه",
  soft: "نرم",
  pass: "عبور",
  require: "الزام",
  quiet: "کم‌نوسان",
  normal: "نرمال",
  volatile: "پرنوسان",
  extreme: "حدی",
  mtf: "چندتایم‌فریم",
  trend: "روند",
  tf: "تایم‌فریم",
  confirm: "تایید",
  entry: "ورود",
  rehab: "بازتوانی",
  displacement: "جابجایی",
  state: "وضعیت",
  signal: "سیگنال",
  dedup: "حذف‌تکراری",
  cooldown: "وقفه",
  bucket: "باکت",
  setup: "ستاپ",
  invalidation: "ابطال",
  move: "حرکت",
  news: "خبر",
  fail: "خرابی",
  calendar: "تقویم",
  ai: "هوش‌مصنوعی",
  dxy: "شاخص دلار",
  bias: "سوگیری",
  technical: "تکنیکال",
  blend: "ترکیبی",
  alpha: "آلفا",
  penalty: "جریمه",
  execution: "اجرا",
  dry: "خشک",
  run: "اجرا",
  partial: "جزئی",
  trail: "دنبال‌کننده",
  be: "سر‌به‌سر",
  trailing: "تریلینگ",
  start: "شروع",
  step: "گام",
  time: "زمان",
  mgmt: "مدیریت",
  grace: "فرجه",
  protection: "حفاظت",
  hard: "سخت",
  loss: "ضرر",
  progress: "پیشرفت",
  incremental: "افزایشی",
  data: "داده",
  probe: "پروب",
  closed: "بسته",
  persist: "ذخیره",
  history: "تاریخچه",
  cache: "کش",
  rows: "سطر",
  tick: "تیک",
  feed: "فید",
  poll: "پولینگ",
  interval: "بازه",
  sec: "ثانیه",
  backtest: "بک‌تست",
  oos: "خارج‌نمونه",
  walk: "گام",
  forward: "روبه‌جلو",
  folds: "فولد",
  collision: "برخورد",
  resolution: "حل‌وفصل",
  simulate: "شبیه‌سازی",
  bid: "بید",
  ask: "اسک",
  fills: "پرشدن",
  aware: "حساس",
  gap: "گپ",
  exit: "خروج",
  logging: "لاگ‌گیری",
  detect: "تشخیص",
  log: "لاگ",
  include: "شامل",
  features: "ویژگی‌ها",
  even: "حتی",
  rejected: "ردشده",
  trading: "معاملاتی",
  sessions: "سشن‌ها",
  london: "لندن",
  york: "نیویورک",
  asia: "آسیا",
  ignore: "نادیده‌گرفتن",
  filters: "فیلترها",
  secrets: "محرمانه",
  state_db: "پایگاه‌داده وضعیت",
};

const CONFIG_ENUM_FA = {
  ALLOW: "اجازه",
  BLOCK: "مسدود",
  LEGACY: "قدیمی",
  OFF: "خاموش",
  CONSERVATIVE: "محافظه‌کار",
  QUALITY: "کیفیت",
  CONFIDENCE: "اطمینان",
  PER_SYMBOL: "هر نماد",
  GLOBAL: "سراسری",
  NONE: "بدون",
  FIXED: "ثابت",
  REJECT: "رد",
  ROUND_UP_WITH_CAP: "گرد به حداقل با سقف",
  SL_FIRST: "حدضرر اول",
  TP_FIRST: "حدسود اول",
  OPEN_DISTANCE: "فاصله تا قیمت باز",
  DEBUG: "دیباگ",
  INFO: "اطلاعات",
  WARNING: "هشدار",
  ERROR: "خطا",
  BLEND: "ترکیبی",
  LOCAL_ONLY: "فقط محلی",
  CONTEXT_ONLY: "فقط زمینه",
  BOTH: "هر دو جهت",
  BUY_ONLY: "فقط خرید",
  SELL_ONLY: "فقط فروش",
  M1: "۱ دقیقه",
  M5: "۵ دقیقه",
  M15: "۱۵ دقیقه",
  H1: "۱ ساعت",
  H4: "۴ ساعت",
  D1: "روزانه",
  TRUE: "فعال",
  FALSE: "غیرفعال",
};

const CONFIG_PATH_FA = {
  "state_db": "فایل پایگاه‌داده وضعیت",
  "symbols": "فهرست نمادها",
};

function _configTokenFa(rawToken) {
  const token = String(rawToken || "").trim();
  if (!token) return "";
  const lowered = token.toLowerCase();
  if (Object.prototype.hasOwnProperty.call(CONFIG_TOKEN_FA, lowered)) {
    return CONFIG_TOKEN_FA[lowered];
  }
  const upper = token.toUpperCase();
  if (Object.prototype.hasOwnProperty.call(CONFIG_ENUM_FA, upper)) {
    return CONFIG_ENUM_FA[upper];
  }
  return token;
}

function localizeConfigSection(sectionRaw) {
  const section = String(sectionRaw || "").trim();
  if (uiLang === "en") return section || "other";
  const key = section.toLowerCase();
  if (Object.prototype.hasOwnProperty.call(CONFIG_SECTION_FA, key)) {
    return CONFIG_SECTION_FA[key];
  }
  return section
    .split("_")
    .map((part) => _configTokenFa(part))
    .join(" ")
    .trim();
}

function localizeConfigPath(pathRaw, { fullPath = false } = {}) {
  const path = String(pathRaw || "").trim();
  if (!path) return "";
  if (uiLang === "en") {
    if (fullPath) return path;
    const parts = path.split(".");
    return String(parts[parts.length - 1] || path).replaceAll("_", " ").replace(/\s+/g, " ").trim();
  }
  const exact = CONFIG_PATH_FA[path];
  if (exact) return exact;
  const source = fullPath ? path : String(path.split(".").slice(-1)[0] || path);
  const localized = source
    .split(".")
    .map((segment) =>
      String(segment || "")
        .split("_")
        .map((part) => _configTokenFa(part))
        .join(" ")
        .replace(/\s+/g, " ")
        .trim()
    )
    .join(" / ");
  return localized || source;
}

function localizeConfigOption(pathRaw, optionRaw) {
  const opt = String(optionRaw ?? "").trim();
  if (!opt) return opt;
  if (uiLang === "en") return opt;
  const mapped = CONFIG_ENUM_FA[String(opt).toUpperCase()];
  if (mapped) return mapped;
  // fallback for free-form option values
  return localizeConfigPath(`${pathRaw || ""}.${opt}`, { fullPath: false }) || opt;
}

function humanizeConfigPath(pathRaw) {
  return localizeConfigPath(pathRaw, { fullPath: false });
}

function boolStateText(v) {
  return v ? tr("enabled") : tr("disabled");
}

function setPageTab(nextMode, persist = true) {
  pageTabMode = normalizePageTab(nextMode);
  const homeBtn = el("pageTabHome");
  const settingsBtn = el("pageTabSettings");
  const backtestBtn = el("pageTabBacktest");
  const homePanel = el("homePanel");
  const settingsPanel = el("settingsPanel");
  const backtestPanel = el("backtestPanel");

  if (homeBtn) homeBtn.classList.toggle("active", pageTabMode === "home");
  if (settingsBtn) settingsBtn.classList.toggle("active", pageTabMode === "settings");
  if (backtestBtn) backtestBtn.classList.toggle("active", pageTabMode === "backtest");
  if (homePanel) homePanel.classList.toggle("hidden", pageTabMode !== "home");
  if (settingsPanel) settingsPanel.classList.toggle("hidden", pageTabMode !== "settings");
  if (backtestPanel) backtestPanel.classList.toggle("hidden", pageTabMode !== "backtest");

  if (persist) {
    try {
      localStorage.setItem("dashboardPageTab", pageTabMode);
    } catch (_) {}
  }
}

function setConfigTab(nextMode) {
  configTabMode = normalizeConfigTab(nextMode);
  const tabForm = el("configTabForm");
  const tabYaml = el("configTabYaml");
  const panelForm = el("configFormPanel");
  const panelYaml = el("configYamlPanel");
  if (tabForm) tabForm.classList.toggle("active", configTabMode === "form");
  if (tabYaml) tabYaml.classList.toggle("active", configTabMode === "yaml");
  if (panelForm) panelForm.classList.toggle("hidden", configTabMode !== "form");
  if (panelYaml) panelYaml.classList.toggle("hidden", configTabMode !== "yaml");
}

function renderConfigForm(payload) {
  configFormPayloadCache = payload || {};
  const container = el("configFormContainer");
  const meta = el("configFormMeta");
  if (!container) return;
  const fields = Array.isArray(payload?.fields) ? payload.fields.slice() : [];
  const sections = Array.isArray(payload?.sections) ? payload.sections : [];
  if (meta) {
    meta.textContent = tr("config_form_meta", { count: fields.length, sections: sections.length });
  }

  container.innerHTML = "";
  if (!fields.length) {
    const node = document.createElement("div");
    node.className = "muted";
    node.textContent = tr("config_form_empty");
    container.appendChild(node);
    return;
  }

  const grouped = {};
  fields.forEach((f) => {
    const sec = String(f?.section || "other");
    if (!grouped[sec]) grouped[sec] = [];
    grouped[sec].push(f);
  });

  Object.keys(grouped)
    .sort()
    .forEach((sec) => {
      const sectionBox = document.createElement("section");
      sectionBox.className = "cfg-section";
      const title = document.createElement("h4");
      title.className = "cfg-section-title";
      title.textContent = tr("config_form_section", { name: localizeConfigSection(sec) });
      sectionBox.appendChild(title);

      const items = document.createElement("div");
      items.className = "cfg-items";

      grouped[sec]
        .slice()
        .sort((a, b) => String(a.path || "").localeCompare(String(b.path || "")))
        .forEach((field) => {
          const item = document.createElement("div");
          item.className = "cfg-item";

          const lbl = document.createElement("div");
          lbl.className = "cfg-label";
          const nameNode = document.createElement("span");
          nameNode.textContent = humanizeConfigPath(field.path);
          const pathNode = document.createElement("span");
          pathNode.className = "cfg-path";
          pathNode.textContent = localizeConfigPath(field.path, { fullPath: true });
          lbl.appendChild(nameNode);
          lbl.appendChild(pathNode);
          item.appendChild(lbl);

          const options = Array.isArray(field.options) ? field.options : [];
          if (String(field.type) === "bool") {
            const boolWrap = document.createElement("div");
            boolWrap.className = "cfg-bool-wrap";
            const wrap = document.createElement("label");
            wrap.className = "ios-switch";
            const input = document.createElement("input");
            input.type = "checkbox";
            input.className = "cfg-control";
            input.dataset.path = String(field.path || "");
            input.dataset.type = "bool";
            input.checked = !!field.value;
            const slider = document.createElement("span");
            slider.className = "ios-slider";
            wrap.appendChild(input);
            wrap.appendChild(slider);
            const stateNode = document.createElement("span");
            stateNode.className = "cfg-bool-state";
            stateNode.textContent = boolStateText(!!field.value);
            input.addEventListener("change", () => {
              stateNode.textContent = boolStateText(!!input.checked);
            });
            boolWrap.appendChild(wrap);
            boolWrap.appendChild(stateNode);
            item.appendChild(boolWrap);
          } else if (options.length > 0) {
            const select = document.createElement("select");
            select.className = "cfg-select cfg-control";
            select.dataset.path = String(field.path || "");
            select.dataset.type = "string";
            options.forEach((opt) => {
              const op = document.createElement("option");
              op.value = String(opt);
              op.textContent = localizeConfigOption(field.path, opt);
              if (String(field.value) === String(opt)) op.selected = true;
              select.appendChild(op);
            });
            if (!options.some((opt) => String(opt) === String(field.value))) {
              const current = document.createElement("option");
              current.value = String(field.value ?? "");
              current.textContent = localizeConfigOption(field.path, field.value ?? "");
              current.selected = true;
              select.appendChild(current);
            }
            item.appendChild(select);
          } else if (String(field.type) === "number") {
            const input = document.createElement("input");
            input.type = "number";
            input.className = "cfg-input cfg-control";
            input.dataset.path = String(field.path || "");
            input.dataset.type = "number";
            input.dataset.numberKind = String(field.number_kind || "float");
            input.step = input.dataset.numberKind === "int" ? "1" : "any";
            input.value = field.value === null || field.value === undefined ? "" : String(field.value);
            item.appendChild(input);
          } else {
            const input = document.createElement("input");
            input.type = "text";
            input.className = "cfg-input cfg-control";
            input.dataset.path = String(field.path || "");
            input.dataset.type = "string";
            input.value = field.value === null || field.value === undefined ? "" : String(field.value);
            item.appendChild(input);
          }

          items.appendChild(item);
        });
      sectionBox.appendChild(items);
      container.appendChild(sectionBox);
    });
}

function collectConfigFormUpdates() {
  const container = el("configFormContainer");
  const updates = {};
  if (!container) return updates;
  container.querySelectorAll(".cfg-control").forEach((node) => {
    const path = String(node?.dataset?.path || "").trim();
    const typ = String(node?.dataset?.type || "string");
    if (!path) return;
    let val = "";
    if (typ === "bool") {
      val = !!node.checked;
    } else if (typ === "number") {
      val = String(node.value || "").trim();
      if (node.dataset.numberKind === "int" && val !== "") {
        val = String(parseInt(val, 10));
      }
    } else {
      val = String(node.value ?? "");
    }
    updates[path] = val;
  });
  return updates;
}

async function loadConfigForm() {
  const payload = await fetchJson("/api/config/form");
  renderConfigForm(payload || {});
}

async function saveConfigForm() {
  const token = el("writeToken")?.value || localStorage.getItem("dashboardWriteToken") || "";
  const updates = collectConfigFormUpdates();
  const headers = { "Content-Type": "application/json" };
  if (token) headers["X-Dashboard-Token"] = token;

  const res = await fetch("/api/config/form", {
    method: "PUT",
    headers,
    body: JSON.stringify({ updates }),
  });
  const payload = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(payload?.detail || tr("config_form_save_err"));
  }
  if (token) localStorage.setItem("dashboardWriteToken", token);
  return payload;
}

function backtestStageLabel(stageRaw) {
  const stage = String(stageRaw || "idle").toLowerCase();
  const key = `bt_stage_${stage}`;
  if ((I18N[uiLang] && I18N[uiLang][key]) || I18N.fa[key]) return tr(key);
  return stage || tr("bt_stage_idle");
}

function backtestRangeLabel(unitRaw) {
  return String(unitRaw || "").toLowerCase() === "month" ? tr("bt_range_unit_month") : tr("bt_range_unit_day");
}

function formatBacktestRange(row) {
  const rawValue = Number(row?.range_value ?? row?.days ?? row?.months ?? 0);
  if (!Number.isFinite(rawValue) || rawValue <= 0) return "-";
  const unitRaw =
    String(row?.range_unit || "").toLowerCase() ||
    (Number(row?.days || 0) > 0 ? "day" : "month");
  return `${fmtNum(rawValue, 0)} ${backtestRangeLabel(unitRaw)}`;
}

function formatBacktestTimeframes(row) {
  const entry = String(row?.entry_tf || row?.timeframe || "").toUpperCase();
  const trend = String(row?.trend_tf || "").toUpperCase();
  if (entry && trend && trend !== entry) return `${entry} / ${trend}`;
  return entry || trend || "-";
}

function formatBacktestSymbolsSummary(row) {
  const list = Array.isArray(row?.symbols_with_data)
    ? row.symbols_with_data.map((x) => String(x || "").trim()).filter(Boolean)
    : [];
  const countRaw = Number(row?.symbols_count ?? list.length ?? 0);
  const count = Number.isFinite(countRaw) && countRaw > 0 ? Math.floor(countRaw) : list.length;
  if (!count) return "-";
  if (!list.length) return fmtNum(count, 0);
  const preview = list.slice(0, 3).join(", ");
  return `${fmtNum(count, 0)} (${preview}${list.length > 3 ? "..." : ""})`;
}

function renderBacktestOptions(payload) {
  backtestOptionsCache = payload || {};
  const tfSelect = el("backtestTimeframe");
  const symbolsWrap = el("backtestSymbolsList");
  const allToggle = el("backtestAllSymbols");
  const rangeUnitSelect = el("backtestRangeUnit");
  const rangeValueInput = el("backtestRangeValue");
  const optionsTf = Array.isArray(payload?.timeframes) ? payload.timeframes : [];
  const optionsSym = Array.isArray(payload?.symbols) ? payload.symbols : [];

  if (tfSelect) {
    tfSelect.innerHTML = "";
    optionsTf.forEach((tf) => {
      const opt = document.createElement("option");
      opt.value = String(tf || "");
      opt.textContent = String(tf || "");
      tfSelect.appendChild(opt);
    });
    const defTf = String(payload?.default_timeframe || "M15").toUpperCase();
    tfSelect.value = optionsTf.includes(defTf) ? defTf : (optionsTf[0] || "M15");
  }

  if (allToggle) {
    allToggle.checked = !!payload?.default_all_symbols;
  }
  if (rangeUnitSelect) {
    const defUnit = String(payload?.default_range_unit || "day").toLowerCase();
    rangeUnitSelect.value = defUnit === "month" ? "month" : "day";
  }
  if (rangeValueInput) {
    const defValue = Number(payload?.default_range_value ?? payload?.default_days ?? 7);
    rangeValueInput.value = Number.isFinite(defValue) && defValue > 0 ? String(Math.floor(defValue)) : "7";
  }

  if (symbolsWrap) {
    symbolsWrap.innerHTML = "";
    optionsSym.forEach((sym) => {
      const label = document.createElement("label");
      label.className = "bt-symbol";
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.value = String(sym || "");
      cb.checked = !!payload?.default_all_symbols;
      cb.className = "bt-symbol-cb";
      cb.addEventListener("change", () => {
        const allNode = el("backtestAllSymbols");
        if (allNode && allNode.checked && !cb.checked) allNode.checked = false;
        updateBacktestSymbolsMeta();
      });
      label.appendChild(cb);
      const txt = document.createElement("span");
      txt.textContent = String(sym || "");
      label.appendChild(txt);
      symbolsWrap.appendChild(label);
    });
  }
  applyBacktestAllSymbolsState();
  updateBacktestSymbolsMeta();
}

function applyBacktestAllSymbolsState() {
  const allToggle = el("backtestAllSymbols");
  const allOn = !!allToggle?.checked;
  const symbolsWrap = el("backtestSymbolsList");
  if (!symbolsWrap) return;
  symbolsWrap.querySelectorAll("input.bt-symbol-cb").forEach((cb) => {
    if (allOn) cb.checked = true;
  });
  updateBacktestSymbolsMeta();
}

function updateBacktestSymbolsMeta() {
  const node = el("backtestSymbolsMeta");
  const symbolsWrap = el("backtestSymbolsList");
  if (!node || !symbolsWrap) return;
  const all = symbolsWrap.querySelectorAll("input.bt-symbol-cb");
  const selected = symbolsWrap.querySelectorAll("input.bt-symbol-cb:checked");
  node.textContent = tr("bt_symbols_meta", {
    selected: selected.length,
    total: all.length,
  });
}

function setAllBacktestSymbols(checked) {
  const symbolsWrap = el("backtestSymbolsList");
  if (!symbolsWrap) return;
  symbolsWrap.querySelectorAll("input.bt-symbol-cb").forEach((cb) => {
    cb.checked = !!checked;
  });
  const allToggle = el("backtestAllSymbols");
  if (allToggle) allToggle.checked = !!checked;
  updateBacktestSymbolsMeta();
}

function selectedBacktestSymbols() {
  const symbolsWrap = el("backtestSymbolsList");
  if (!symbolsWrap) return [];
  const out = [];
  symbolsWrap.querySelectorAll("input.bt-symbol-cb").forEach((cb) => {
    if (cb.checked) out.push(String(cb.value || "").toUpperCase());
  });
  return out;
}

function renderBacktestStatus(payload) {
  backtestStatusCache = payload || {};
  const progress = Math.max(0, Math.min(100, Number(payload?.progress_pct || 0)));
  const bar = el("backtestProgressBar");
  const label = el("backtestProgressLabel");
  const stageNode = el("backtestProgressStage");
  const meta = el("backtestCurrentMeta");
  if (bar) bar.style.width = `${progress}%`;
  if (label) label.textContent = `${tr("bt_progress")}: ${fmtNum(progress, 0)}%`;
  if (stageNode) {
    stageNode.textContent = `${tr("bt_stage")}: ${backtestStageLabel(payload?.stage || "idle")}`;
  }
  if (meta) {
    const statusTxt = payload?.running
      ? tr("bt_status_running")
      : payload?.success === true
      ? tr("bt_status_done")
      : payload?.success === false
      ? tr("bt_status_failed")
      : tr("bt_stage_idle");
    const rv = payload?.range_value ?? payload?.days ?? payload?.months ?? "-";
    const ru = String(payload?.range_unit || (payload?.days ? "day" : "month")).toLowerCase();
    const unitLabel = ru === "month" ? tr("bt_range_unit_month") : tr("bt_range_unit_day");
    meta.textContent = `${statusTxt} | ${tr("bt_job_meta", {
      run_id: payload?.run_id || "-",
      months: `${rv} ${unitLabel}`,
      symbols: Array.isArray(payload?.symbols) ? payload.symbols.length : 0,
    })}`;
  }
}

function renderBacktestRuns(rows) {
  backtestRunsCache = Array.isArray(rows) ? rows.slice() : [];
  const table = el("backtestRunsTable");
  const tbody = table?.querySelector("tbody");
  if (!tbody) return;
  tbody.innerHTML = "";
  if (!backtestRunsCache.length) {
    const trEl = document.createElement("tr");
    trEl.innerHTML = `<td colspan="13">${esc(tr("bt_no_runs"))}</td>`;
    tbody.appendChild(trEl);
    return;
  }
  backtestRunsCache.forEach((r) => {
    const ddPct = resolveBacktestDrawdownPct(r);
    const expectancy = resolveBacktestExpectancy(r);
    const finalBalance = resolveBacktestFinalBalance(r);
    const trEl = document.createElement("tr");
    const runId = String(r?.run_id || "");
    if (selectedBacktestRunId && runId === selectedBacktestRunId) trEl.classList.add("active");
    trEl.innerHTML = `
      <td>${esc(runId)}</td>
      <td>${esc(r?.generated_at_tehran_jalali || fmtDate(r?.generated_at_utc))}</td>
      <td>${esc(formatBacktestRange(r))}</td>
      <td>${esc(formatBacktestTimeframes(r))}</td>
      <td>${esc(formatBacktestSymbolsSummary(r))}</td>
      <td>${fmtNum(r?.total_trades, 0)}</td>
      <td class="${Number(r?.net_profit || 0) > 0 ? "tag-buy" : Number(r?.net_profit || 0) < 0 ? "tag-sell" : ""}">${fmtNum(r?.net_profit, 2)}</td>
      <td>${fmtNum(r?.net_profit_pct, 2)}%</td>
      <td>${fmtProfitFactor(r?.profit_factor, r?.profit_factor_infinite)}</td>
      <td>${fmtNum(r?.win_rate_pct, 1)}%</td>
      <td>${fmtNum(ddPct, 2)}%</td>
      <td>${fmtNum(expectancy, 2)}</td>
      <td>${fmtNum(finalBalance, 2)}</td>
    `;
    trEl.addEventListener("click", () => {
      loadBacktestRunDetails(runId).catch((err) => {
        const node = el("backtestActionResult");
        if (node) node.textContent = String(err?.message || err);
      });
    });
    tbody.appendChild(trEl);
  });
}

function renderBacktestBuyRehab(report) {
  const summaryBox = el("backtestRehabSummary");
  const tbody = el("backtestRehabReasonsBody");
  if (summaryBox) summaryBox.innerHTML = "";
  if (tbody) tbody.innerHTML = "";

  const reportObj = report && typeof report === "object" ? report : {};
  const rejectsRaw = Number(reportObj?.buy_rehab_reject_count ?? 0);
  const rejects = Number.isFinite(rejectsRaw) ? Math.max(0, Math.floor(rejectsRaw)) : 0;
  const reasonsObj = reportObj?.buy_rehab_reasons && typeof reportObj.buy_rehab_reasons === "object"
    ? reportObj.buy_rehab_reasons
    : {};
  const reasons = Object.entries(reasonsObj)
    .map(([k, v]) => [String(k || ""), Number(v || 0)])
    .filter(([k, v]) => !!k && Number.isFinite(v) && v > 0)
    .sort((a, b) => b[1] - a[1]);

  if (summaryBox) {
    renderLayerChips(
      summaryBox,
      {
        [tr("bt_rehab_rejects")]: fmtNum(rejects, 0),
        [tr("bt_rehab_distinct")]: fmtNum(reasons.length, 0),
      },
      (k, v) => `${k}: ${v}`
    );
  }

  if (!tbody) return;
  if (!reasons.length) {
    const trEl = document.createElement("tr");
    trEl.innerHTML = `<td colspan="2">${esc(tr("bt_rehab_no_rows"))}</td>`;
    tbody.appendChild(trEl);
    return;
  }
  reasons.slice(0, 20).forEach(([reasonCode, count]) => {
    const trEl = document.createElement("tr");
    trEl.innerHTML = `
      <td>${esc(mapBuyRehabReasonLabel(reasonCode))}</td>
      <td>${fmtNum(count, 0)}</td>
    `;
    tbody.appendChild(trEl);
  });
}

function renderBacktestRunDetails(payload) {
  const summaryBox = el("backtestResultSummary");
  const symbolTable = el("backtestSymbolPerfTable");
  const symbolBody = symbolTable?.querySelector("tbody");
  if (summaryBox) summaryBox.innerHTML = "";
  if (symbolBody) symbolBody.innerHTML = "";
  renderBacktestBuyRehab({});

  if (!payload?.ok) {
    if (summaryBox) {
      renderLayerChips(summaryBox, { [tr("status_unknown")]: payload?.error || tr("bt_select_run_hint") }, (k, v) => `${k}: ${v}`);
    }
    return;
  }
  const row = payload?.summary_row || {};
  const rowDdPct = resolveBacktestDrawdownPct(row);
  const rowExpectancy = resolveBacktestExpectancy(row);
  const rowFinalBalance = resolveBacktestFinalBalance(row);
  renderBacktestBuyRehab(payload?.report || {});
  selectedBacktestRunId = String(row?.run_id || payload?.run_id || selectedBacktestRunId || "");
  if (summaryBox) {
    renderLayerChips(
      summaryBox,
      {
        [tr("bt_run_id")]: row?.run_id || "-",
        [tr("bt_generated")]: row?.generated_at_tehran_jalali || fmtDate(row?.generated_at_utc),
        [tr("bt_range")]: formatBacktestRange(row),
        [tr("bt_tf")]: formatBacktestTimeframes(row),
        [tr("bt_symbols")]: formatBacktestSymbolsSummary(row),
        [tr("bt_trades")]: fmtNum(row?.total_trades, 0),
        [tr("bt_net")]: fmtNum(row?.net_profit, 2),
        [tr("bt_net_pct")]: `${fmtNum(row?.net_profit_pct, 2)}%`,
        [tr("bt_pf")]: fmtProfitFactor(row?.profit_factor, row?.profit_factor_infinite),
        [tr("bt_winrate")]: `${fmtNum(row?.win_rate_pct, 1)}%`,
        [tr("bt_dd")]: `${fmtNum(rowDdPct, 2)}%`,
        [tr("bt_expectancy")]: fmtNum(rowExpectancy, 2),
        [tr("bt_final_balance")]: fmtNum(rowFinalBalance, 2),
      },
      (k, v) => `${k}: ${v}`
    );
  }

  if (symbolBody) {
    const rows = Array.isArray(payload?.symbol_performance_rows) ? payload.symbol_performance_rows : [];
    if (!rows.length) {
      const trEl = document.createElement("tr");
      trEl.innerHTML = `<td colspan="13">${esc(tr("bt_no_symbol_rows"))}</td>`;
      symbolBody.appendChild(trEl);
    } else {
      rows.forEach((r) => {
        const grossProfit = Number(r?.gross_profit ?? 0);
        const grossLossAbs = Math.abs(Number(r?.gross_loss ?? 0));
        const symPfRaw = Number(r?.profit_factor);
        const symPfInfinite = !Number.isFinite(symPfRaw) && grossProfit > 0 && grossLossAbs <= 0;
        const avgDuration = r?.avg_duration_hours ?? r?.avg_duration ?? r?.duration_avg_hours;
        const avgRr = r?.avg_rr_realized ?? r?.avg_rr ?? r?.rr_avg;
        const totalVolume = r?.total_volume_closed ?? r?.total_volume ?? r?.volume_closed_total;
        const trEl = document.createElement("tr");
        trEl.innerHTML = `
          <td>${esc(r?.symbol)}</td>
          <td>${fmtNum(r?.trades, 0)}</td>
          <td>${fmtNum(r?.wins, 0)}</td>
          <td>${fmtNum(r?.losses, 0)}</td>
          <td>${fmtNum(r?.win_rate_pct, 1)}%</td>
          <td class="${Number(r?.net_pnl || 0) > 0 ? "tag-buy" : Number(r?.net_pnl || 0) < 0 ? "tag-sell" : ""}">${fmtNum(r?.net_pnl, 2)}</td>
          <td>${fmtNum(r?.gross_profit, 2)}</td>
          <td>${fmtNum(r?.gross_loss, 2)}</td>
          <td>${fmtProfitFactor(r?.profit_factor, symPfInfinite)}</td>
          <td>${fmtNum(r?.avg_pnl, 2)}</td>
          <td>${fmtNum(avgRr, 2)}</td>
          <td>${fmtNum(avgDuration, 2)}</td>
          <td>${fmtNum(totalVolume, 2)}</td>
        `;
        symbolBody.appendChild(trEl);
      });
    }
  }
  renderBacktestRuns(backtestRunsCache);
}

async function loadBacktestOptions() {
  const data = await fetchJson("/api/backtest/options");
  renderBacktestOptions(data || {});
  renderBacktestStatus(data?.running_job || {});
  applyBacktestAllSymbolsState();
  applyBacktestRangeUnitUI();
}

async function loadBacktestStatus() {
  const prev = backtestStatusCache || {};
  const data = await fetchJson("/api/backtest/status");
  const payload = data || {};
  renderBacktestStatus(payload);
  const justFinished =
    !!prev?.running &&
    !payload?.running &&
    (payload?.success === true || payload?.success === false);
  const completionToken = `${payload?.run_id || ""}|${payload?.finished_at_utc || ""}|${String(payload?.success)}`;
  if (
    !payload?.running &&
    (payload?.success === true || payload?.success === false) &&
    completionToken &&
    completionToken !== backtestLastCompletionToken &&
    (justFinished || pageTabMode === "backtest")
  ) {
    backtestLastCompletionToken = completionToken;
    await loadBacktestRuns();
    if (payload?.run_id) {
      await loadBacktestRunDetails(String(payload.run_id));
    }
  }
}

async function loadBacktestRuns() {
  const data = await fetchJson("/api/backtest/runs?limit=60");
  renderBacktestRuns(data?.rows || []);
  if (Array.isArray(data?.rows) && data.rows.length > 0) {
    if (!selectedBacktestRunId) {
      await loadBacktestRunDetails(String(data.rows[0].run_id || ""));
    }
  } else {
    selectedBacktestRunId = "";
    renderBacktestRunDetails({ ok: false, error: tr("bt_select_run_hint") });
  }
}

async function loadBacktestRunDetails(runId) {
  const rid = String(runId || "").trim();
  if (!rid) return;
  const data = await fetchJson(`/api/backtest/run/${encodeURIComponent(rid)}`);
  renderBacktestRunDetails(data || {});
  const node = el("backtestActionResult");
  if (node) node.textContent = tr("bt_details_loaded");
}

function normalizeBacktestRangeUnit(raw) {
  return String(raw || "").toLowerCase() === "month" ? "month" : "day";
}

function applyBacktestRangeUnitUI() {
  const unit = normalizeBacktestRangeUnit(el("backtestRangeUnit")?.value || "day");
  const valueInput = el("backtestRangeValue");
  if (!valueInput) return;
  if (unit === "month") {
    valueInput.min = "1";
    valueInput.max = "24";
    if (Number(valueInput.value || 0) <= 0 || Number(valueInput.value) > 24) {
      valueInput.value = String(backtestOptionsCache?.default_months || 1);
    }
  } else {
    valueInput.min = "1";
    valueInput.max = "365";
    if (Number(valueInput.value || 0) <= 0 || Number(valueInput.value) > 365) {
      valueInput.value = String(backtestOptionsCache?.default_days || 7);
    }
  }
}

async function startBacktestRun() {
  const allSymbols = !!el("backtestAllSymbols")?.checked;
  const symbols = selectedBacktestSymbols();
  if (!allSymbols && !symbols.length) {
    throw new Error(tr("bt_select_symbols_alert"));
  }
  const rangeUnit = normalizeBacktestRangeUnit(el("backtestRangeUnit")?.value || "day");
  const rawRangeValue = parseInt(el("backtestRangeValue")?.value || "1", 10) || 1;
  const rangeValue = rangeUnit === "month"
    ? Math.max(1, Math.min(24, rawRangeValue))
    : Math.max(1, Math.min(365, rawRangeValue));
  const timeframe = String(el("backtestTimeframe")?.value || "M15").toUpperCase();
  const initialBalanceRaw = String(el("backtestInitialBalance")?.value || "").trim();
  const token = el("writeToken")?.value || localStorage.getItem("dashboardWriteToken") || "";
  const headers = { "Content-Type": "application/json" };
  if (token) headers["X-Dashboard-Token"] = token;

  const payload = {
    range_unit: rangeUnit,
    range_value: rangeValue,
    timeframe,
    all_symbols: allSymbols,
    symbols: allSymbols ? [] : symbols,
  };
  if (initialBalanceRaw !== "") {
    payload.initial_balance = Number(initialBalanceRaw);
  }
  const res = await fetch("/api/backtest/run", {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
  });
  const out = await res.json().catch(() => ({}));
  if (!res.ok || !out?.ok) {
    throw new Error(out?.detail || out?.error || tr("bt_start_err"));
  }
  if (token) localStorage.setItem("dashboardWriteToken", token);
  renderBacktestStatus(out?.job || {});
}

async function cancelBacktestRun() {
  const token = el("writeToken")?.value || localStorage.getItem("dashboardWriteToken") || "";
  const headers = {};
  if (token) headers["X-Dashboard-Token"] = token;
  const res = await fetch("/api/backtest/cancel", {
    method: "POST",
    headers,
  });
  const out = await res.json().catch(() => ({}));
  if (!res.ok || !out?.ok) {
    throw new Error(out?.detail || out?.error || tr("bt_cancel_err"));
  }
  if (token) localStorage.setItem("dashboardWriteToken", token);
  renderBacktestStatus(out?.job || {});
}

async function fullRefresh() {
  await Promise.all([
    loadOverview(),
    loadOpenTrades(),
    loadSignals(),
    loadTradeHistory(),
    loadRobotControlStatus(),
    loadBacktestStatus(),
  ]);
}

function bindActions() {
  el("pageTabHome")?.addEventListener("click", () => setPageTab("home"));
  el("pageTabSettings")?.addEventListener("click", () => setPageTab("settings"));
  el("pageTabBacktest")?.addEventListener("click", () => setPageTab("backtest"));

  const themeToggle = el("themeToggle");
  if (themeToggle) {
    themeToggle.checked = currentTheme() === "dark";
    themeToggle.addEventListener("change", (ev) => {
      applyTheme(ev.target.checked ? "dark" : "light");
    });
  }

  const langToggle = el("langToggle");
  if (langToggle) {
    langToggle.checked = currentLang() === "en";
    langToggle.addEventListener("change", (ev) => {
      applyLanguage(ev.target.checked ? "en" : "fa");
    });
  }

  const modeWrap = el("robotModeSwitch");
  if (modeWrap) {
    modeWrap.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextMode = normalizeMode(btn.dataset.mode);
        setRobotModeUI(nextMode);
      });
    });
  }

  const historyRangeWrap = el("historyRangeSwitch");
  if (historyRangeWrap) {
    historyRangeWrap.querySelectorAll(".range-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const next = normalizeHistoryRange(btn.dataset.range);
        setHistoryRangeUI(next);
        await loadTradeHistory(next);
      });
    });
  }

  el("configTabForm")?.addEventListener("click", () => setConfigTab("form"));
  el("configTabYaml")?.addEventListener("click", () => setConfigTab("yaml"));

  el("robotToggleBtn")?.addEventListener("click", async () => {
    const result = el("saveResult");
    if (result) result.textContent = tr("apply_robot_state");
    try {
      const payload = await toggleRobotControl();
      const running = !!(payload?.process_running ?? payload?.process?.process_running);
      const mode = normalizeMode(payload?.mode);
      if (result) {
        if (payload?.enabled && running) result.textContent = tr("robot_started", { mode: modeLabel(mode) });
        else if (payload?.enabled && !running) result.textContent = tr("robot_enabled_only", { mode: modeLabel(mode) });
        else result.textContent = tr("robot_stopped");
      }
    } catch (err) {
      if (result) result.textContent = `${tr("robot_control_error")}: ${String(err.message || err)}`;
    }
  });

  el("refreshBtn")?.addEventListener("click", () => fullRefresh().catch((err) => console.error(err)));
  el("reloadOpenTradesBtn")?.addEventListener("click", () => loadOpenTrades());
  el("reloadSignalsBtn")?.addEventListener("click", () => loadSignals());
  el("reloadLivePricesBtn")?.addEventListener("click", () => loadOverview());
  el("reloadHistoryBtn")?.addEventListener("click", () => loadTradeHistory());
  el("reloadLogsBtn")?.addEventListener("click", async () => {
    await loadLogs();
    startLogStream();
  });
  el("reloadConfigBtn")?.addEventListener("click", () => loadConfigText());
  el("reloadConfigFormBtn")?.addEventListener("click", async () => {
    const result = el("saveResult");
    if (result) result.textContent = tr("loading");
    try {
      await loadConfigForm();
      if (result) result.textContent = "";
    } catch (err) {
      if (result) result.textContent = `${tr("config_form_load_err")}: ${String(err.message || err)}`;
    }
  });

  el("backtestAllSymbols")?.addEventListener("change", () => {
    applyBacktestAllSymbolsState();
  });
  el("backtestRangeUnit")?.addEventListener("change", () => {
    applyBacktestRangeUnitUI();
  });
  el("btSelectAllSymbolsBtn")?.addEventListener("click", () => {
    setAllBacktestSymbols(true);
  });
  el("btClearSymbolsBtn")?.addEventListener("click", () => {
    setAllBacktestSymbols(false);
  });

  el("reloadBacktestRunsBtn")?.addEventListener("click", async () => {
    try {
      await loadBacktestRuns();
      await loadBacktestStatus();
    } catch (err) {
      const node = el("backtestActionResult");
      if (node) node.textContent = String(err?.message || err);
    }
  });

  el("startBacktestBtn")?.addEventListener("click", async () => {
    const node = el("backtestActionResult");
    if (node) node.textContent = tr("bt_starting");
    try {
      await startBacktestRun();
      if (node) node.textContent = tr("bt_start_ok");
      await loadBacktestRuns();
    } catch (err) {
      if (node) node.textContent = `${tr("bt_start_err")}: ${String(err?.message || err)}`;
    }
  });

  el("cancelBacktestBtn")?.addEventListener("click", async () => {
    const node = el("backtestActionResult");
    try {
      await cancelBacktestRun();
      if (node) node.textContent = tr("bt_cancel_ok");
    } catch (err) {
      if (node) node.textContent = `${tr("bt_cancel_err")}: ${String(err?.message || err)}`;
    }
  });

  el("saveConfigBtn")?.addEventListener("click", async () => {
    const result = el("saveResult");
    if (result) result.textContent = tr("saving");
    try {
      const payload = await saveConfigText();
      if (result) result.textContent = `${tr("save_ok")}: ${payload.backup_path || "-"}`;
    } catch (err) {
      if (result) result.textContent = `${tr("save_err")}: ${String(err.message || err)}`;
    }
  });

  el("saveConfigFormBtn")?.addEventListener("click", async () => {
    const result = el("saveResult");
    if (result) result.textContent = tr("saving");
    try {
      const payload = await saveConfigForm();
      if (result) result.textContent = `${tr("config_form_save_ok")}: ${payload.backup_path || "-"}`;
      await Promise.all([loadConfigText(), loadConfigForm()]);
    } catch (err) {
      if (result) result.textContent = `${tr("config_form_save_err")}: ${String(err.message || err)}`;
    }
  });

  window.addEventListener("resize", () => {
    if (historyResizeTimer) clearTimeout(historyResizeTimer);
    historyResizeTimer = setTimeout(() => drawHistoryChart(historyChartRows), 120);
  });
}

async function bootstrap() {
  applyLanguage(currentLang());
  bindActions();
  let savedPageTab = "home";
  try {
    savedPageTab = normalizePageTab(localStorage.getItem("dashboardPageTab") || "home");
  } catch (_) {
    savedPageTab = "home";
  }
  setPageTab(savedPageTab, false);
  const token = localStorage.getItem("dashboardWriteToken");
  if (token && el("writeToken")) el("writeToken").value = token;
  setHistoryRangeUI(historyRange);
  setConfigTab(configTabMode);

  await Promise.all([loadConfigText(), loadConfigForm(), loadBacktestOptions()]);
  await loadBacktestRuns();
  await loadLogs();
  startLogStream();
  await fullRefresh();

  setInterval(() => {
    fullRefresh().catch((err) => console.error(err));
  }, 8000);
}

window.addEventListener("beforeunload", () => stopLogStream());

bootstrap().catch((err) => {
  console.error(err);
  const node = el("saveResult");
  if (node) node.textContent = `${tr("dashboard_load_err")}: ${String(err.message || err)}`;
});
