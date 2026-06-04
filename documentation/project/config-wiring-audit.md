# ممیزی اتصال کانفیگ به کد (TASK-0285)

| کلید | مصرف‌کننده | وضعیت |
|------|------------|--------|
| `strategy.news_filter_*` | `live/scan_pipeline.py`, `core/news_filter/` | **فعال (MT5 calendar)** |
| `strategy.backtest_disable_news_filter` | `backtest/run_backtest.py` | فعال |
| `trading_sessions.*` | `core/session_gate.py` → `run_scan_cycle` | **فعال** |
| `strategy_blueprint.shadow_mode` | — | **حذف از schema** (مرده) |
| `strategy_blueprint.engine_version` | `runtime_bridge.py` | فعال |
| `execution.trade_management_interval_sec` | `core/orchestrator.py` | **فعال** |
| `execution.signal_use_closed_bars_only` | `live/scan_pipeline.py` | فعال |
| `execution.incremental_data_enabled` | `mtf_utils.prefetch_*` | فعال |

## یادداشت

- کلیدهای آرشیو در `config/archive/` خارج از مسیر runtime فعال هستند.
- `ECONOMY_CALENDAR_URL` دیگر استفاده نمی‌شود؛ منبع خبر: `MetaTrader5.calendar_get`.
