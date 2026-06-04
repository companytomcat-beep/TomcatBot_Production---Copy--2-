import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
lines = subprocess.check_output(["git", "show", "HEAD:main.py"], cwd=BASE, text=True, encoding="utf-8").splitlines(
    keepends=True
)
idx = next(i for i, line in enumerate(lines) if line.startswith("def main"))
header = '''"""TomcatBot v1.0 Production Entry Point."""
import os
import sys
import threading
import argparse
import logging
from typing import Optional, Any, List

from utils import NullEngine, NullDatabase
from core.database_manager import DatabaseManager
from core import config_loader
from core.mt5_manager import init_engine
from core.orchestrator import run_orchestrator
from core.exception_hygiene import record_exception
from core.news_filter import start_background_refresh

from live import state as live_state
from live.scan_pipeline import run_scan_cycle as run_cycle
from live.trade_lifecycle import manage_active_trades
from live.state import (
    BASE_DIR,
    trim_log,
    load_bot_state,
    save_bot_state,
    _active_trades_guard,
    _cleanup_process_resources,
    _request_async_shutdown,
)

engine = live_state.engine
db = live_state.db
state_mgr = live_state.state_mgr
active_trades = live_state.active_trades
_stop_event = live_state._stop_event
shutdown_flag = live_state.shutdown_flag

'''
body = "".join(lines[idx:])
text = header + body
text = text.replace(
    "            engine = NullEngine()\n        else:\n            engine = engine_result[0] or NullEngine()",
    "            live_state.engine = NullEngine()\n        else:\n            live_state.engine = engine_result[0] or NullEngine()\n        engine = live_state.engine\n        try:\n            start_background_refresh()\n        except Exception:\n            record_exception(\n                \"main.main\",\n                operation=\"start_news_background_refresh\",\n                logger=logging.getLogger(__name__),\n                recoverable=True,\n            )",
)
text = text.replace(
    "        db = db_result[0] or NullDatabase()",
    "        live_state.db = db_result[0] or NullDatabase()\n        db = live_state.db",
)
text = text.replace(
    "        state_mgr = init_state_manager(BASE_DIR, config_loader)",
    "        live_state.state_mgr = init_state_manager(BASE_DIR, config_loader)\n        state_mgr = live_state.state_mgr",
)
text = text.replace(
    "                active_trades.extend(restored)",
    "                live_state.active_trades.extend(restored)\n                active_trades = live_state.active_trades",
)
text = text.replace(
    """            run_orchestrator(
                run_cycle, manage_active_trades, tg_manage,
                engine, symbols, args,
                active_trades, config_loader.config, log_path, trim_log,
                stop_event=_stop_event,
            )""",
    """            run_orchestrator(
                run_cycle,
                manage_active_trades,
                engine,
                symbols,
                args,
                log_path,
                trim_log,
                config_loader.config,
                stop_event=_stop_event,
            )""",
)
(BASE / "main.py").write_text(text, encoding="utf-8")
print("fixed main.py", len(text.splitlines()))
