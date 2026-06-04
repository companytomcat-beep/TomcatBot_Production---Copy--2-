import re
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
lines = subprocess.check_output(["git", "show", "HEAD:main.py"], cwd=BASE, text=True, encoding="utf-8").splitlines(
    keepends=True
)
header = '''"""Live runtime shared state and helpers."""
import os
import logging
import threading
from contextlib import contextmanager
from typing import Optional, Any, List, Dict, Tuple
from datetime import datetime, timezone

from core.database_manager import DatabaseManager
from utils import NullEngine, NullDatabase
from core import config_loader
from core.portfolio_risk import bump_portfolio_risk_reject_stats
from core.exception_hygiene import record_exception, snapshot_exception_counters

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

'''
body = "".join(lines[76:695])
body = re.sub(r"^BASE_DIR = os\.path\.dirname\(os\.path\.abspath\(__file__\)\)\n", "", body, count=1)
if "_news_filter_stats" not in body:
    needle = "_reject_report_stats: Dict[str, Any] = {\n"
    insert = needle + "    'updates': 0,\n    'flush_count': 0,\n    'last_path': None,\n    'last_reason': 'NOT_RUN',\n}\n_news_filter_stats: Dict[str, int] = {\n    'news_filter_blocks_count': 0,\n    'news_filter_unavailable_count': 0,\n    'news_filter_disabled_count': 0,\n}\n\n_reject_report_stats: Dict[str, Any] = {\n"
    # simpler insert after reject block
    body = body.replace(
        "'last_reason': 'NOT_RUN',\n}\n\n\n@contextmanager",
        "'last_reason': 'NOT_RUN',\n}\n_news_filter_stats: Dict[str, int] = {\n    'news_filter_blocks_count': 0,\n    'news_filter_unavailable_count': 0,\n    'news_filter_disabled_count': 0,\n}\n\n\n@contextmanager",
    )
body = body.replace("global S.", "global ")
(Path(BASE / "live" / "state.py")).write_text(header + body, encoding="utf-8")
print("state ok", len((header + body).splitlines()))
