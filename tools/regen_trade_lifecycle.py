import re
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
lines = subprocess.check_output(["git", "show", "HEAD:main.py"], cwd=BASE, text=True, encoding="utf-8").splitlines(
    keepends=True
)
header = '''"""Active trade management loop."""
import logging
from typing import Any

from core import config_loader
from core.exception_hygiene import record_exception
from live import state as S

'''
body = "".join(lines[1993:2221])
names = [
    "active_trades", "engine", "state_mgr", "_last_management_tf_logged", "_last_trade_mgr_log_at",
    "_last_trade_mgr_count", "_active_trades_lock", "_active_trades_stats", "_update_active_trade_by_ticket",
    "_remove_active_trades_by_tickets", "_active_trades_snapshot", "_active_trades_guard",
]
for name in names:
    body = re.sub(rf"\\b{name}\\b", f"S.{name}", body)
body = body.replace("S.S.", "S.")
body = body.replace('"main.', '"live.trade_lifecycle.')
(Path(BASE / "live" / "trade_lifecycle.py")).write_text(header + body, encoding="utf-8")
print("trade_lifecycle", len((header + body).splitlines()))
