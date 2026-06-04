"""Move MT5 loader helpers from run_backtest.py to backtest/engine/loader.py."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "backtest" / "run_backtest.py"
lines = path.read_text(encoding="utf-8").splitlines(keepends=True)

metrics_header = '''"""Runtime ATR/regime metrics built from OHLC frames."""
from __future__ import annotations

import math
from typing import Any, Dict, Optional

import pandas as pd

'''
metrics_body = "".join(lines[133:181])

loader_header = '''"""MT5 historical data loading for backtests."""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import MetaTrader5 as mt5
import pandas as pd

from core.exception_hygiene import record_exception
from core.mtf_utils import (
    attach_trend_state,
    compute_entry_structure_df,
    compute_required_mtf_bar_counts,
    compute_unified_timeframe_requirements,
)
from data_layers.market_fetcher import ensure_volume
from backtest.engine.metrics import _build_entry_runtime_metrics

TIMEFRAME_MAP = {
    "M15": mt5.TIMEFRAME_M15,
    "H1": mt5.TIMEFRAME_H1,
    "H4": mt5.TIMEFRAME_H4,
    "D1": mt5.TIMEFRAME_D1,
}

'''
loader_body = "".join(lines[687:920])

engine = ROOT / "backtest" / "engine"
(engine / "metrics.py").write_text(metrics_header + metrics_body, encoding="utf-8")
(engine / "loader.py").write_text(loader_header + loader_body, encoding="utf-8")

init_path = engine / "__init__.py"
init_text = init_path.read_text(encoding="utf-8")
if "loader" not in init_text:
    init_path.write_text(
        init_text.rstrip()
        + "\nfrom backtest.engine.loader import TIMEFRAME_MAP, _build_symbol_frames\n",
        encoding="utf-8",
    )

# Remove metrics (134-181) and loader block (688-920); keep TIMEFRAME_MAP in run_backtest via import
keep = lines[:124] + lines[181:687] + lines[920:]
text = "".join(keep)

import_metrics = """from backtest.engine.metrics import (
    _build_entry_runtime_metrics,
    _compute_atr_series_from_tr,
    _compute_regime_series_from_tr,
    _compute_true_range_series,
)

"""
import_loader = """from backtest.engine.loader import (
    TIMEFRAME_MAP,
    _fetch_symbol_info,
    _fetch_historical_data,
    _timeframe_to_minutes,
    _prefetch_start,
    _build_symbol_frames,
)

"""

marker = "from backtest.engine.broker import (\n"
if "_fetch_symbol_info" not in text:
    text = text.replace(
        "from data_layers.market_fetcher import ensure_volume\n",
        "from data_layers.market_fetcher import ensure_volume\n"
        + import_metrics
        + import_loader,
        1,
    )
# Remove duplicate TIMEFRAME_MAP block if still present
if text.count("TIMEFRAME_MAP = {") > 0:
    # first block was lines 125-131 - already removed with metrics; check
    pass

path.write_text(text, encoding="utf-8")

print("ok run_backtest", len(text.splitlines()))
